# REQUIRED

REQUIRED 是 Spring 事务默认的传播行为。

- 当前存在事务：加入当前事务。
- 当前不存在事务：创建一个新事务。

如果加入的事务发生回滚，当前事务也可能受到影响。

## 相关知识

- [REQUIRES_NEW](./requires_new.md)
- [事务回滚规则](./rollback.md)