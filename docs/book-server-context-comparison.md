# 书籍实验与 Server 项目技术对比

> 本文只保存跨项目比较内容，不替代 book 或 server 项目各自的事实文档。书籍实验信息见 [book/chapter2/上下文管理.md](../book/chapter2/上下文管理.md)，server 上下文管理实现见 [server/docs/上下文管理.md](../server/docs/上下文管理.md)。

**核对基准：** 2026-11-25；书籍配套仓库 `bojieli/ai-agent-book` 的 `md_txt_main.py` 分支，实验 2-10（`chapter2/context-compression`）；服务端实现以本仓库 `master` 分支的 `server/` 实际源码为准。以下内容是当时的静态对比记录，不代表当前代码已重新审计。

## 一、技术差异与适配边界

1. **Agent 实现不同：** 书籍实验使用独立的 `ResearchAgent` 和实验内的策略实现；`server` 项目使用 LangChain Agent 与自有 ContextManager。两者不是同一套代码结构。
2. **模型接入不同：** 书籍实验以 OpenAI SDK 兼容服务为入口，README 提供 Kimi、DashScope / Qwen、OpenRouter 配置；`server` 项目通过 LangChain ChatModel 和项目 Provider 配置接入模型，可使用 Ollama。本地模型是否适合完成核心知识点代码实践，按实际输出验证即可；不要求为复现书籍评测而更换模型或调整环境。
3. **Token 统计不同：** 书籍实验使用 tiktoken；`server` 项目通过 Hugging Face Tokenizer 和模型 Chat Template 统计。两者的 Token 结果不能直接视为等价；理解该差异时需关注 Tokenizer、模型及统计口径，无需为此开展大规模指标对比。
4. **压缩实现不同：** 书籍实验 2-10 的核心是六种压缩策略对比；`server` 项目的 ContextManager 采用完整对话轮次选择、预算检查和摘要协调。当前实现不能据此认定已复现书籍六种策略。
5. **搜索依赖不同：** 书籍实验围绕网页搜索和抓取开展研究任务；`server` 项目已有工具分层，但具体搜索工具及其能力必须以目标分支源码为准，不能仅凭存在 Tool 层就认定与 Serper 流程等价。

## 二、当前适配结论

- **已实现：** `server` 项目具备基于 LangChain 消息的上下文构建、Token 预算统计、完整轮次筛选和摘要协调能力。
- **未实现：** 书籍实验 2-10 的六种策略作为统一对照实验尚未在`server` 项目中完整实现。
- **学习实践原则：** 后续学习实验 2-10 时，以理解六种压缩策略的原理及其代码应用为核心。可按书籍原始技术栈独立实践，也可根据实际需要选择项目已有或其他新技术；不要求必须适配 `server` 项目，更不要求完整复现六种策略的评测流程或书籍性能指标。若选择项目集成，需另行讨论并确认，不得把当前 ContextManager 直接等同于书籍实验代码。
- **验证状态：** 本节是书籍配套 README / 依赖清单与项目源码的静态对比记录，不代表已经运行书籍实验、验证模型兼容性或完成策略效果对比。后续实践只需验证当前知识点的核心代码逻辑；实际运行结果简要记录，不以性能指标达标作为学习验收条件。
