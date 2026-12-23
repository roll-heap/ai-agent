# ADR-002：LangGraph 是唯一 Agent 执行与状态编排框架

- **状态：** 已确认。

- **决策：** 使用 LangGraph 管理 Agent 工作流、状态流转和受控工具调用循环；LangChain 提供模型及应用组件。
- **原因：** 避免维护第二套平行 Agent Loop，保持执行与状态编排方式统一。
