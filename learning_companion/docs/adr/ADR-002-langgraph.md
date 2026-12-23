# ADR-002：LangGraph 是唯一 Agent 执行与状态编排框架

- **状态：** 已确认。

## 背景

Agent 执行需要统一管理工作流、状态流转、持久化和受控工具调用，避免项目中出现多套并行执行机制。

## 决策

使用 LangGraph 管理 Agent 工作流、状态流转和受控工具调用循环；LangChain 提供模型及应用组件。

## 原因

避免维护第二套平行 Agent Loop，保持执行与状态编排方式统一。

## 后果与边界

- Agent 图、State、节点、边和 Checkpointer 统一基于 LangGraph。
- LangChain 组件作为模型、Prompt、Tool 等能力的集成层，不承担另一套 Agent 执行循环。
- 具体 Graph 结构和状态字段由系统架构及相关专题设计维护。
