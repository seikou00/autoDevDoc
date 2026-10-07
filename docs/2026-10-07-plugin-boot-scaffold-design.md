# Plugin Boot：配置驱动的看板插件脚手架设计

> 日期：2026-10-07 ｜ 基线：`autobizdevops_lite`（AutoBizDevOps-Plugin-Lite 1.1.6）、`autobiz_kanban`（1.0.87）
> 状态：设计稿，未动代码。编译器原型已用 lite 实测验证（见 §2）。

## 0. 结论

插件作者只写一份 **`plugin.boot.json`**（约 80 行），加上 `skills/`、`agents/`。框架负责以下三件事：

1. **编译**：`plugin.boot.json` → 宿主所需的 `board_config.json` / `board.json` / `plugin.json`，checkpoint、状态、nextAction、转移、三平台命令全部按约定推导。
2. **运行时**：宿主和技能调用的 7 个入口脚本（看板查询、初始化、状态推进、会话注入、知识同步）由框架统一提供，作者不写 Python。
3. **体检**：`doctor` 做静态检查，`simulate` 跑整条生命周期冒烟，`package` 打包。

宿主协议不变。生成的 `board_config.json` 与 lite 现有文件语义等价。

## 1. Spring Boot 对照

| Spring Boot | Plugin Boot | 说明 |
|---|---|---|
| Initializr | `boot.py new` / `add-stage` | 一次性生成工程与技能骨架，之后不再改写技能正文 |
| `application.yml` | `plugin.boot.json` | 作者唯一需要写的配置 |
| Auto-configuration | 约定推导（§4.3） | 能推导的字段不让作者写 |
| `@Bean` 覆盖 | 阶段级覆盖字段 + `extra` 透传 | 默认值不满足时的逃生口 |
| Starter | `plugin_boot` 运行时包，知识库作为可选 starter | `knowledge.enabled` 开关 |
| Actuator health | `doctor` / `simulate` | 静态检查 + 生命周期冒烟 |
| `target/*.jar` | `dist/<pluginId>/` + zip | 运行时回写只发生在产物里，不污染源码 |

## 2. 为什么要做：lite 实测出的问题

| # | 问题 | 证据 |
|---|---|---|
| P1 | 配置约 83% 是可推导的冗余 | 原型用 87 行 `plugin.boot.json` 编译出的结果，与 lite 509 行 `board_config.json` 逐字段比对，**只有 1 处差异**（即 P3） |
| P2 | 冗余副本之间已经漂移 | lite 的 `tests/` 写的产物是 `REQUIREMENTS.md`，配置要求的是 `PRD.md`：90 个测试在 3.14 下 26 个失败/错误，其中 24 个报 `必需产物缺失或为空: PRD.md`；README 也写的是 `REQUIREMENTS.md`；README 声称存在的导出副本 `board.json` 实际不在仓库中 |
| P3 | 运行时回写泄漏进源码 | `sync_agents.py --write-board-config` 把本机绝对路径 `C:\Users\80319167\...\sys` 写回了 `inspectCommands.win32.knowledge_path` 并被提交 |
| P4 | 三平台命令手抄三份 | `inspectCommands` 共 3×11 个键，差异只有 `python3`/`python` 和 `--platform` |
| P5 | 技能正文硬编码 checkpoint 名 | 技能里写死 `--checkpoint plan_in_progress`；阶段一改名技能就断，也没法跨插件复用 |
| P6 | 运行时与具体插件耦合 | `PLUGIN_ID` 常量、`.autobizdevops` 硬编码在 4 处；`board_core/context.py` 引用了不存在的 `references/workflow.md` 和已改名的 `autodev-onlycode`（只有测试在用） |
| P7 | 违反 Python 3.7.3 下限 | `Path.is_relative_to`（3.9+）导致 3.7.3 下 41 个失败/错误，报错输出中有 78 行指向 `is_relative_to` |
| P8 | 技能占位符越界 | `autodev-sepc` 使用了白名单外的 `${FEATURE_DIR}`，该变量不会被宿主替换 |

## 3. 目标与非目标

**目标**
- 作者面：一份配置 + 技能目录，就能得到可安装的插件。新增或调整阶段只改配置。
- 宿主面：`board_config.json` 结构、入口脚本命令行、各脚本输出 JSON 形状全部保持与 lite 一致，作为**宿主协议 v1** 冻结。
- 框架代码（编译器 + 运行时）全部兼容 Python 3.7.3。

**非目标（MVP 不做，见 §11 路线图）**
- 非线性拓扑：kanban 的 `templates` 节点子集、`dynamicStages`、`needs_fix` 回流、`skipPolicy`。
- 宿主 `hooks.json` 守卫生成（PreToolUse 等）。
- 跨插件共享技能包。

## 4. 作者配置 `plugin.boot.json`

### 4.1 完整示例（lite 迁移版，已实测）

```json
{
  "bootVersion": 1,
  "plugin": {
    "id": "autodev-planning-kanban",
    "name": "AutoBizDevOps-Plugin-Lite",
    "version": "1.1.6",
    "description": "需求、规格、计划与增量编码四阶段插件，知识同步、上下文加载。",
    "author": {"name": "Local developer"},
    "keywords": ["requirements", "specs", "planning", "incremental-code", "kanban"]
  },
  "workflow": {"label": "需求开发"},
  "knowledge": {
    "enabled": true,
    "repo": {
      "url": "https://gitee.paas.cmbchina.cn/S992391/LF39_Product_Knowledge.git",
      "sshUrl": "git@gitee.itc.cmbchina.cn:S992391/LF39_Product_Knowledge.git",
      "ref": "master"
    },
    "syncAction": {
      "slashSkill": "knowledge-sync",
      "userMessage": "请针对${projectCode}项目发起知识沉淀，这个是 token：${leanToken}",
      "dialogTips": "发起知识沉淀"
    },
    "deployUnits": ["LB47.02_complycockpit", "...共 23 个"]
  },
  "stages": [
    {
      "id": "biz.prd", "label": "需求清洗", "skill": "autobiz-prd",
      "outputs": [{"id": "requirements", "label": "结构化需求", "path": "PRD.md"}]
    },
    {
      "id": "dev.specs", "label": "规格生成", "skill": "autodev-sepc",
      "runtime": {"agentMode": "multi"},
      "outputs": [
        {"id": "proposal", "label": "变更提案", "path": "proposal.md"},
        {"id": "specs", "label": "行为规格", "path": "specs/*/spec.md"},
        {"id": "design", "label": "技术设计", "path": "design.md"}
      ]
    },
    {
      "id": "dev.plan", "label": "任务计划", "skill": "autodev-plan",
      "description": "任务计划；产物：plan.md，包含输入文件、实现范围、任务依赖图和 Phase 划分。",
      "runtime": {
        "agentMode": "multi",
        "disableBuiltinSubagents": ["Explore", "critic"],
        "customSubagents": ["agents/explore.md", "agents/critic_autodev_plan_zh.md"]
      },
      "outputs": [{"id": "plan", "label": "实施计划", "path": "plan.md", "legacyPaths": ["PLAN.md"]}],
      "nextAction": {"done": {"userMessage": "实现当前feature", "dialogTips": "计划已完成；用户要求实施时进入增量编码。"}}
    },
    {
      "id": "dev.code", "label": "增量编码", "skill": "autodev-code",
      "description": "实现当前 Feature 的 plan.md，你应该先读技能，理解技能后在进行任务规划",
      "runtime": {"agentMode": "agent_team"},
      "nextAction": {
        "active": {
          "userMessage": "实现当前feature,先调研清楚实施计划，再由协调者按phase分阶段分配worker实施",
          "dialogTips": "当前阶段：增量编码。team 模式按 Phase 分发，worker 开始前读取技能与计划。"
        },
        "done": {"dialogTips": "编码已完成。"}
      }
    }
  ]
}
```

注意：`inputs` 一处都没写。lite 每个阶段的输入恰好等于"全部上游产物"，正好落在默认约定上。

### 4.2 字段表

**顶层**

| 字段 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `bootVersion` | 是 | — | 配置格式版本，当前为 `1` |
| `plugin.id` | 是 | — | 写入 `state.json.pluginId`，用于拒绝其他插件的状态 |
| `plugin.name/version/description/author/keywords` | name、version 必填 | — | 生成 `plugin.json` |
| `plugin.stateDir` | 否 | `.autobizdevops` | 项目内状态与产物根目录 |
| `workflow.label` | 否 | `plugin.name` | 模板名，以及 dialog_tips 中的插件名 |
| `knowledge` | 否 | 关闭 | 知识 starter；开启后生成 `agentsRepo` / `knowledge_config` / `supported_deploy_units` / `knowledge_path` / `pull_knowledge` |
| `host.dialogTips` / `host.systemPrompt` | 否 | 按约定生成 | 覆盖同名宿主键 |
| `host.commands` | 否 | — | 按键覆盖 `inspectCommands`（三平台同时生效） |
| `conventions` | 否 | §4.3 模板 | 覆盖文案模板 |
| `validators` | 否 | — | 具名的参数化校验器（§6.1） |
| `stages` | 是 | — | 至少一个，**数组顺序即流程顺序** |

**阶段**

| 字段 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `id` | 是 | — | `<group>.<stage>`，例如 `dev.plan` |
| `label` | 是 | — | 中文显示名 |
| `skill` | 是 | — | `skills/<skill>/SKILL.md` 必须存在；一个技能只能绑定一个阶段 |
| `outputs` | 否 | `[]` | `{id, label, path, required=true, artifactType="file", legacyPaths?}`，`path` 相对 FEATURE_DIR，支持 glob |
| `inputs` | 否 | `"upstream"` | `"upstream"` 表示全部上游产物；也可以写成产物 id 列表来收窄范围 |
| `runtime` | 否 | 不输出 runtimePolicy | `agentMode`（solo/multi/agent_team）、`task`（默认 true）、`disableBuiltinSubagents`、`customSubagents` |
| `nextAction.active` / `.done` | 否 | 按约定生成 | 部分覆盖 `{slashSkill, userMessage, dialogTips}`；`active` 同时作用于 not_started 和 in_progress |
| `description` | 否 | `{label}；产物：{outputs}` | |
| `validators` | 否 | `[]` | 引用 §6.1 的校验器名 |
| `stage` | 否 | id 的点后段 | checkpoint 前缀 |
| `group` | 否 | id 的点前段首字母大写 | |
| `extra` | 否 | — | 原样合并进编译后的节点，作为逃生口；`doctor` 会提示 |

### 4.3 约定推导（auto-configuration）

| 编译产物字段 | 推导规则 | 覆盖方式 |
|---|---|---|
| `node.order` | `(下标+1)×10` | 调整数组顺序 |
| `node.group` | `biz.prd` → `Biz` | `stage.group` |
| `node.checkpoints` | `<stage>_in_progress`、`<stage>_done` | `stage.stage` |
| `node.states[not_started/in_progress].nextAction` | 本阶段技能 + `请使用 /{skill} 处理当前 Feature，先读取现有状态和产物。` + `当前阶段：{label}。` | `nextAction.active` |
| `node.states[done].nextAction` | 下一阶段技能 + `下一阶段：{nextLabel}。`；末阶段为空技能 + `{label}已完成。` | `nextAction.done` |
| `artifacts.inputs` | 上游 outputs 的完整副本（含 `legacyPaths`） | `stage.inputs` |
| `workflow.checkpoints` | 线性链；initial 为首阶段开始态；stageLabels 为 `{label}进行中` / `{label}完成` | `conventions` |
| `workflow.transitions` | `<a>-to-<b>`，从 done 到下一阶段的 in_progress | — |
| `workflow.templates.standard` | `kind=profile`，description 为阶段链 `A → B → C。` | `workflow.label` |
| `checkpointSuffixState` | 固定常量 | — |
| `inspectCommands.<platform>` | 固定命令模板 × darwin/linux/win32（win32 用 `python`） | `host.commands` |
| `dialog_tips` | `当前为{workflow}插件：{阶段链}。请描述目标与验收标准。` | `host.dialogTips` |
| `system_prompt_inject` | 由 `stateDir` 拼出 FEATURE_DIR / PLUGIN_ROOT | `host.systemPrompt` |
| `knowledge_path` | `${pluginPath}/sys`（源码中只保留占位符） | 运行时由 `pull_knowledge` 写进 dist |

变量分两套，互不冲突：编译期变量用单花括号 `{label}`，编译时替换；宿主变量 `${feature}` 等原样透传给宿主。

## 5. 脚本设计

### 5.1 整体结构

```text
作者工程（git 仓库）                      框架 plugin-boot
├── plugin.boot.json   ← 唯一配置           ├── boot.py            开发期 CLI
├── skills/<skill>/SKILL.md                 ├── plugin_boot/       运行时包（会被复制进插件）
├── agents/*.md                             ├── compiler/          编译器（只在开发期使用，不分发）
└── extensions/validators/*.py（可选）      └── templates/         new/add-stage 用的骨架
            │
            │  boot.py compile / package
            ▼
dist/<pluginId>/                    ← 宿主加载的就是这个目录
├── plugin.json                     生成
├── board.json                      生成（与下一个文件内容相同，兼容按此文件名读取的宿主）
├── board_core/board_config.json    生成，宿主协议 v1
├── board_core/boot.lock.json       生成，框架私有：校验器参数、技能→阶段索引、生成清单与哈希
├── inspect_state.py                入口 shim
├── hooks/{init_workspace,update_state,update_checkpoint,inspect_workflow_templates,
│         render_session_context,sync_agents}.py   入口 shim
├── plugin_boot/                    运行时（复制）
└── skills/ agents/ extensions/     从作者工程复制
```

运行时只读编译产物，不再做任何推导。宿主和运行时看到的是同一份配置。

### 5.2 开发期 CLI：`boot.py`

所有子命令都在作者工程根目录执行，或用 `--plugin <dir>` 指定工程目录。输出 JSON，成功退出码 0，失败 1。

| 子命令 | 作用 | 关键参数 | 产出 |
|---|---|---|---|
| `new <pluginId>` | 生成工程骨架 | `--stages biz.prd:autobiz-prd,dev.plan:autodev-plan`、`--knowledge` | `plugin.boot.json`、每个阶段的技能骨架、`.gitignore`（忽略 `dist/`） |
| `add-stage <stageId>` | 追加或插入阶段 | `--skill`、`--label`、`--after <stageId>` | 改写 `plugin.boot.json`；技能不存在时生成骨架 |
| `compile` | 编译 | `--check`：只比对、不写入，用于 CI | `dist/<pluginId>/` 中的生成文件 |
| `doctor` | 静态体检（§7） | — | 问题列表；有 error 级问题时退出码 1 |
| `simulate` | 生命周期冒烟（§8） | `--keep`：保留临时工作区 | 每个阶段的通过/失败明细 |
| `package` | `compile` → `doctor` → `simulate` → 打 zip | — | `dist/<pluginId>-<version>.zip` |

**技能骨架只生成一次，之后不再改写正文**。仓库曾删掉自动生成技能正文契约块的机制（2026-07-02），这里沿用这个边界：骨架之后的漂移交给 `doctor` 发现，不靠重新生成来覆盖。骨架内容如下：

````markdown
---
name: autodev-plan
description: <待填写>
version: v1.0.10071
---

# autodev-plan

## 产物协议

- 输入：`${pluginWorkspace}/${projectDir}/.autobizdevops/features/${feature}/PRD.md`
- 输出：`${pluginWorkspace}/${projectDir}/.autobizdevops/features/${feature}/plan.md`

## 技能状态维护

- 技能开始执行
```bash
python "${pluginPath}/hooks/update_state.py" --feature "${feature}" --skill autodev-plan --phase start
```
- 技能执行完成后
```bash
python "${pluginPath}/hooks/update_state.py" --feature "${feature}" --skill autodev-plan --phase done
```
````

### 5.3 运行时入口脚本（随插件分发，作者不改）

| 宿主键 / 调用方 | 脚本 | 职责 | 对应的 lite 现有代码 |
|---|---|---|---|
| `project_status`、`feature_status` | `inspect_state.py --mode project\|run` | 只读看板 JSON | `board_core/inspect.py` |
| `create_project`、`create_feature` | `hooks/init_workspace.py` | 初始化，重复执行保留进度 | `runtime.initialize` |
| 技能 | `hooks/update_state.py` | 状态推进、产物校验、validators、reopen、dry-run | `runtime.update_state` |
| 技能（兼容旧名） | `hooks/update_checkpoint.py` | 同上 | 同上 |
| `dynamic_workflow` | `hooks/inspect_workflow_templates.py` | 模板清单 `autobizdevops.workflow.templates.v2` | `cli.templates_main` |
| `session_context_inject` | `hooks/render_session_context.py` | 五字段协议；agentConfig 按 nextAction 同源解析；知识关闭时只输出工作区层 | `render_session_context.py` |
| `pull_knowledge` | `hooks/sync_agents.py --write-board-config` | 知识同步，只回写 dist 中的运行时字段 | `sync_agents.py` |

**`update_state.py` 新增与阶段命名解耦的写法**（`--checkpoint` 保留兼容）：

```text
--skill <name> --phase start   →  <stage>_in_progress
--skill <name> --phase done    →  <stage>_done
```

这样技能正文只引用自己的名字。阶段改名不会让技能失效，同一个技能也能放进别的插件、挂在不同的阶段 id 下。

### 5.4 运行时包 `plugin_boot/` 模块划分

| 模块 | 职责 | 来源 |
|---|---|---|
| `config.py` | 加载 `board_config.json` + `boot.lock.json`；按 id、技能、checkpoint 建索引，并记录每个产物由哪个阶段产出 | 新增 |
| `paths.py` | workspace / project / feature 解析与越界检查（兼容 3.7，替换 `is_relative_to`） | `runtime.py` + `hooks/paths.py` |
| `state.py` | `state.json` 读取校验、原子写、跨进程锁、`hooks.ndjson` | `runtime.py` |
| `artifacts.py` | glob / `legacyPaths` 匹配、非空校验 | `runtime.artifact_files` |
| `transitions.py` | 转移合法性、reopen、dry-run | `runtime.prepare_update` |
| `validators/` | 注册表、内置参数化校验器、extensions 自动发现 | 新增，参照 kanban `VALIDATORS` |
| `board.py` | run / project 看板 payload | `inspect.py` |
| `policy.py` | runtimePolicy → agentConfig | `render_session_context._agent_config` 等 |
| `knowledge/` | 清单解析、同步、分层渲染（starter） | `agents_repo.py`、`sync_agents.py`、`render_session_context.py` |
| `errors.py` | `BootError(code, where, message, fix)` 与统一 JSON 输出 | 新增 |
| `cli.py` | 各入口的 argparse | `cli.py` |

`PLUGIN_ID` 和 `.autobizdevops` 改为从配置读取（`plugin.id`、`plugin.stateDir`）。删除 `board_core/context.py` 的死代码。

## 6. 扩展点

### 6.1 Validators

执行时机：`update_state` 推进到 `*_done` 时，先校验必需产物存在且非空，再按阶段配置的顺序执行 validators。全部通过才落盘。

两种来源，按名字解析，先查注册表，再查文件：

```json
"validators": {
  "plan_has_phases": {"use": "required_headings", "artifact": "plan", "headings": ["## Phase"]}
},
"stages": [{"id": "dev.plan", "validators": ["plan_has_phases", "plan_dag_acyclic"]}]
```

- **内置参数化**（不写代码）：`required_headings`、`json_valid`、`min_files`
- **自定义**：`extensions/validators/plan_dag_acyclic.py`

```python
def validate(ctx):
    """ctx.feature_dir / ctx.artifact(id) -> [Path] / ctx.params；返回空列表表示通过。"""
    return [{"message": "...", "fix": "..."}]
```

名字解析不到时，编译报 `unknown_validator`。validator 只做结构校验，模型自己能写出来的内容，不能当成"人确认过"的门。

### 6.2 预留（MVP 不实现，配置键先保留）

- `context.providers`：自定义 session context 层。
- `host.hooks`：生成宿主 `hooks.json`（PreToolUse 守卫）。
- `skillSources`：从共享目录或 git 引入技能（starter 复用）。

## 7. 错误协议与 `doctor`

### 7.1 统一错误形状

编译期和运行时用同一种形状。**编译期一次收集全部错误**，避免作者改一处跑一次：

```json
{"ok": false, "errors": [
  {"code": "input_not_produced_upstream", "where": "stages[1].inputs",
   "message": "输入 plan 没有被任何上游阶段产出",
   "fix": "把产出 plan 的阶段排到本阶段之前，或从 inputs 删除它"}
]}
```

运行时的 `fix` 指向**产出该产物的阶段技能**（编译期已经建好产物到阶段的索引），只说明缺什么、去哪里补：

```json
{"code": "artifact_missing", "where": "dev.specs.inputs.requirements",
 "message": "必需产物缺失或为空: PRD.md",
 "fix": "该产物由 /autobiz-prd 产出；回到需求清洗阶段生成后重试"}
```

### 7.2 编译期错误码

`duplicate_stage_id`、`skill_used_twice`、`skill_missing`、`duplicate_artifact_id`、`input_not_produced_upstream`、`artifact_path_escape`（绝对路径、`..`、反斜杠）、`checkpoint_collision`、`unknown_validator`、`custom_subagent_missing`、`invalid_agent_mode`、`unknown_field`（拼错字段名时给出最接近的合法字段）。

### 7.3 `doctor` 检查清单

| 级别 | 检查项 | lite 现状 |
|---|---|---|
| error | 配置能通过编译（§7.2） | 通过 |
| error | `SKILL.md` frontmatter 的 `name` 与目录名一致，且有 `version` | 待查 |
| error | 技能正文中的 `--checkpoint X` / `--skill Y` 都属于本阶段 | 通过 |
| error | 技能占位符只用 `${pluginPath}`、`${pluginWorkspace}`、`${projectDir}`、`${feature}`、`${systemId}` | **`autodev-sepc` 使用 `${FEATURE_DIR}`** |
| error | 技能中调用的脚本以 `${pluginPath}/` 开头（绝对路径） | 通过 |
| error | `dist/` 中的生成物与当前配置一致（`compile --check`） | lite 现有 `board.json` 缺失 |
| warn | 使用了 `extra` 逃生口 | — |
| warn | `extensions/` 中的 Python 不能用 3.7 编译 | — |

## 8. `simulate`：用配置跑整条生命周期

在临时工作区按 `stages` 顺序依次执行：

1. `createProject` → `createFeature`，断言 checkpoint 为首阶段开始态。
2. 对每个阶段：
   - `--phase start`，断言看板 `currentNodeId` 正确。
   - 不写产物直接 `--phase done`，**断言被拒且报错码是 `artifact_missing`**。
   - 写入占位产物（glob 取一个具体路径，例如 `specs/*/spec.md` 写成 `specs/sample/spec.md`），若 `tests/fixtures/<artifactId>/` 存在则优先使用。
   - `--phase done`，断言成功。
   - 断言 `session_context_inject` 的 `agentConfig` 等于下一阶段（nextAction 目标）的 runtimePolicy。
3. 对首阶段执行 `--reopen --reason`，断言下游节点全部回到 not_started。

依赖真实内容的自定义 validator，在没有 fixture 时标为 `skipped` 并列出，不算失败。

lite `tests/test_workflow.py` 里那类按配置手写的生命周期断言由 `simulate` 生成，配置一变断言随之变化，避免 P2 那样的漂移。

## 9. 兼容与版本

- **宿主协议 v1 冻结**：`board_config.json` 结构、入口脚本参数、各脚本输出 JSON 形状都由框架的 golden 测试守护。
- **状态兼容**：`state.json` 的 `schemaVersion: 1`、`pluginId` 校验、`legacyPaths` 行为不变；lite 用户已有的状态可以直接读取。
- **`bootVersion`**：配置格式升级时由编译器做迁移提示，不静默兼容。
- **Python**：编译器和运行时都兼容 3.7.3。框架 CI 同时用 `/usr/local/bin/python3.7`（3.7.3）和最新版 Python 跑测试，测试里不用 `call.args` / `call.kwargs`。

## 10. lite 迁移（第一个样板插件）

1. 把 `board_core/{runtime,inspect,cli}.py` 和 `hooks/{render_session_context,agents_repo,sync_agents,paths}.py` 抽进 `plugin_boot/`，去掉 P6 列出的硬编码，修复 P7。
2. 落地 §4.1 的 `plugin.boot.json`。
3. golden 测试：`compile` 结果与现有 `board_config.json` 语义等价，只允许 `win32.knowledge_path` 一处差异。**原型已验证通过**。
4. 技能修改（按规则同步更新版本号）：状态维护行改为 `--skill/--phase`；`${FEATURE_DIR}` 改为白名单占位符拼出的路径。
5. 删除被 `simulate` 覆盖的手写生命周期测试；保留知识渲染相关测试。

**验收**
- `boot.py package` 在 3.7.3 和最新版 Python 上都通过。
- 宿主加载 `dist/autodev-planning-kanban/` 后，看板、创建 Feature、会话注入、状态推进的行为与 1.1.6 一致。

## 11. 分期

| 期 | 内容 | 完成标志 |
|---|---|---|
| P0 | 编译器、运行时抽取、7 个入口 shim、`compile` / `doctor`、lite 迁移 | §10 验收通过 |
| P1 | `simulate`、`new` / `add-stage`、validators（内置 + extensions）、`package` | 用 `new` 从零建一个 2 阶段插件，在宿主中跑通 |
| P2 | 拓扑扩展：节点子集模板（drop 语义）、可选阶段（dynamicStages）、`needs_fix` 回流；`host.hooks` 生成；`skillSources` | kanban 的 `lean` 模板可以用 boot 配置表达 |

## 12. 待决问题

1. **框架放在哪里**：建议先在 lite 仓库里孵化（新增 `plugin_boot/` + `boot.py`，lite 自身即样板），等第二个插件接入时再拆成独立仓库。
2. **构建产物位置**：建议输出到 `dist/<pluginId>/`，源码仓库只保留作者文件，运行时回写也不会污染源码。前提是宿主能从任意目录加载开发中的插件，需要确认；如果宿主只能加载源码根目录，就改为原地生成，用 `boot.lock.json` 记录哪些文件是生成的。
3. **MVP 拓扑范围**：建议只做线性流程 + reopen，kanban 的模板子集、动态阶段、needs_fix 放到 P2。
4. **技能状态命令**：是否接受 `--skill/--phase` 作为推荐写法（`--checkpoint` 继续兼容）。
