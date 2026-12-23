# 架构决策记录

本目录按决策独立维护 ADR，编号沿用原有编号。ADR 状态描述的是**决策生命周期**，不是功能实现进度：

- **Proposed（提议中）**：方案尚未获得确认，不作为已生效约束。
- **Accepted（已确认）**：决策已确认，后续设计和实现应遵循。
- **Superseded（已被替代）**：由后续 ADR 替代，保留历史及替代链接。
- **Deprecated（已废弃）**：不再推荐或适用，保留原因和影响范围。

实现、提交和验证状态统一见[实施状态](../implementation/IMPLEMENTATION_STATUS.md)。当前索引中的 ADR-001～ADR-008、ADR-010～ADR-011 均标记为“已确认”；编号缺少 ADR-009 是历史编号空缺，不代表漏载决策。新增 ADR 应使用下一个未占用编号，不回收历史编号。

专题细节见 [系统架构](../architecture/system-architecture.md)、[上下文管理](../design/context-management.md) 和 [向量索引](../design/vector-indexing.md)。

- [ADR-001：第一阶段采用单 Agent + 多领域 Service](ADR-001-single-agent-architecture.md)
- [ADR-002：LangGraph 是唯一 Agent 执行与状态编排框架](ADR-002-langgraph.md)
- [ADR-003：采用 PostgreSQL + SQLAlchemy 2.x Async ORM](ADR-003-postgresql-sqlalchemy.md)
- [ADR-004：关联完整性由业务代码显式管理](ADR-004-business-managed-relations.md)
- [ADR-005：项目与书籍实验严格隔离](ADR-005-project-isolation.md)
- [ADR-006：实现状态与产品目标分开维护](ADR-006-implementation-status.md)
- [ADR-007：新建 PostgreSQL 表统一使用 lc_ 前缀](ADR-007-table-naming.md)
- [ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker](ADR-008-transactional-outbox.md)
- [ADR-010：采用 Qdrant 作为统一向量检索基础设施](ADR-010-qdrant.md)
- [ADR-011：上下文管理总体架构](ADR-011-context-management-principles.md)
