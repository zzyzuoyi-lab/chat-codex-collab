# Adapter usage / 适配器使用

## Setup / 安装

Use Python 3.10+ from the repository or installed Skill directory. No pip packages are required. Copy a configuration from [examples](../examples) to a local workspace that is excluded from version control. Keep the configuration, SQLite journal, and message JSON files out of public submissions. The journal contains full envelopes. Use one coordinator and one distinct journal per task and channel. The state path is relative to the config file, and its parent directory must already exist.

以下命令均从 Skill 或仓库目录执行。配置和消息使用 JSON；通信记录保存在 SQLite 中。一个任务和渠道使用一个独立状态库，渠道配置变更时使用新库。不要公开状态库或真实任务消息。

## Manual handoff / 人工交接

The following commands use the bundled synthetic task. Copy the configuration elsewhere before changing it for a real task.

~~~sh
python collab.py --config examples/manual.config.json send examples/planner-request.json
python collab.py --config examples/manual.config.json receive --file planner-reply.json
python collab.py --config examples/manual.config.json send executor-report.json
python collab.py --config examples/manual.config.json receive --file review-reply.json
python collab.py --config examples/manual.config.json send receipt.json
~~~

Each send prints a JSON result. Copy the nested message envelope alone to the planner or reviewer with the [message contract](message-contract.md). Save their JSON envelope as the corresponding reply file. For example, planner-reply.json could contain:

~~~json
{
  "task_id": "todo-demo",
  "round": 1,
  "request_id": "todo-plan-reply-1",
  "in_reply_to": "todo-plan-1",
  "kind": "planner_reply",
  "payload": {
    "intent": "Extend todo counts",
    "assumptions": ["Unmarked nonempty lines are pending"],
    "plan": ["Inspect callers", "Count completed and pending lines"],
    "acceptance_checks": ["Check the legacy count and the total invariant"],
    "risks": ["Callers might require an exact result shape"],
    "decision": "PROCEED"
  }
}
~~~

For the executor report, use a fresh request_id, in_reply_to set to todo-plan-reply-1, and all executor_report payload fields. The reviewer replies to the report ID. After PASS, send a receipt linked to the review ID, with that same ID in acknowledged_request_id. Use real evidence and leave test fields explicit when checks were skipped.

人工交接时复制命令结果里的 message 对象，把 Chat 的回复另存为 JSON 并导入。每项后续消息都关联上一条已接受的消息。

## GitHub issue / GitHub Issue 交接

Install an authenticated GitHub CLI that supports gh api --paginate --slurp. Use an existing authorized issue, with read/write issue access, on github.com. In [the example config](../examples/github.config.json), set repo, issue, and peer to the repository, issue number, and authorized GitHub reply author's login. A human can relay Chat's response and post using that configured GitHub account. The adapter does not start Chat. Use a private destination for real tasks. Set allow_public only for deliberately public synthetic data.

Use the same send and status commands with your GitHub config. The reply author posts an issue comment with the following first line, followed by the raw reply JSON without Markdown fences. Then run receive without --file to poll the issue.

~~~text
<!-- chat-codex-collab:v0.2 -->
~~~

~~~sh
python collab.py --config github.config.json --timeout 45 receive
~~~

Outgoing retries check the authenticated sender's visible comments for the exact request ID and content. If a write has an uncertain outcome, check the issue before retrying the same envelope. GitHub supplies no exactly-once guarantee for comment creation. Use a single coordinator, do not edit protocol comments, and resolve competing replies before polling again.

GitHub 适配器通过 Issue 评论发送和轮询，只接受配置中指定账号发布的协议评论。它不代替 Chat 发起模型会话。发送结果不确定时，先核对 Issue，再用原消息与原 ID 执行 send --retry。 [GitHub issue comment API](https://docs.github.com/en/rest/issues/comments)

## EgoLite local mock / EgoLite 本地模拟

Install EgoLite and put ego-browser on PATH. Check the installed SDK guide with ego-browser skill. The adapter uses the documented ego-browser nodejs stdin entry, taskSpace, task.page, page.goto, page.evaluate, and task.finish. It opens a self-contained data URL, injects only synthetic data through the SDK argument, reads a fixed reply through the page DOM, and closes its task space on success. The mock is deterministic per task and round. A send verifies the mock page received the envelope. A receive replays that envelope on a freshly opened mock page to produce a response, so no browser session is retained between commands.

~~~sh
python collab.py --config examples/ego-mock.config.json send examples/planner-request.json
python collab.py --config examples/ego-mock.config.json receive
~~~

Use only synthetic messages with this adapter. To inspect the simulated review turn, send a synthetic executor_report linked to the accepted mock planner reply and receive again. The mock reviewer returns BLOCKED because it cannot assess engineering work. Installation, SDK navigation, and the round trip have not been runtime-verified. [Official EgoLite SDK](https://github.com/citrolabs/ego-lite/blob/main/CONTRIBUTING.md) · [EgoLite Skill command contract](https://github.com/citrolabs/ego-lite/blob/main/docs/ego-browser-skill-command.md)

EgoLite 适配器只用于合成样例。发送和接收各使用一张独立的本地模拟页。模拟回复不构成实际规划和工程验收。

## Recovery and extension / 恢复与扩展

Run status to recover the last stored envelope, pending-delivery flag and next expected kind and round. Exit 0 returns a successful result, including an exact duplicate. Exit 2 means the reply is still pending or the adapter wait expired. Exit 1 means an error. A wait timeout leaves the request in place. Continue receive on that same request. Never create a new ID just to retry an uncertain delivery.

[Transport](../adapters.py) defines send and receive for adapters. To extend the runtime, implement that protocol and explicitly register the new transport in the dispatch function. The workflow still validates the returned envelopes, controls round transitions, and persists accepted IDs. The current distribution has no real ChatGPT web implementation. Any future implementation must use an authorized integration and comply with the applicable platform terms. No session scraping, credential access, or bypass behavior belongs in this interface. [OpenAI Terms of Use](https://openai.com/policies/terms-of-use/)

