# 架构决策记录

本目录按决策独立维护 ADR，编号沿用原有编号。专题细节见 [系统架构](../architecture/system-architecture.md)、[上下文管理](../architecture/context-management.md) 和 [向量索引](../architecture/vector-indexing.md)。

- [ADR-001：第一阶段采用单 Agent + 多领域 Service](ADR-001-single-agent-architecture.md)
- [ADR-002：LangGraph 是唯一 Agent 执行与状态编排框架](ADR-002-langgraph.md)
- [ADR-003：采用 PostgreSQL + SQLAlchemy 2.0 Async ORM](ADR-003-postgresql-sqlalchemy.md)
- [ADR-004：关联完整性由业务代码显式管理](ADR-004-business-managed-relations.md)
- [ADR-005：项目与书籍实验严格隔离](ADR-005-project-isolation.md)
- [ADR-006：实现状态与产品目标分开维护](ADR-006-implementation-status.md)
- [ADR-007：新建 PostgreSQL 表统一使用 lc_ 前缀](ADR-007-table-naming.md)
- [ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker](ADR-008-transactional-outbox.md)
- [ADR-010：采用 Qdrant 作为统一向量检索基础设施](ADR-010-qdrant.md)
- [ADR-011：上下文管理总体架构](ADR-011-context-management-principles.md)
