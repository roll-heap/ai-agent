# ADR-006：实现状态与产品目标分开维护

- **状态：** 已确认。

- **决策：** 产品需求文档维护产品定位与业务需求；总体架构和专题设计文档维护目标架构及技术方案；当前实现、提交和验证状态统一维护在 `learning_companion/docs/implementation/IMPLEMENTATION_STATUS.md`。`learning_companion/PROJECT_CONTEXT.md` 仅维护工程边界、核心工程约束、技术基线和文档导航，并引用实施状态文档。
- **原因：** 明确文档职责，避免在项目上下文入口和专题文档中重复维护实现进度，导致状态不一致。
