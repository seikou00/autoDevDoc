# 现有脚本的固定与变化边界

日期：2026-10-08。范围：lite 全部生产 Python 文件（不含两个空的包初始化文件）；full 只列有代表性的业务扩展。

“固定”指不同插件共用同一版本的代码，由框架统一维护；不代表永远不升级。“动态”主要是配置、输入和输出变化，不是运行时修改 Python 源码。

## 1. lite：可以先保留的入口

| 现有文件 | 当前职责 | 归属与处理 |
|---|---|---|
| `inspect_state.py` | 看板查询入口，以及供知识渲染器调用的 build_run_context | 固定宿主适配入口；调用统一查询内核 |
| `hooks/init_workspace.py` | 转发 init_main | 固定入口；不写插件业务逻辑 |
| `hooks/update_state.py` | 转发 update_main | 固定状态入口 |
| `hooks/update_checkpoint.py` | update_state 的兼容名称 | 固定兼容入口；与上项共用同一实现 |
| `hooks/inspect_workflow_templates.py` | 转发 templates_main | 固定模板查询入口；模板内容来自配置 |

这五个文件不需要随技能、产物或顺序变化。框架更换内核 API 时统一调整一次即可。

## 2. lite：先配置化或拆分，再固定

| 现有文件 | 可以固定的机制 | 当前要处理的差异 |
|---|---|---|
| `board_core/runtime.py` | 状态读写、锁、原子保存、转移校验、文件/glob 校验、重开 | `PLUGIN_ID`、`.autobizdevops` 路径来自配置；节点与 checkpoint 使用编译契约；补齐 3.7.3 兼容与输入校验 |
| `board_core/cli.py` | 参数解析、命令分发、JSON 输出 | 不携带阶段专用参数；首版 standard 可固定为框架约定；宿主 schema 字符串属于 adapter |
| `board_core/inspect.py` | 当前状态推导、节点和产物展示、项目汇总 | watchRefs 使用统一存储路径；显示标签来自配置；读取实际流程标识而非散落常量 |
| `hooks/paths.py` | workspace/project/feature 解析、路径拼接 | 与 runtime 的重复路径逻辑合并；`.autobizdevops` 参数化；issues/review 等非最小流程目录按扩展需要保留 |
| `hooks/export_board.py` | 校验后生成宿主导出、检查导出一致性 | 当前只是复制配置；改为调用 compiler/adapter，支持作者简写配置展开；生成器本身固定 |
| `board_core/context.py` | 根据状态寻找执行目标、列出必读文件 | 去掉 autodev-onlycode 专用判断和硬编码计划/报告说明；使用统一 next 解析；业务规则归回技能 |

runtime 目前每节点两个 checkpoint、严格线性流的约束可以保留为首版框架边界，不必为了“通用”全部做成可配置项。

`context.py` 不宜直接原样纳入最小内核：它仍有旧技能名和缺失 references 的引用，当前生产入口使用的是 hooks/render_session_context.py，前者引用只见于测试。应整合其有用机制，不保留第二套路由。

## 3. lite：固定为可选知识模块

| 现有文件 | 固定部分 | 变化部分与接入点 |
|---|---|---|
| `hooks/agents_repo.py` | 清单解析、系统/单元索引、路径校验、同步结果结构 | systems/deployUnits/知识路径来自清单；清单协议相同即可共用 |
| `hooks/sync_agents.py` | Git 克隆、超时处理、HTTPS/SSH 回退、缓存替换、失败恢复 | 仓库 URL/ref、缓存目录来自配置；动态结果写缓存和宿主导出，不反写作者配置 |
| `hooks/render_session_context.py` | 宿主五字段输出、策略映射、文件去重、加载状态 | 拆为固定 context 聚合器与 knowledge provider；当前节点、选中单元、知识正文和 agentConfig 动态生成 |

知识仓库 URL/SSH/ref 已经支持从 agentsRepo 读取，不需要接入者为每个仓库改同步代码。sys/ 可保留为该 starter 的目录约定；只有确有多布局需求时再开放配置。

更换知识来源协议（例如 manifest 仓库换为另一类服务）才需要新 provider。仅更换知识内容、仓库地址或系统清单不需要改脚本。

## 4. 真正随插件变化的内容

| 内容 | 谁维护 | 变化方式 |
|---|---|---|
| 插件身份、节点、顺序、技能绑定、产物、运行策略 | 插件作者 | 修改 board_config.json |
| 业务技能正文、业务 references 和产物模板 | 插件作者 | 修改业务资源；技能更新同步日期版本 |
| plugin.json、board.json、兼容配置副本 | 框架生成器 | 根据作者配置重新构建 |
| 最终 SKILL.md 的通用入口/出口接入 | 框架生成器 | 用固定生命周期技能正文组合；业务源文件不被构建覆盖 |
| checkpoint、当前节点、下一技能、上下文 | 固定 runtime | 按状态和配置运行时计算 |
| state.json、hooks.ndjson、知识缓存、部署单元列表 | 固定 runtime/starter | 运行时数据更新 |
| 特殊完成校验、特殊外部系统集成 | 扩展作者 | 实现 validator/provider，通过注册配置接入 |

agents 内的既有内容保持原样；配置可以选择使用哪些文件。

## 5. full 中适合成为扩展包的能力

以下是职责分组，不是逐文件迁移完成清单：

| 扩展方向 | 代表脚本 | 为什么独立 |
|---|---|---|
| 规格与计划契约 | spec_contract.py、plan_json.py、plan_granularity.py、ui_context.py | 知道具体文档结构、任务模型和 UI 范围规则 |
| 任务与并行执行 | task_runner.py、parallel_runtime.py 及其他 parallel_* | 知道 Code task run、批次、租约和交付模型；不是简单阶段流必需能力 |
| 测试与证据 | run_utest_command.py、e2e_result_writer.py、evidence_* | 知道测试仓库、验证结果和证据协议 |
| 前端专项流程 | resolve_frontend_html_route.py、frontend_route_write_guard.py | 与特定前端生成方式和写入规则绑定 |
| 宿主工具拦截 | hooks/hooks.json、state_checkpoint.py 等 | 接入事件可以固定，调用的具体业务 guard 按扩展注册 |

同一种业务契约的插件可以共用一个固定扩展版本。只有引入新的业务判断或外部协议，才需要新增/修改扩展代码；不必让每个插件复制整套 full 脚本。

## 6. 按常见改动判断是否改脚本

| 接入者的改动 | 应修改什么 |
|---|---|
| 新增 review 阶段 | 新增技能、配置节点和输入输出；核心 Python 不变 |
| 新增不进流程的辅助技能 | 新增技能并列入 standaloneSkills；未列入时 check 报错 |
| plan 改名、换位置 | 配置；已有运行状态需显式迁移 |
| PRD.md 改为 requirements.md | 产物配置与技能业务引用；若技能直接写死文件名，需要同步改技能 |
| solo 改 multi | runtimePolicy 配置，使用宿主已支持的策略 |
| 换知识仓库 URL/ref | agentsRepo 配置 |
| 校验文件存在或 JSON 合法 | 使用固定基础校验，修改产物配置 |
| 校验“每个需求必须被计划任务覆盖” | 新增或选择业务 validator |
| 接入另一种知识来源 | 新 provider |
| 增加条件分支或节点并行 | 升级 compiler/runtime 的流程模型，属于框架能力开发 |
| 接入另一类宿主 | 新 adapter，核心状态逻辑尽量不变 |

因此，首版可以保留现有多个入口脚本，不必为了对外收敛为 plugin.py/flow.py 立即重命名全部文件。优先统一配置读取、路径解析、流程派生和状态更新实现，再按兼容性安排入口收敛。
