"""Transport boundary. The workflow owns correlation and durable acceptance."""

import json
import re
import subprocess
from pathlib import Path
from typing import Protocol


class AdapterError(RuntimeError):
    pass


class Transport(Protocol):
    """Implement for an authorized channel. Budget is in seconds."""

    def send(self, message: dict, budget: float, retry: bool) -> None: ...
    def receive(self, outgoing: dict, budget: float) -> list[dict]: ...


def encode(message):
    return json.dumps(message, ensure_ascii=True, sort_keys=True, allow_nan=False)


def command(args, budget, data=None):
    if budget <= 0:
        raise AdapterError("Transport deadline expired.")
    try:
        result = subprocess.run(
            args, input=data, capture_output=True, encoding="utf-8",
            errors="replace", timeout=budget, check=False,
        )
    except subprocess.TimeoutExpired:
        raise AdapterError("Transport command timed out; a send may have reached its destination.") from None
    except OSError:
        raise AdapterError(f"Could not start {args[0]}. Verify it is available on PATH.") from None
    if result.returncode:
        # Subprocess diagnostics can contain message content, local paths or secrets.
        raise AdapterError(f"{args[0]} exited with code {result.returncode}. Check setup and access.")
    return result.stdout


class Manual:
    def send(self, message, budget, retry):
        # The CLI returns the envelope for the user to copy.
        pass

    def receive(self, outgoing, budget):
        # The user explicitly imports the reply with receive --file.
        return []


class GitHub:
    marker = "<!-- chat-codex-collab:v0.2 -->\n"

    def __init__(self, config):
        repo = config.get("repo")
        issue = config.get("issue")
        peer = config.get("peer")
        if not isinstance(repo, str) or not re.fullmatch(r"[\w-]+/[\w.-]+", repo, re.ASCII):
            raise AdapterError("Configure GitHub repo as OWNER/REPO.")
        if any(part in {".", ".."} for part in repo.split("/")):
            raise AdapterError("Invalid GitHub repository path.")
        if type(issue) is not int or issue < 1:
            raise AdapterError("Configure a positive GitHub issue number.")
        if not isinstance(peer, str) or not re.fullmatch(r"[A-Za-z0-9-]+(?:\[bot\])?", peer):
            raise AdapterError("Configure the authorized GitHub reply author in peer.")
        self.repo = repo
        self.peer = peer.casefold()
        self.endpoint = f"repos/{repo}/issues/{issue}/comments"
        self.allow_public = config.get("allow_public") is True

    def api(self, budget, *args, data=None):
        return json.loads(command(["gh", "api", "--hostname", "github.com", *args], budget, data))

    def comments(self, budget, author):
        pages = self.api(budget, self.endpoint + "?per_page=100", "--paginate", "--slurp")
        for page in pages:
            for comment in page:
                user = comment.get("user") or {}
                body = comment.get("body") or ""
                if user.get("login", "").casefold() != author or not body.startswith(self.marker):
                    continue
                try:
                    envelope = json.loads(body[len(self.marker):])
                except ValueError:
                    continue
                if isinstance(envelope, dict):
                    yield envelope

    def send(self, message, budget, retry):
        from time import monotonic

        deadline = monotonic() + budget
        login = self.api(deadline - monotonic(), "user")["login"].casefold()
        for previous in self.comments(deadline - monotonic(), login):
            if previous.get("request_id") == message["request_id"]:
                if encode(previous) != encode(message):
                    raise AdapterError("GitHub comment has the same request ID with different content.")
                return
        repo = self.api(deadline - monotonic(), f"repos/{self.repo}")
        if repo.get("private") is not True and not self.allow_public:
            raise AdapterError("GitHub delivery requires a private repository unless allow_public is true.")
        body = self.marker + encode(message)
        if len(body) > 65_536:
            raise AdapterError("Envelope exceeds the GitHub issue comment limit.")
        self.api(deadline - monotonic(), self.endpoint, "--method", "POST", "--input", "-",
                 data=encode({"body": body}))

    def receive(self, outgoing, budget):
        return list(self.comments(budget, self.peer))


class EgoMock:
    """Runs the bundled mock through the installed EgoLite SDK runner."""

    def exchange(self, message, budget, mode):
        script = Path(__file__).with_name("ego-mock.mjs").read_text(encoding="utf-8")
        # Double-encode the payload so the SDK script treats it as data, including special object keys.
        payload = encode(dict(mode=mode, message=message))
        source = f"const input = JSON.parse({encode(payload)});\n{script}"
        output = command(["ego-browser", "nodejs"], budget, source)
        rows = [line[len("COLLAB_RESULT:"):] for line in output.splitlines()
                if line.startswith("COLLAB_RESULT:")]
        if len(rows) != 1:
            raise AdapterError("EgoLite runner did not return a single mock result.")
        return json.loads(rows[0])

    def send(self, message, budget, retry):
        if encode(self.exchange(message, budget, "send")) != encode(message):
            raise AdapterError("Mock page did not echo the submitted envelope.")

    def receive(self, outgoing, budget):
        response = self.exchange(outgoing, budget, "receive")
        return [response] if response is not None else []


def transport(config):
    name = config.get("transport")
    if name == "manual":
        return Manual()
    if name == "github":
        return GitHub(config)
    if name == "ego-mock":
        return EgoMock()
    raise AdapterError("Choose manual, github, or ego-mock.")

