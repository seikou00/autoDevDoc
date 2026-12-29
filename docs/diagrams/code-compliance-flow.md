# 代码合规审核流程（评审稿）

本图描述 `code-compliance` 的拟议流程。系统约束维护者提供条款与适用范围，看板通过 `render_session` 注入。自动提取规则不在本次评审范围内。

[查看高清图](../assets/code-compliance/code-compliance-flow.png) · [编辑 Mermaid 源文件](code-compliance-flow.mmd)

![Python 生成审核任务，独立 Reviewer 对照实际变更逐项审核，Python 校验回执完整性并将可补齐的问题项退回补审](../assets/code-compliance/code-compliance-flow.png)

## 待评审事项

- 任务粒度。按部署单元、变更文件和适用条款生成任务时，跨文件的约束如何分组？
- 审核上下文。独立 Reviewer 需要哪些原文、变更和调用路径，才能在有限的上下文内完成判断？
- 补审条件。哪些缺口可以退回补审，何时停止补审并报告未核实项？

Python 校验任务覆盖和回执字段。代码是否符合条款由 Reviewer 根据证据判断。无变更或无适用条款时单独说明，不计为审核通过。
