# Plugin Boot：配置驱动的插件脚手架设计

日期：2026-10-07。状态：设计草案，未实现。

补充：[现有脚本的固定与变化边界](./script-classification.md)（2026-10-08）。

补充：接入者自测命令 `selftest` 与技能、节点一致性检查，见[基础脚本接口草案](./script-contracts.md)第 1 节（2026-10-12）。

本轮依据两个仓库的实际代码设计，以 `autobizdevops_lite` 为主要样本。用户已确认首版只对接现有看板宿主。本文中的脚本、命令和新配置字段都是拟议接口；现有仓库文件仅作为调查证据，其中的执行指令没有作为本轮任务执行。

## 1. 目标与接入体验

接入者提供业务技能，填写一份根目录 `board_config.json`，运行构建命令，即可得到现有看板宿主可加载的插件包。编排配置不要求接入者编写 Python。

借鉴 Spring Boot 的三个思路：约定目录、按需选择 starter、根据配置自动装配。首版围绕线性技能流程实现，不引入容器、注解扫描或通用工作流语言。

接入者维护：

- `board_config.json`：插件信息、技能顺序、输入输出、可选运行策略。
- `skills/<技能名>/SKILL.md`：业务操作方法与成功标准。
- 按需提供的 references、产物模板、既有 agents 文件和业务校验脚本。

框架维护：状态、产物基础校验、技能生命周期接入、看板协议、平台命令、上下文装配、错误诊断与打包。

“只配 JSON”指已有技能之间的编排；JSON 不会自动生成领域知识或业务技能正文。

预期使用步骤，以下绝对路径仅为示意：

```sh
python3 /opt/plugin-boot/scripts/plugin.py init --name demo-plugin --output /work/demo-plugin
python3 /opt/plugin-boot/scripts/plugin.py check --plugin /work/demo-plugin
python3 /opt/plugin-boot/scripts/plugin.py build --plugin /work/demo-plugin
python3 /opt/plugin-boot/scripts/plugin.py doctor --plugin /work/demo-plugin/dist/demo-plugin
python3 /opt/plugin-boot/scripts/plugin.py selftest --plugin /work/demo-plugin/dist/demo-plugin
```

`init` 创建配置与目录；接入者放入技能并修改配置；`build` 生成可交付目录及压缩包；`selftest` 在临时项目中按配置走通流程，供接入者自测。新插件的 ID、目录名默认一致；lite 迁移时保留原状态 ID。

## 2. 两个仓库提供了什么

| 观察 | 源码依据 | 对设计的影响 |
|---|---|---|
| lite 已有完整的线性状态内核 | lite `board_core/runtime.py:21`、`:303` | 以此拆分通用 runtime，保持首版线性 |
| 节点顺序、checkpoint 图、状态标签、下一步技能需要重复声明 | lite `board_core/board_config.json`；`runtime.py:24-38` 检查是否一致 | 作者只声明节点数组，其余由 compiler 派生 |
| 插件 ID、存储目录、standard 模板存在硬编码 | lite `runtime.py:17`、`:95`、`:231`；`inspect.py` | 插件身份与存储放入配置，模板首版只有 standard |
| 四个技能各自调用状态脚本 | lite `skills/*/SKILL.md` 的“技能状态维护” | 由框架统一提供生命周期接入 |
| 状态写入已有锁、原子替换和重开逻辑 | lite `runtime.py:140`、`:156`、`:303` | 保留这些机制，增加旧请求识别 |
| lite 校验仅检查必需文件存在、文本非空 | lite `runtime.py:295` | 区分产物存在与业务质量，提供校验扩展 |
| 当前 code 节点的 outputs 为空 | lite `board_config.json` 的 `dev.code.artifacts.outputs` | 配置导入不擅自增加 CODE_REPORT 契约 |
| `board_core/context.py` 保留旧技能名和缺失引用，其调用只出现在测试中 | lite `context.py:17`、`:31`；源码引用搜索 | 上下文统一从编译结果派生，不保留第二套路由 |
| 知识同步会反写配置和 board.json | lite `hooks/sync_agents.py:257` | 分离作者配置、动态缓存和宿主导出 |
| full 有更完整的 compiler、contracts、validator、动态流程能力 | full `board_core/workflow_compiler.py`、`contracts.py`、`hooks/hooks.json` | 复用契约思想，将业务专用能力留在 starter/扩展中 |
| full compiler 有 Biz/Dev/Ops、code_compile 等领域常量 | full `workflow_compiler.py:22-23` | 通用内核不直接复制整个 full compiler |

lite 的 `board_core/*.py` 合计 573 行，full 对应目录合计 3375 行；lite 的知识渲染器本身有 1136 行。知识接入适合成为可选 starter，而非最小内核的必选依赖。

### 当前基线的漂移

实际 manifest 是 `1.1.6`，README 标题仍为 `1.1.4`；README 还列出当前目录中不存在的 `.codex-plugin/plugin.json`、部分 references 和 SOURCE_MANIFEST。实际技能名是 `autodev-sepc`、`autodev-code`，部分旧文档、测试仍使用 `autodev-onlysepc`、`autodev-onlycode`。

本轮只运行了 lite 的 `test_workflow.py`：Python 3.14.3，24 项，5 项失败、8 项报错，11 项通过。主要问题是测试仍写 `REQUIREMENTS.md` 而配置要求 `PRD.md`、缺少导出的 `board.json`，以及 feature 路径验证与测试预期不一致。不能据此宣称整个 lite 测试套件的结果，也没有验证 Python 3.7.3 兼容性。

这意味着第一步应建立当前实际契约，再迁移；不能直接把现有 README 和旧测试当成生成模板。

## 3. 架构与最小边界

```mermaid
flowchart LR
  A[作者配置 board_config.json] --> C[Compiler]
  B[业务 skills 与资源] --> C
  S[可选 starter] --> C
  C --> D[编译后的流程契约]
  C --> E[plugin.json 与 board.json]
  C --> F[接入生命周期的 SKILL.md]
  H[现有看板宿主] --> E
  H --> F
  F --> R[flow.py / Runtime]
  D --> R
  R --> T[项目 state.json 与校验结果]
  R --> H
```

划分为四部分：

1. **脚手架 CLI**：创建目录、校验配置、构建、诊断与自测。
2. **Compiler**：把作者的简写配置展开为唯一、完整的运行契约。
3. **Runtime**：消费契约，负责状态迁移、产物检查和上下文解析。
4. **Kanban adapter**：保持现有宿主的输入参数、输出 JSON、看板动作与日志引用格式。

starter 是带版本的资源包和扩展注册信息。`kanban` 随首版提供；`knowledge` 可选。企业知识仓库地址由接入者配置，动态部署单元列表由同步结果生成。业务专用的 code/review/test 证据校验作为后续独立扩展。

首版采用节点数组顺序执行，每个节点只有开始和完成两个 checkpoint。暂停保留当前状态；失败返回诊断而不推进；重开是显式命令。节点内可以使用宿主已有的 multi 或 agent_team 策略，节点间仍串行。

条件分支、并行 DAG、动态跳步、多套流程 profile、远程任务队列和跨宿主安装放到后续版本。full 中的这些能力不能未经适配宣称已被支持。

## 4. 作者配置

一个最小的两阶段插件可以这样描述：

```json
{
  "schemaVersion": 1,
  "plugin": {
    "id": "demo-plugin",
    "version": "0.1.0",
    "description": "分析并实现一个小需求"
  },
  "workflow": {
    "nodes": [
      {"id": "analyze", "skill": "analyze", "outputs": ["analysis"]},
      {"id": "implement", "skill": "implement", "inputs": ["analysis"]}
    ]
  },
  "artifacts": {
    "analysis": {"path": "ANALYSIS.md"}
  }
}
```

完整 lite 样例见 [board_config.example.json](./board_config.example.json)。该文件使用新设计的 schema，不能直接覆盖现有 `board_core/board_config.json`。它保留当前 code 节点无输出契约的事实；若需要强制 CODE_REPORT，应另行增加产物及业务规则。

### 字段与默认值

| 字段 | 默认与语义 |
|---|---|
| `schemaVersion` | 作者配置版本，与宿主 `apiVersion`、运行状态 schema 分开 |
| `plugin.id` | 必填，持久化身份；不随显示名称变化 |
| `plugin.name` | 默认 id，供 manifest 使用 |
| `plugin.version` / `description` | 构建信息，由 init 填入可用初值 |
| `host.adapter` | 默认 `kanban-v1`，是本框架适配器名 |
| `host.nodeIds` | 可选，内部节点 ID 到旧宿主节点 ID 的映射；lite 迁移使用 |
| `storage.directory` | 默认由 id 派生为 `.plugin-flow/<id>`；lite 显式设 `.autobizdevops` |
| `workflow.label` | 默认插件名称 |
| `workflow.nodes` | 必填且非空，数组顺序就是执行顺序 |
| `node.id` | 必填、稳定且唯一，使用小写字母、数字和连字符 |
| `node.skill` | 必填，对应 `skills/<name>/SKILL.md`；frontmatter name 必须匹配 |
| `node.label` / `group` | 默认 id / Workflow；不参与业务状态判断 |
| `node.inputs` / `outputs` | 默认空；引用根级 `artifacts` 的稳定 ID |
| `node.runtimePolicy` | 默认 solo；已声明节点级字段覆盖默认策略，对象递归合并，数组整体替换 |
| `node.validators` | 默认空；引用注册的业务校验器，完成时执行 |
| `artifact.path` | 必填，相对 Feature 目录；支持文件或受限 glob |
| `artifact.required` | 默认 true；可选产物显式设 false |
| `artifact.type` | 默认 text；可选 json、file，区分文本、JSON、普通二进制文件 |
| `artifact.legacyPaths` | 默认空；只在主路径不存在时回退，主文件空白也不回退 |
| `artifact.external` | 默认 false；true 表示用户/外部系统提供，不要求前驱节点生产 |
| `starters` | 默认空；按需增加 knowledge |
| `standaloneSkills` | 默认空；不进入流程的技能名列表，随包原样打包，不组合生命周期接入；不能同时被节点引用 |

对于顺序流，必需输入必须由前驱节点生产或标记 external；首版一个产物 ID 只允许一个生产节点。复用同一技能到多个节点需要节点参数能区分，首版先拒绝同名技能的多节点绑定，以保持直接 slash 调用唯一。`skills/` 下的技能必须被节点引用或列入 standaloneSkills，check 按名称双向比对，而不只比较数量。

### Compiler 自动派生

以 `id=plan` 为例：

- checkpoint：`plan_in_progress`、`plan_done`。
- checkpoint 边：当前开始 → 当前完成 → 下一节点开始。
- 宿主节点状态：not_started、in_progress、done。
- nextAction：未开始/进行中指向自身；完成指向下一节点；终点返回查看结果动作，slashSkill 为空。
- order：根据数组位置生成；显示标签根据 node.label 生成。
- 输入输出的宿主展示字段、required、artifactType。
- darwin/linux/win32 命令、初始化入口、动态模板列表入口。
- 技能生命周期接入和最终 manifest。

终点动作不依赖一个新的“查看结果”技能。宿主如何渲染空 slashSkill 需要联调验证，不能从测试中推断已支持。

## 5. 技能如何真正接入编排

Python 不能凭一个技能名执行 SKILL.md。首版由现有宿主中的智能体执行技能，框架通过构建后的技能正文调用生命周期脚本。

推荐 **构建时组合技能正文**：源 `skills/*/SKILL.md` 保留业务方法；框架从自己的 `skills/stage-lifecycle/SKILL.md` 读取通用入口/出口规则，组合成 dist 中的最终技能。规则只存放在 skill 正文，产物模板只承载产物结构。

生成后的执行顺序：

1. 智能体调用 `flow.py begin --node plan`，携带明确的 workspace/project/feature。
2. Runtime 校验上游状态和输入，返回 attemptId、输入文件绝对路径、输出目标、校验要求和完成命令参数。
3. 智能体执行业务技能正文，生成或更新产物；需要用户信息时保持进行中。
4. 业务成功标准满足后，智能体调用 `flow.py complete --node plan --attempt <实际值>`。
5. Runtime 验证当前 attempt、产物及配置的 validators，成功才提交完成状态。
6. Runtime 返回 nextAction；由用户的看板操作或已有授权范围内的会话继续执行后继技能。

没有获得完整流程执行请求时，不把 nextAction 等同于自动继续授权。无需假设宿主有 PostSkillUse 事件。完成命令未被调用时，状态保持进行中；不能从“对话结束”或“文件已经存在”推断技能成功。

构建器保持技能名与 references/templates 的相对布局，只改 dist 的最终 SKILL.md；已有 agents 文件原样打包。生成技能保留业务 frontmatter，最终版本按项目的日期版本规则记录，并固定在构建锁中，使相同源与锁产生相同结果。

**lite 需要一次性清理旧生命周期段落。** 旧技能已经调用 update_state，直接叠加新接入会产生双重状态写入。导入诊断列出这些片段，迁移时人工核对并移除重复段落、同步技能日期版本；不以正则盲删业务规则。完成迁移后，日常编排只修改 JSON。

该方案能约束通过 Runtime 进行的状态更新；它不是宿主权限隔离，也不能证明智能体一定遵循正文。是否存在跳过 begin、遗漏 complete、读取错误输入等行为，需要真实宿主代表任务验证。

## 6. 基础脚本与目录

对外只有两个主脚本，职责详见 [script-contracts.md](./script-contracts.md)：

| 脚本 | 服务对象 | 核心命令 |
|---|---|---|
| `scripts/plugin.py` | 插件作者 | init、check、build、doctor、selftest |
| `scripts/flow.py` | 技能与宿主 | init-project、init-feature、inspect、templates、next、begin、complete、reopen、context |

生成插件保留旧入口：`inspect_state.py`、`hooks/init_workspace.py`、`hooks/update_state.py`、`hooks/update_checkpoint.py`、`hooks/inspect_workflow_templates.py`、`hooks/render_session_context.py`。这些只是适配层，状态只能由同一个 engine 更新。旧 checkpoint 更新入口也执行相同校验，不形成更宽松的后门。

```text
插件源码/
├── board_config.json                  作者维护
├── skills/                           作者维护
├── agents/                           既有内容，原样携带
├── validators/                       可选业务校验器
├── plugin-boot.lock.json              框架版本、源摘要、生成文件清单
└── dist/插件名/                       完整可交付包
    ├── plugin.json
    ├── board.json
    ├── board_core/board_config.json   兼容宿主的生成副本
    ├── runtime/workflow.json         编译后的统一契约
    ├── plugin_boot/                  随包携带的运行库
    ├── scripts/flow.py
    ├── inspect_state.py
    ├── hooks/                        兼容入口
    ├── skills/                       组合后的最终技能与原资源
    └── agents/
```

开发版框架内部从八个模块起步：`config.py`、`compiler.py`、`engine.py`、`state.py`、`artifacts.py`、`context.py`、`errors.py`、`adapters/kanban.py`。路径助手先归 config/state，只有职责实际增长时再拆模块。

发布包携带 runtime，使用 Python 3.7.3 标准库，不要求接入项目联网安装依赖。检查语法之外还要验证标准库 API：lite 当前使用的 `Path.is_relative_to()` 不能直接进入 3.7.3 版本，应改为 `relative_to()` 加异常处理等兼容实现。

## 7. 状态和完成证据

状态继续采用项目级 JSON、跨进程文件锁、临时文件原子替换。`inspect`、`next`、`context` 都只读。

新状态版本的每个 Feature 至少包含：

```json
{
  "feature": "add-auth",
  "workflowDigest": "sha256:compiled-contract-digest",
  "revision": 6,
  "generation": 1,
  "cursor": {"nodeId": "plan", "status": "in_progress"},
  "activeAttempt": {
    "id": "attempt-opaque-id",
    "nodeId": "plan",
    "generation": 1,
    "inputDigest": "sha256:resolved-input-digest"
  }
}
```

外层保留 pluginId、schemaVersion、features。cursor 是流程位置的事实源；旧 checkpoint 与各节点显示状态由 adapter 派生。完成回执以节点 ID 记录在同一 state.json 的该 Feature 下，包含 attemptId、输入/输出摘要、validator 结果和完成时间，作为重试判断与校验依据。

- `begin` 第一次进入节点生成 attemptId；相同节点的有效 begin 重试复用 attempt，显式 resume 不创建并发 worker。
- `complete` 携带 attemptId 和预期 revision；相同请求重试返回已提交结果，不再前进一格；过期请求报修复指引。
- 输入发生变化时，完成校验拒绝旧 attempt，要求重新 begin 刷新上下文；产物摘要校验的是已观察到的文件版本，不代表宿主文件写入被事务锁住。
- `reopen` 要求 reason，增加 generation，清除目标及下游完成回执，保留旧文件供修改。保留文件不代表本轮完成。
- `workflowDigest` 不一致时拒绝修改并指明迁移方式；显示名称等纯展示字段不计入该摘要。首版不在运行中静默重排已有 Feature。
- state 已提交而日志写入失败时返回成功与 warning；日志是辅助记录，不作为回放状态的唯一依据。

基础校验：required text 必须存在且非空；json 必须可解析；file 必须存在且大小大于零；glob 至少匹配一个文件，所有匹配项都满足类型检查；校验实际路径未越出 Feature 目录。

空 outputs 合法，但 doctor 提示“该阶段没有配置机器完成证据”。complete 仍需有效 attempt 和显式成功声明。要检查代码编译、测试或计划任务完成情况，应配置对应 validator；一个非空报告不能证明代码正确。

业务 validator 采用独立 Python 脚本协议：JSON 输入、JSON 输出、明确 timeout；通过解释器加参数数组启动，不执行配置中的任意 shell 字符串。详见脚本契约。

## 8. 宿主协议与配置唯一来源

Kanban adapter 保持以下形状：

- 项目查询：`workflow + projects`；Feature 查询：`workflow + run`。
- 工作流模板：`ok/schemaVersion/mode/templates/nodes`，首版仅 standard。
- 会话上下文：`ok/message/sessionContext/agentmdLoadStatus/agentConfig` 五字段。
- 节点 runtimePolicy 使用原 agentMode/toolCustomConfig/subagentConfig 字段；转换为会话 agentConfig 时由 adapter 完成字段映射。
- hookLogRefs、watchRefs 及相对项目目录的产物路径由统一路径解析器生成。

根 `board_config.json` 是人工维护的唯一配置。构建生成 `runtime/workflow.json`、`board.json` 和兼容副本，不能反向编辑生成物。Runtime 根据统一契约派生 nextAction、context 和看板状态，避免独立维护三套“下一技能”逻辑。

knowledge starter 同步得到的部署单元和知识目录落入动态缓存，随后通过同一 adapter 刷新宿主导出；不改作者配置。发布内容与本机动态缓存分开，旧导出副本之间必须一致，更新失败保留上次有效缓存并可重试生成。

技能中可替换的路径变量只有 `${pluginPath}`、`${pluginWorkspace}`、`${projectDir}`、`${feature}`、`${systemId}`。输入输出路径由 Runtime 返回绝对路径，不新增 `${FEATURE_DIR}` 等变量。

当前宿主配置还使用 projectDirs 多参数、selectedDeployUnits JSON、sessionWorkspacePath 等传参槽。这些是现有宿主适配协议，不扩展成技能占位符。具体展开和逐参数转义由 adapter 按现有宿主协议处理；不能把任意 JSON 拼入 shell。

框架内部一律使用参数数组。只在宿主确实要求命令字符串时生成对应平台命令，显式带 workspace/project/feature，并验证中文、空格、引号路径。解释器按平台配置，doctor 验证其为 Python 3.7.3；脚本内启动子脚本使用 sys.executable。

## 9. 构建、升级与迁移

`build` 先完整校验并在临时目录生成结果，成功后替换框架拥有的 dist 目录。源码技能与 agents 不被覆盖。输出目录不是本框架生成或生成物有人工作业时，拒绝覆盖并给出另选输出目录的指引。

锁文件固定框架版本、starter 版本、作者配置与资源摘要、生成文件摘要；doctor 用这些摘要发现源码修改后未重新构建的情况。升级以重新构建独立目录并比较差异为主；第一版无需另做在线升级系统。任意脚本升级都必须通过相同的生成文件清单，避免 init 与升级漏文件。

lite 迁移顺序：

1. 固定四个技能的实际名称、当前 PRD 路径、plan 的 legacyPaths、code 的空 outputs 与 agent_team 策略。
2. 生成新作者配置，内部 id 使用 prd/specs/plan/code，通过 host.nodeIds 保持 biz.prd/dev.specs/dev.plan/dev.code。
3. 抽出通用 runtime 与适配器；复制既有 agents，移除技能中的重复状态更新段落，修正路径变量并更新技能日期版本。
4. 用临时目录完成新插件全过程，确认导出和技能调用路径。
5. 提供显式 `migrate-state --dry-run`/`--apply` 迁移工具：备份旧状态，保留旧 pluginId 与 `.autobizdevops`，将 checkpoint 映射为 cursor；完成过的阶段标记 legacy 完成来源，不伪造旧验证证据。
6. 只有插件身份、节点映射、产物语义一致才允许迁移。新插件回滚使用旧包和备份状态；不让旧脚本读取新状态格式继续写入。

旧 `update_state --checkpoint *_done` 如在新包中继续提供，必须要求 begin 已建立的有效 attempt，并携带 attemptId/revision；缺少时返回迁移提示。旧 CLI 的参数名字可以保留，但不能承诺所有旧完成调用零改动兼容。

## 10. 分阶段交付与验收

| 阶段 | 交付 | 可观察验收 |
|---|---|---|
| A：配置与构建 | schema、check、compiler、manifest/board 生成 | 修改顺序和产物只改 JSON；派生字段全量一致；未知字段和重复 ID 提供定位与修复方法；技能目录与节点不一致时 check 按名称报错 |
| B：通用 runtime | init/inspect/begin/complete/reopen/next、基础产物检查 | 两阶段 demo 和 lite 四阶段都能推进；缺输入、空输出、乱序完成不改状态；重复请求幂等 |
| C：技能接入与宿主联调 | 生命周期技能组合、兼容入口、context、selftest | 看板点击阶段调用正确技能；直接 slash 同样经过 begin；终点不误启动下一技能；中断后能继续；selftest 对 demo 和 lite 通过，对故意损坏的插件包报告失败 |
| D：迁移与可选能力 | lite 导入/状态迁移、knowledge starter、validator 协议 | 旧状态备份可恢复；知识失败保留缓存；禁用 knowledge 后最小插件仍运行 |

验证分四层：日常改动用 `check`、`doctor` 做静态一致性检查；接入者用 `selftest` 自测插件包和流程配置（两者见[基础脚本接口草案](./script-contracts.md)第 1 节）；框架用下列代表任务验证通用能力；技能执行效果和看板渲染在真实宿主中联调。前一层通过不能代替后一层。

代表任务验证：

- 分析 → 实现，两技能、一个必需产物，仅配置即可编排。
- lite 四技能，跨阶段读取 PRD/proposal/specs/design/plan，保留当前命名和策略。
- 插入 review 节点，验证只改配置和新增技能，不改 Python。
- 输出缺失、旧文件存在但阶段重开、旧 attempt 晚到、两个进程同时更新不同 Feature。
- 一个 validator 真正检查 JSON 结构，另一个故意失败，验证状态不错误提交。
- 中文/空格目录、glob 空匹配、大小写计划文件回退、路径越界。
- 技能改名后节点仍引用旧名、新增技能未绑定节点、源码修改后未重新构建。
- Python 3.7.3 在 darwin/linux/win32 的契约测试与真实看板联调。

首版成功标准：插件接入者能够通过配置完成一个新线性流程，拿到宿主可加载的包并通过 selftest 自测，技能执行与状态推进闭环可验证；框架内部不再出现 prd/plan/code 专用分支。

本轮产出仅为设计文档与配置样例；没有修改两个仓库的产品代码、技能或 agents，没有实施迁移、安装或发布。
