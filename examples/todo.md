# Synthetic example (illustrative only; not a test result)

Request: Add completed and pending counts to a line-based todo summary, preserving total for legacy plain-text lists. No dependencies.

Planner: treat unmarked nonempty lines as pending; recognize lowercase `[x]` followed by whitespace and nonempty text as complete; ignore blank lines; count duplicates separately. Return total, completed, pending. Check existing callers for exact object shape dependencies.

Acceptance examples:
- `buy tea\nread` → total 2, completed 0, pending 2.
- `[x] buy tea\n[ ] read` → total 2, completed 1, pending 1.
- Empty input → all counts zero.
- Every result satisfies total = completed + pending.

Executor should report actual diff and test output. Reviewer should give a verdict only after receiving evidence. No execution or review result is asserted here.
