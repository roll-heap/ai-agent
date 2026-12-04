# Spring 事务回滚规则

Spring 声明式事务默认情况下：

- 遇到 RuntimeException 或 Error 时，事务回滚。
- 遇到普通受检异常时，默认不回滚。

可以通过 rollbackFor 和 noRollbackFor 调整回滚规则。

## 相关知识

- [REQUIRED](./required.md)
- [REQUIRES_NEW](./requires_new.md)