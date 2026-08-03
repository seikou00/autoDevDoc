# AutoDevDoc 文档索引

文档按“主要用途”唯一归档，避免同一份材料在多个目录重复维护。跨维度内容以文档的核心交付目标为准。

| 维度 | 目录 | 适用内容 | 当前文档 |
| --- | --- | --- | --- |
| 调研 | [`research/`](research/) | 前沿技术、竞品能力、差距与收益分析 | [Loop Engineering 前沿报告](research/loop-engineering-frontier-report.pdf)、[Trellis 差距分析](research/trellis-gap-analysis-0802.md) |
| 开发计划 | [`development-plans/`](development-plans/) | 特性拆分、依赖关系、发版顺序与交付门禁 | [release-0727 独立特性发版顺序](development-plans/release-0727-feature-release-order.md) |
| 修复计划 | [`fix-plans/`](fix-plans/) | 现有链路的缺口修复、协议收口与适配任务 | [UI JSON 收口适配方案](fix-plans/ui-json-convergence-adaptation.md) |
| 架构设计 | [`architecture/`](architecture/) | 框架定位、状态机、知识注入与参考目录结构 | [AutoBizDevOps 框架模版](architecture/framework-template.md) |
| 使用指南 | [`guides/`](guides/) | 面向使用者的操作步骤、提示词与故障排查 | [AutoBizDevOps 新手使用说明](guides/AUTOBIZDEVOPS_新手使用说明.md) |
| 流程图 | [`diagrams/`](diagrams/) | 可独立打开的架构、编排、约束和看板可视化 | 5 份 `cmbdevclaw-*.html` |
| 静态资源 | [`assets/`](assets/) | 文档引用的图片等资源 | `loop-engineering/` 调研配图 |

## 归档规则

- 对外部方案、竞品或工程趋势做比较和论证，放入 `research/`。
- 描述新增能力的实施顺序、依赖和发布门禁，放入 `development-plans/`。
- 以修补现有缺口、协议兼容或链路收口为目标，放入 `fix-plans/`。
- 描述长期稳定的框架结构、机制或模板，放入 `architecture/`。
- 面向最终用户的教程和排障说明，放入 `guides/`。
- 可直接在浏览器中打开的交互式图示，放入 `diagrams/`；其依赖资源统一放入 `assets/`。
