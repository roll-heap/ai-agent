# ADR-003：采用 PostgreSQL + SQLAlchemy 2.x Async ORM

- **状态：** 已确认。

## 背景

工程需要支持异步 API、事务化业务数据访问，以及与 LangGraph Checkpointer 协同的持久化能力。

## 决策

PostgreSQL 作为关系型数据库，业务数据访问采用 SQLAlchemy 2.x Async ORM，使用 psycopg 3 异步驱动；具体依赖版本由项目 `pyproject.toml` 锁定。

## 原因

采用成熟的关系型数据库和异步 ORM，统一业务数据访问与事务管理方式。

## 后果与边界

- FastAPI 数据库依赖统一管理请求级 AsyncSession 和事务；正常完成提交，异常回滚。
- Service / Repository 不自行提交或回滚事务。
- LangGraph Checkpointer 使用独立 psycopg 异步连接池，不与业务 ORM 事务组成同一个原子事务。
