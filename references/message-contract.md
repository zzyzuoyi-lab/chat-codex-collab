# Message contract

All messages carry task_id, round (positive integer), request_id (unique per message), kind, and in_reply_to where applicable. Reject stale or mismatched task/round messages; duplicate request IDs are acknowledged without repeating side effects.

| Kind | Required payload |
|---|---|
| planner_request | original_user_request, constraints, acceptance_criteria, relevant_facts, previous_results, open_questions |
| planner_reply | intent, assumptions, plan, acceptance_checks, risks, decision (PROCEED / NEED_INFO / STOP) |
| executor_report | files_changed, factual_findings, test_commands, test_results, deviations, blockers, diff_summary, transport_mode, evidence_paths |
| review_reply | verdict (PASS / REVISE / BLOCKED), evidence_gaps, next_action |
| receipt | acknowledged_request_id, verdict, evidence_paths, limitations |

State machine: REQUESTED → PLANNED → EXECUTED → REVIEWED → ACKNOWLEDGED. NEED_INFO pauses; STOP or BLOCKED stops; REVISE returns to planning or execution with a new round number. Persist the last accepted message before any new action. Three rounds maximum by default. On timeout report pending, never invent a response.

A shared repository may use one issue per task, with structured comments and immutable evidence references. Both agents must actively read the authorized destination; posting does not prove receipt.
