"""Coordinate one Chat/Codex task at a time with a durable SQLite journal."""

import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
import re
import sqlite3
import sys
from time import monotonic, sleep

from adapters import AdapterError, encode, transport


FIELDS = {
    "planner_request": "original_user_request constraints acceptance_criteria relevant_facts previous_results open_questions",
    "planner_reply": "intent assumptions plan acceptance_checks risks decision",
    "executor_report": "files_changed factual_findings test_commands test_results deviations blockers diff_summary transport_mode evidence_paths",
    "review_reply": "verdict evidence_gaps next_action",
    "receipt": "acknowledged_request_id verdict evidence_paths limitations",
}
CHOICES = {
    "planner_reply": ("decision", ("PROCEED", "NEED_INFO", "STOP")),
    "review_reply": ("verdict", ("PASS", "REVISE", "BLOCKED")),
    "receipt": ("verdict", ("PASS", "REVISE", "BLOCKED")),
}
INBOUND = {"planner_reply", "review_reply"}


class ProtocolError(ValueError):
    pass


def read_object(path):
    value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ProtocolError("Expected a JSON object.")
    return value


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value)


def validate(message):
    if not isinstance(message, dict):
        raise ProtocolError("Envelope must be an object.")
    if not identifier(message.get("task_id")) or not identifier(message.get("request_id")):
        raise ProtocolError("Invalid task or request ID.")
    if type(message.get("round")) is not int or message["round"] < 1:
        raise ProtocolError("Round must be a positive integer.")
    reply = message.get("in_reply_to")
    if reply is not None and not identifier(reply):
        raise ProtocolError("Invalid in_reply_to.")
    kind = message.get("kind")
    payload = message.get("payload")
    if not isinstance(kind, str) or kind not in FIELDS or not isinstance(payload, dict):
        raise ProtocolError("Invalid message kind or payload.")
    if set(FIELDS[kind].split()) - payload.keys():
        raise ProtocolError(f"Missing required payload fields for {kind}.")
    if kind in CHOICES:
        key, values = CHOICES[kind]
        if payload[key] not in values:
            raise ProtocolError(f"Invalid {key} for {kind}.")
    encode(message)


def expected(last):
    if last is None:
        return "planner_request", 1
    kind, round_, payload = last["kind"], last["round"], last["payload"]
    if kind == "planner_request":
        return "planner_reply", round_
    if kind == "planner_reply":
        if payload["decision"] == "PROCEED":
            return "executor_report", round_
        if payload["decision"] == "NEED_INFO":
            return "planner_request", round_ + 1
    if kind == "executor_report":
        return "review_reply", round_
    if kind == "review_reply":
        if payload["verdict"] == "REVISE":
            return "planner_request", round_ + 1
        if payload["verdict"] == "PASS":
            return "receipt", round_
    return None, round_


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


class Workflow:
    def __init__(self, db, config):
        self.db = db
        self.task = config.get("task_id")
        self.max_rounds = config.get("max_rounds", 3)
        self.name = config.get("transport")
        self.adapter = transport(config)
        if not identifier(self.task) or type(self.max_rounds) is not int or self.max_rounds < 1:
            raise ProtocolError("Configure a valid task_id and positive max_rounds.")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT);
            CREATE TABLE IF NOT EXISTS messages (
                seq INTEGER PRIMARY KEY, request_id TEXT UNIQUE NOT NULL,
                envelope TEXT NOT NULL, delivered INTEGER NOT NULL
            );
        """)
        settings = encode({key: value for key, value in config.items() if key != "state"})
        with transaction(db):
            self.db.execute("INSERT OR IGNORE INTO config VALUES (1, ?)", (settings,))
            if self.db.execute("SELECT value FROM config").fetchone()[0] != settings:
                raise ProtocolError("Journal settings differ. Use the original config or a new state file.")

    def latest(self):
        row = self.db.execute(
            "SELECT envelope, delivered FROM messages ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return (json.loads(row[0]), bool(row[1])) if row else (None, True)

    def duplicate(self, message):
        row = self.db.execute("SELECT envelope, delivered FROM messages WHERE request_id=?",
                              (message["request_id"],)).fetchone()
        if row and row[0] != encode(message):
            raise ProtocolError("Request ID already exists with different content.")
        return row

    def check_next(self, message, last):
        kind, round_ = expected(last)
        parent = last["request_id"] if last else None
        if (message["task_id"] != self.task or message["kind"] != kind
                or message["round"] != round_ or round_ > self.max_rounds
                or message.get("in_reply_to") != parent):
            raise ProtocolError("Envelope does not match the expected task, stage, round and parent.")
        if kind == "receipt" and (message["payload"]["acknowledged_request_id"] != parent
                                  or message["payload"]["verdict"] != last["payload"]["verdict"]):
            raise ProtocolError("Receipt must acknowledge the matching review and verdict.")

    def insert(self, message, delivered):
        self.db.execute(
            "INSERT INTO messages(request_id, envelope, delivered) VALUES (?, ?, ?)",
            (message["request_id"], encode(message), delivered),
        )

    def send(self, message, budget, retry):
        validate(message)
        if message["kind"] in INBOUND:
            raise ProtocolError("Use receive for planner and reviewer replies.")
        request_id = message["request_id"]
        with transaction(self.db):
            previous = self.duplicate(message)
            if previous and previous[1]:
                return {"status": "duplicate", "message": message}
            if previous and not retry:
                raise ProtocolError("Delivery is pending. Reconcile the destination and use --retry.")
            if not previous:
                if retry:
                    raise ProtocolError("--retry requires a pending envelope already in the journal.")
                last, delivered = self.latest()
                if not delivered:
                    raise ProtocolError("Resolve the pending send before continuing.")
                self.check_next(message, last)
                self.insert(message, False)
        # Serialize delivery and persist intent before external I/O. If delivery fails,
        # the envelope remains pending and the workflow cannot advance.
        with transaction(self.db):
            if self.duplicate(message)[1]:
                return {"status": "duplicate", "message": message}
            self.adapter.send(message, budget, retry)
            self.db.execute("UPDATE messages SET delivered=1 WHERE request_id=?", (request_id,))
        status = "handoff_ready" if self.name == "manual" else "sent"
        return {"status": status, "message": message}

    def import_reply(self, message, outgoing=None):
        validate(message)
        if message["kind"] not in INBOUND:
            raise ProtocolError("Only planner and reviewer replies may be received.")
        with transaction(self.db):
            if self.duplicate(message):
                return {"status": "duplicate", "message": message}
            last, delivered = self.latest()
            if not delivered:
                raise ProtocolError("Resolve the pending send before receiving.")
            if outgoing is not None and last != outgoing:
                raise ProtocolError("Workflow changed while receiving. Check status before retrying.")
            self.check_next(message, last)
            self.insert(message, True)
        return {"status": "received", "message": message}

    def receive(self, budget, file=None):
        if file:
            if self.name != "manual":
                raise ProtocolError("--file is only for manual handoff.")
            return self.import_reply(read_object(file))
        outgoing, delivered = self.latest()
        kind, round_ = expected(outgoing)
        if not delivered or kind not in INBOUND:
            raise ProtocolError("There is no delivered request waiting for a response.")
        if self.name == "manual":
            return {"status": "pending", "expected": kind, "round": round_}
        deadline = monotonic() + budget
        while monotonic() < deadline:
            remaining = deadline - monotonic()
            matches = {}
            try:
                candidates = self.adapter.receive(outgoing, remaining)
            except AdapterError:
                if monotonic() >= deadline:
                    break
                raise
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                if (candidate.get("task_id") != self.task
                        or candidate.get("in_reply_to") != outgoing["request_id"]
                        or candidate.get("kind") != kind or candidate.get("round") != round_):
                    continue
                validate(candidate)
                request_id = candidate["request_id"]
                if request_id in matches and encode(matches[request_id]) != encode(candidate):
                    raise ProtocolError("Conflicting envelopes share a request ID.")
                matches[request_id] = candidate
            if len(matches) > 1:
                raise ProtocolError("Multiple replies match the current request. Resolve in the channel.")
            if matches:
                return self.import_reply(next(iter(matches.values())), outgoing)
            sleep(min(2, max(0, deadline - monotonic())))
        return {"status": "timeout", "expected": kind, "round": round_}

    def status(self):
        last, delivered = self.latest()
        kind, round_ = expected(last)
        if not delivered:
            kind = None
        result = {"task_id": self.task, "next_kind": kind, "next_round": round_,
                  "pending_send": not delivered, "last": last}
        if round_ > self.max_rounds:
            result.update(next_kind=None, round_limit_reached=True)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=30, help="Adapter deadline in seconds")
    actions = parser.add_subparsers(dest="action", required=True)
    send = actions.add_parser("send")
    send.add_argument("file")
    send.add_argument("--retry", action="store_true")
    receive = actions.add_parser("receive")
    receive.add_argument("--file")
    actions.add_parser("status")
    args = parser.parse_args()
    try:
        if not 1 <= args.timeout <= 600:
            raise ProtocolError("Timeout must be between 1 and 600 seconds.")
        config = read_object(args.config)
        state = config.get("state")
        if not isinstance(state, str) or not state or state == ":memory:":
            raise ProtocolError("Configure a persistent state file.")
        state_path = args.config.resolve().parent / state
        with closing(sqlite3.connect(state_path)) as db:
            flow = Workflow(db, config)
            if args.action == "send":
                result = flow.send(read_object(args.file), args.timeout, args.retry)
            elif args.action == "receive":
                result = flow.receive(args.timeout, args.file)
            else:
                result = flow.status()
        print(encode(result))
        return 2 if result.get("status") in {"pending", "timeout"} else 0
    except (AdapterError, ProtocolError) as error:
        print(str(error), file=sys.stderr)
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        print("Could not read or process local state, configuration, or transport response.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

