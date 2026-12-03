# Message contract

Each JSON envelope contains task_id, round, request_id, kind and payload. IDs use 1–128 ASCII letters, digits, underscores, periods, colons or hyphens and start with a letter or digit. A request ID is unique within a task. Round is a positive integer. Every message after the first contains in_reply_to matching the last accepted message's ID. Omit it or set it to null on the first request.

| Kind | Required payload keys |
|---|---|
| planner_request | original_user_request, constraints, acceptance_criteria, relevant_facts, previous_results, open_questions |
| planner_reply | intent, assumptions, plan, acceptance_checks, risks, decision (PROCEED / NEED_INFO / STOP) |
| executor_report | files_changed, factual_findings, test_commands, test_results, deviations, blockers, diff_summary, transport_mode, evidence_paths |
| review_reply | verdict (PASS / REVISE / BLOCKED), evidence_gaps, next_action |
| receipt | acknowledged_request_id, verdict, evidence_paths, limitations |

Use strings for the original request, intent, verdicts and concise summaries. Use arrays for lists. The coordinator validates required keys, envelope correlation and decision enums. Participants must assess evidence and payload meaning themselves.

| Accepted message | Next message |
|---|---|
| Initial state | planner_request, round 1 |
| planner_request | planner_reply, same round |
| planner_reply with PROCEED | executor_report, same round |
| planner_reply with NEED_INFO | planner_request, next round after clarification |
| executor_report | review_reply, same round |
| review_reply with PASS | receipt, same round and same verdict, acknowledging the review |
| review_reply with REVISE | planner_request, next round |
| planner_reply with STOP, review_reply with BLOCKED, or receipt | No further message |

The default round limit is three. A timeout leaves the active request pending. The coordinator stores accepted messages in SQLite across invocations. An identical request ID and body is a duplicate, while reuse with different content is an error. Polling omits unrelated or stale replies and rejects competing replies for the same request. Persisted protocol progress does not imply any engineering action has run.

See the [adapter usage guide](adapters.md) for wire format and author filtering on GitHub, manual import, and the local mock.
