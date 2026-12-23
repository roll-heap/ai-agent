# ADR-003：采用 PostgreSQL + SQLAlchemy 2.0 Async ORM

- **状态：** 已确认。

- **决策：** PostgreSQL 作为关系型数据库，业务数据访问采用 SQLAlchemy 2.0 Async ORM，使用 psycopg 3 异步驱动。
- **事务边界：** FastAPI 数据库依赖统一管理请求级 AsyncSession 和事务；正常完成提交、异常回滚。Service / Repository 不自行管理事务。
- **边界：** LangGraph Checkpointer 使用独立 psycopg 异步连接池，不与业务 ORM 事务组成同一个原子事务。
