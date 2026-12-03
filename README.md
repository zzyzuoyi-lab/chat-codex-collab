# Chat-Codex-Collab

**v0.1.0 · Experimental / Proof of Concept · 实验性概念原型**

[中文](#中文) · [English](#english)

## 中文

### 背景与架构

ChatGPT Chat 负责理解需求、判断方向、设计方案和审查结果，Codex 负责检查工程现状、实施修改并提交证据。这个 Skill 用结构化交接把认知与执行分开，让双方各自在适合的上下文中工作。最终决定权归用户。

### 工作流程

1. 用户把原始需求和约束交给 Chat。Chat 明确假设、实施范围和验收标准。
2. 用户把方案交给 Codex。Codex 根据实际工程核实假设，完成授权范围内的工作，并报告改动、证据和局限。
3. 用户把报告交回 Chat 审查。通过后确认收尾，需要修改则带着明确意见进入下一轮，遇到阻塞则暂停。

### 安装与使用

克隆或下载此仓库，将包含 `SKILL.md` 的整个 `chat-codex-collab` 目录复制到支持 Skills 的客户端所配置的技能目录，保留子目录结构。在 Codex 中明确调用 `$chat-codex-collab`。默认可用人工复制粘贴完成交接，Skill 文档本身无需运行时依赖。

示例：先让 Chat 为待办清单设计「已完成 / 待完成」计数的验收标准，再请 Codex 使用该 Skill 检查现有实现、执行变更并返回证据，最后把证据交回 Chat 审查。见[完整合成示例](examples/todo.md)和[消息约定](references/message-contract.md)。

### 当前局限

v0.1.0 提供角色分工、交接规范和合成示例，尚未做端到端运行验证。EgoLite 保留为潜在通信适配方向。当前未提供可用适配器，真实 ChatGPT 网页自动通信尚未验证。相关开发必须遵守适用的平台服务条款。 [OpenAI 服务条款](https://openai.com/policies/terms-of-use/)

欢迎社区 Fork、提交 Issue 和 PR，讨论协作协议或贡献合成示例。请勿提交私人对话、账号凭据或个人记忆数据。项目采用 [MIT 许可证](LICENSE)。

## English

### Background and architecture

ChatGPT Chat handles intent, direction, solution design, and review. Codex inspects the project, implements scoped changes, and reports evidence. This Skill explores separating planning and judgment from engineering execution through structured handoffs. The user retains final authority.

### Workflow

1. Give Chat the original request and constraints. Chat records assumptions, defines the scope, and sets acceptance criteria.
2. Hand the plan to Codex. Codex checks it against the project, implements the authorized changes, and reports findings, evidence, and limitations.
3. Return the report to Chat for review. A pass closes the task after acknowledgement, a revision starts another round with specific feedback, and a blocker pauses work.

### Installation and usage

Clone or download this repository. Copy the entire `chat-codex-collab` directory containing `SKILL.md` into the skills directory configured by your compatible agent client. Keep the subdirectories intact. In Codex, explicitly invoke `$chat-codex-collab`. Manual copy-and-paste handoff can be used from the start. The Skill documents require no runtime dependencies.

For example, ask Chat to define acceptance criteria for completed and pending counts in a todo list. Ask Codex to use the Skill to inspect the implementation, make the change, and return evidence. Give that evidence back to Chat for review. See the [synthetic example](examples/todo.md) and [message contract](references/message-contract.md).

### Current limitations

v0.1.0 provides role definitions, a handoff contract, and a synthetic example. End-to-end operation remains untested. EgoLite is a potential transport adapter for future exploration. This release ships without a working adapter, and automated communication with the live ChatGPT website remains unverified. Any related development must comply with the applicable platform terms of service. [OpenAI Terms of Use](https://openai.com/policies/terms-of-use/)

Forks, issues, and pull requests are welcome, especially for protocol feedback and synthetic examples. Keep private conversations, credentials, and personal memory data out of contributions. Released under the [MIT License](LICENSE).
