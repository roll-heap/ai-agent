# REQUIRES_NEW

REQUIRES_NEW 始终创建一个独立的新事务。

- 当前存在事务：挂起当前事务。
- 创建并执行新事务。
- 新事务结束后，恢复之前挂起的事务。

新事务拥有独立的事务边界。

## 相关知识

- [REQUIRED](./required.md)
- [事务回滚规则](./rollback.md)