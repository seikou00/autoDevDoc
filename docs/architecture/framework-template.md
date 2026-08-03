# AutoBizDevOps 框架模版

本文把 AutoBizDevOps Kanban 插件抽象成一套可复用的框架模版：先讲清楚框架的两大支柱是什么、为什么这样设计，再给出把这套框架实例化到新组织、新流程时需要动哪些定制点。本仓库即参考实现，文中提到的文件均可在仓库中找到。

适合读者：要理解框架整体设计的人、要基于这套框架搭建自己流程的人。面向新手的操作说明见 [AUTOBIZDEVOPS_新手使用说明.md](../guides/AUTOBIZDEVOPS_新手使用说明.md)。

---

## 1. 框架定位

一句话概括：插件基于多阶段规格驱动开发 + 外置状态机 + Hook 校验，把复杂需求拆解为多个子任务（纵向）和多个确定性阶段（横向），按确定性步骤推进，支持横跨多个 repo / 发布单元的开发。

它针对的是 LLM agent 做长链路开发时的三个典型失效模式：

| 失效模式 | 表现 | 框架的对策 |
| --- | --- | --- |
| 跳步 | 需求没确认就写代码，测试没跑就宣布完成 | 外置状态机 + checkpoint 合法转移校验 |
| 脑补 | 缺信息时凭训练数据发明字段、接口、业务规则 | 规格驱动 + 产物契约 + 知识库注入真实约束 |
| 自证完成 | 执行者自己给自己打通过 | 独立评审节点 + Hook 产物门禁 + 只读报告的验收汇总 |

框架由两大支柱构成：

1. **确定性流程引擎**：多阶段规格驱动 + 外置状态机 + Hook 校验（第 2 章）。
2. **知识库增强的 agent runtime**：领域和组织约束驱动，系统级 + 服务级两级知识库，统一的上下文管理与注入机制（第 3 章）。

第一支柱管"按什么步骤做、做到哪一步了、能不能进下一步"；第二支柱管"在谁的地盘上做、要遵守谁的规矩"。两者在 runtime 汇合：状态机决定当前该执行哪个 Skill，知识库决定这个 Skill 的会话里注入哪些组织约束。

---

## 2. 支柱一：确定性流程引擎

### 2.1 横向拆解：确定性阶段

一次需求被拆成 Biz / Dev / Ops 三大阶段，标准工作流共 11 个主干节点，全部登记在 `board_core/board_config.json` 的 `workflow.nodes` 中：

```
Biz:  biz.discuss 需求澄清 -> biz.prd PRD 生成
Dev:  dev.specs 行为规格 -> dev.plan 技术设计与计划 -> dev.code 代码实现
      -> dev.review 需求实现评审 -> dev.utest 单元测试 -> dev.e2e E2E
      -> dev.verify 验收汇总
Ops:  ops.cicd CI/CD -> ops.archive 归档
```

每个节点是一个四元组：

- **Skill**：执行该节点的能力模块（如 `autodev-code`、`autodev-utest`），自包含全部执行指令，不引用松散参考文档。
- **输入契约（Source Bundle）**：该节点声明要读哪些上游产物，以及产物缺失时如何降级（详见 2.5）。
- **输出产物（Artifact）**：该节点必须落盘的文档或证据，如 `PRD.md`、`PLAN.md`、`UNIT_TEST_REPORT.md`。
- **Checkpoint**：节点进度状态，命名为 `<前缀>_<后缀>`，后缀取自 `checkpointSuffixState`：`in_progress` / `done` / `needs_fix` / `archived`。

节点之间的合法转移显式登记在 `workflow.transitions` 中（例如 `dev.plan done -> dev.code in_progress`），不靠模型自觉。`needs_fix` 是唯一的回流出口：E2E 或 Verify 发现问题时，按报告指示回流到某个上游阶段修复，而不是就地改报告。

标准流程的 checkpoint 状态流转如下。主干与回流边取自 `workflow.checkpoints.transitions`；`plan_done` 处的详设分叉是动态节点在运行时编译进来的（见图后说明）：

```mermaid
flowchart TD
    subgraph Biz
        d1[discuss_in_progress] --> d2[discuss_done]
        d2 --> p1[prd_in_progress] --> p2[prd_done]
    end

    subgraph Dev
        s1[specs_in_progress] --> s2[specs_done]
        s2 --> pl1[plan_in_progress] --> pl2[plan_done]
        pl2 -->|需要详设| dd1[detail_design_in_progress] --> dd2[detail_design_done]
        pl2 -->|不需要| c1
        dd2 --> c1[code_in_progress] --> c2[code_done]
        c2 --> r1[requirements_eval_in_progress] --> r2[requirements_eval_done]
        r2 --> u1[unit_test_in_progress] --> u2[unit_test_done]
        u2 --> e1[e2e_in_progress] --> e2[e2e_done]
        e2 --> v1[verify_in_progress] --> v2[verify_done]
    end

    subgraph Ops
        cc1[cicd_in_progress] --> cc2[cicd_done] --> ar[archived]
    end

    p2 --> s1
    v2 --> cc1

    e1 -->|失败| nf[needs_fix]
    v1 -->|失败| nf
    nf -. 回流 .-> d1
    nf -. 回流 .-> p1
    nf -. 回流 .-> s1
    nf -. 回流 .-> pl1
    nf -. 回流 .-> c1
    nf -. 回流 .-> cc1
```

基础配置里 `plan_done` 只通向 `code_in_progress`；用户在该处选择"需要详设"时，动态节点 `detail_design_before_code` 把 `enableTargetCheckpoint`（进详设）和 `skipTargetCheckpoint`（直接编码）编译进实际工作流，即图中的分叉。另一个动态入口 `frontend_before_specs`（HTML 转前端，插在 `dev.specs` 之前）机制相同，图中省略。lean 工作流是同一状态机的子集：specs -> code -> archive。

### 2.2 纵向拆解：子任务

横向阶段解决"流程走到哪"，纵向拆解解决"一个阶段内部怎么消化复杂度"。逐层递进：

```
PRD.md            需求是什么（用户故事、验收标准、关键约束）
proposal.md       这次变更的提案边界
specs/<capability>/spec.md   按能力(capability)拆分的行为契约，只写外部可观察行为
design.md         API 决策、数据决策、技术设计、风险
PLAN.md           按业务闭环拆分的可执行任务清单
```

拆任务的原则是**业务闭环，不是代码步骤**：`PLAN.md` 里的一个任务应该是"完成订单导出的筛选与 CSV 生成"这种可独立验证的闭环，而不是"新增 DTO""修改 Controller"。代码阶段每次只处理一个任务，完成后验证、更新 `PLAN.md` 中的任务状态和验证证据，再进下一个。

### 2.3 外置状态机

状态不在模型的上下文里，在磁盘上：`.autobizdevops/state.json` 记录每个 Feature 的当前 checkpoint、工作流类型和运行信息，由脚本读写，禁止手工编辑。状态落盘换来三个性质。可恢复：会话中断、上下文丢失后，新会话读一次 state 就能接着干。可校验：Hook 在写文件前拿状态判断"这个动作在当前 checkpoint 下合不合法"。可观测：UI 看板和 `read_state_json.py` 从同一份状态渲染，没有第二事实来源。

工作流本身是**编译出来的**，不是硬编码的。`board_core/workflow_compiler.py` 按三层配置合成当前 Feature 的实际节点序列：

| 配置层 | 位置 | 作用 |
| --- | --- | --- |
| 模板 templates | `workflow.templates` | `standard`（完整主干）/ `lean`（specs -> code -> archive）/ custom（必含 code 与 archive，其余自选） |
| 剖面 profiles | `workflow.profiles` | 入口分流。如 `frontend_before_specs`：在 `dev.specs` 前插入 `dev.frontend`（HTML 转前端） |
| 动态节点 dynamicStages | `workflow.dynamicStages` | 流程中按需开启。如 `detail_design_before_code`：到达 `plan_done` 时询问用户，选"需要"则在 `dev.plan` 后插入 `dev.detail_design`，选"不需要"直接进 `code_in_progress` |

围绕状态机有四个标准操作脚本：

```
read_state_json.py                       读状态（全部 Feature 或单个）
hooks/resolve_next_skill.py              按当前 checkpoint 解析下一步该执行的 Skill
hooks/update_checkpoint.py               推进 checkpoint（唯一合法写入口）
hooks/inspect_skill_contract.py          按当前工作流合成某 Skill 的真实输入输出契约
```

### 2.4 Hook 校验：把规则从提示词变成拦截器

提示词里的"你不能 X"会被绕过，Hook 不会。框架在 `hooks/hooks.json` 中注册 PreToolUse 拦截器，在 agent 每次写文件前机械执行：

| Hook | 校验内容 | 阻断语义 |
| --- | --- | --- |
| `state_checkpoint.py state-done` | 当前写操作对应的状态转移是否在 `transitions` 合法集合内 | "非法的路径转移"，停止任务询问用户 |
| `state_checkpoint.py autodev-lifecycle` | 当前节点声明的上游产物是否齐备 | "缺少产物"，停止任务补齐产物 |
| `check-secrets-new.py` | 写入内容是否含密钥 | 阻断落盘 |
| `performance_checker.py` | 命令执行监控 | — |

Hook 是流程的下界，不是全部。只写一句"请确认后继续"的声明式门，会被最低成本解释绕过；经验上有效的阶段门由四要素构成：展示模板、工具协议、硬禁令/反模式、自由表达规则。关键确认点（需求问题清单、是否进 Plan、是否要详设、CI/CD 是否完成、是否归档）都必须真实等待用户表态，不能默认"用户已确认"。

防"自证完成"有专门的结构性设计：`dev.review` 节点由独立 reviewer 只读真实 git diff、规格、设计和计划，产出 `REQUIREMENTS_EVAL.md`；主 agent 只能提交 `completion-proposal.json`，不能替 reviewer 写结论。`dev.verify` 只读上游单测和 E2E 报告做映射汇总，不再运行任何测试。

### 2.5 产物契约与降级

每个节点在 `board_config.json` 中声明输入产物清单，每项含 `path`、`required` 和唯一的 `extract` 字段 `degrade`。契约只规定"缺了怎么办"，不规定"该怎么读"，读取重点和读取方式由 Skill 自己掌握。例如详设节点：

```json
{ "id": "specs", "path": "specs/**/*.md", "required": true,
  "extract": { "degrade": "无 specs 时与用户确认行为预期" } }
```

配套两条 bundle 语义：

- **Bundle 即边界**：Skill 只读契约声明的输入，不越权翻上游其他文档。
- **不选则不依赖**：lean / custom 工作流没选的节点，其产物不会出现在任何下游契约里；`inspect_skill_contract.py` 按当前工作流动态合成，而不是按标准流程静态假设。

降级的统一姿势是"少一点、说出来、别伪造"：缺产物时按 degrade 规则收窄工作范围并告知用户，绝不手工造空文件糊弄门禁。

### 2.6 横跨多个 repo / 发布单元

框架把"流程产物"和"业务代码"物理分开，再用索引把多个代码仓库挂进来：

```
项目产物目录（PROJECT_PLUGIN_DIR）
  .autobizdevops/state.json            状态
  .autobizdevops/features/<id>/        本 Feature 的全部过程产物
  .autobizdevops/archive/              归档

代码工作区（CODE_WORKSPACE，可以是协调目录）
  AGENTS.md                            索引：前端/后端/多仓库入口、约束、命令
  frontend-app/   backend-service/     一个或多个真实仓库
```

跨仓库的关键机制：

- **部署单元（deploy unit）是发布边界的一等公民**：`board_config.json` 的 `supported_deploy_units` 登记可选单元；创建 Feature 时用户选中本次涉及的单元，选择结果驱动知识库注入（见第 3 章）。
- **协调目录模式**：前后端分仓时，`AGENTS.md` 放在协调目录，写清每个仓库的路径与角色，agent 顺着索引进入各仓库。
- **变更归属显式化**：跨仓库任务必须在 `completion-proposal.json` 中写清 `affected_repositories`，独立评审按此核对每个仓库的真实 diff。

---

## 3. 支柱二：知识库增强的 agent runtime

流程引擎保证"步骤对"，但组织里的开发还要"规矩对"：这个系统的架构约束是什么、这个服务的错误码规范长什么样、哪些操作必须先审批。框架把这些领域和组织约束建成**两级知识库**，由 runtime 在会话创建时统一注入。

### 3.1 两级知识库

约束按归属层次存放，与发布单元对齐：

| 层级 | 内容 | 存放 | 加载策略 |
| --- | --- | --- | --- |
| 系统级 | 一个系统（如 LF39 外联服务系统）的架构约束、公共规范 | 集中式 agents 知识库仓库中的 `<systemId>/AGENTS.md` | 只认 remote，不走本地兜底 |
| 服务级（部署单元级） | 单个部署单元的说明与约束 | 知识库仓库中该单元的 description.md；本地兜底为 `<localRepoPath>/AGENTS.md` | remote 优先，local 兜底 |
| 会话工作区 | 本次会话工作区的临时指令 | `<sessionWorkspacePath>/AGENTS.md` | 独立于单元选择，存在即注入 |

集中式知识库是一个独立 git 仓库（`board_config.json` 的 `agentsRepo` 指定 url / ref），由 `hooks/sync_agents.py` 克隆缓存到 `<pluginPath>/sys/`。仓库根部的 `agents.manifest.json` 是唯一的映射事实来源：

```json
{
  "schemaVersion": "autobizdevops.agents.manifest.v1",
  "systems": [
    { "systemId": "LF39",
      "description": "外联服务系统",
      "agentsPath": "LF39/AGENTS.md",
      "deployUnits": [
        { "deployUnitId": "LF39.18_Outservice", "description": "外联出站服务" }
      ] }
  ]
}
```

系统级加载只认 remote 是有意为之：本机不知道用户把系统级文件放在哪，若走本地兜底，会拿单元级的 `AGENTS.md` 冒名顶替系统级约束。

### 3.2 统一上下文注入

注入由 `hooks/render_session_context.py` 在创建 Feature（用户选定部署单元）时执行，产出的 `sessionContext` 进入项目模式的系统提示词。输出是固定的三段结构，各用一对 XML 风格标签外包：

```
<SCOPE>    适用范围：本次选中的 deployUnitId 清单 + 各自代码地址，
           每行 id 带锚点链接跳到下方对应单元段
<SYSTEM>   系统级约束：选中单元所属系统的 AGENTS.md 全文，按 systemId 去重
<UNIT>     单元级约束：先会话工作区指令，再各选中单元的说明全文，
           每段前置 "## deployUnitId" 标题作锚点
</UNIT>
```

这套注入机制有几条硬性设计原则，实例化时应当保留：

- **按选择注入，不全量灌**：只注入选中单元及其所属系统的约束。选两个同系统单元，系统级只注入一份（按 systemId 去重）；会话工作区指令与某单元实际加载的是同一文件时也去重。
- **绝不中断会话**：除入参 JSON 非法外任何情况都返回 `ok:true`；缺清单、未匹配单元、缺 AGENTS.md 一律降级为"少注入一点"并在 message 说明。知识库故障不能挡住开发流程。
- **加载结果可观测**：每个选中单元产出一条 `agentmdLoadStatus`（loaded / source: remote 或 local / message），UI 和用户能看到哪些约束真正生效了。
- **占位符统一解析**：正文中的 `{plugin_root}` 在拼接前替换为知识库根目录绝对路径，知识库文档内部可以互相引用而不依赖部署位置。

### 3.3 渐进式披露

知识库文档的写法遵循一条原则：**AGENTS.md 是地图，不是百科**。先给工程入口、关键约束、命令和文档索引；agent 需要更细的信息时，顺着索引去读对应专项文档（架构、接口、数据库、代码规范），而不是一开始把所有细节塞进上下文。这与 2.5 的 bundle 边界是同一个思想在两个层面的应用：流程产物按契约取用，组织知识按索引取用。

---

## 4. 模版化：实例化一个新流程要动哪些地方

把这套框架套到新组织或新流程时，五个定制点按序处理：

**① 定义阶段与节点**（`board_core/board_config.json` -> `workflow.nodes` / `transitions`）
列出你的流程有哪些确定性阶段，每个节点定四元组：Skill、输入契约、输出产物、checkpoint 前缀。转移关系显式写进 `transitions`，包括回流路径。

**② 定义工作流变体**（`workflow.templates` / `profiles` / `dynamicStages`）
最少一个完整模板 + 一个精简模板。可选路线做成 profile（入口分流）或 dynamicStage（流程中询问），不要做成"提示词里建议一下"。custom 模板要锁定不可裁剪的节点（本实现中是 code 和 archive）。

**③ 编写 Skill**（`skills/<phase>/<skill-name>/SKILL.md`）
每个节点一个自包含 Skill：执行指令、展示模板、硬禁令全部内联，不引用松散参考文档。关键确认点按四要素建门（展示模板 + 工具协议 + 硬禁令 + 自由表达规则）；需要逐条裁定的子门独立建四要素，且裁定选项必须是消解型的（选项闭集、信息实体落地、可机械自查），反复被绕过的选项应移除而不是叠判据。

**④ 配置 Hook 门禁**（`hooks/hooks.json`）
至少两类 PreToolUse 拦截：状态转移合法性、上游产物齐备性。Hook 的判定依据只来自磁盘上的 state 与产物，不信任模型的自述。

**⑤ 建设知识库**（agents 仓库 + `agents.manifest.json`）
按"系统 -> 部署单元"两级组织约束文档，manifest 登记映射。系统级写架构与公共规范，单元级写该服务的具体约束。文档一律索引式，遵循渐进式披露。

三条通用设计守则，适用于以上所有定制点：

1. **一个语义只说一处**。同一约束在契约、Skill、Hook 里重复出现时，明确哪个是事实来源，其余引用它。唯一例外：门的前后夹击（进入前提示 + 退出前校验）是有意冗余，不得合并。
2. **脚本优先于文档**。文档静态说明与脚本输出冲突时，以脚本和 `board_config.json` 为准；文档描述机制，脚本承载事实。
3. **降级不伪造**。任何环节缺输入，都是收窄范围 + 告知用户，绝不造空产物、弱化断言或包装通过。

---

## 5. 参考实现目录结构

```
<PLUGIN_ROOT>/
  plugin.json                     插件清单（skills / hooks / mcp 注册）
  board_core/
    board_config.json             流程唯一事实来源：节点、模板、转移、契约、部署单元
    workflow_compiler.py          按 template/profile/dynamicStage 合成实际工作流
    state.py / state_store.py     状态读写
    contracts.py / artifacts.py   产物契约解析
  hooks/
    hooks.json                    PreToolUse 门禁注册
    state_checkpoint.py           状态转移 + 产物生命周期校验
    resolve_next_skill.py         下一步路由
    update_checkpoint.py          checkpoint 推进（唯一合法写入口）
    inspect_skill_contract.py     按当前工作流合成 Skill 契约
    sync_agents.py                知识库仓库克隆/更新
    agents_repo.py                知识库磁盘布局与 manifest 解析（唯一事实来源）
    render_session_context.py     两级知识库 -> sessionContext 注入
  skills/
    autobiz/  autodev/  autoops/  按阶段组织的自包含 Skill
  sys/                            知识库克隆缓存（gitignore，非源码）

<PROJECT_PLUGIN_DIR>/             项目产物目录（与代码仓库分离）
  .autobizdevops/
    state.json                    外置状态机
    features/<FEATURE_ID>/        单 Feature 全部过程产物
    archive/                      完成后的归档

<CODE_WORKSPACE>/                 代码工作区（真实仓库或协调目录）
  AGENTS.md                       多仓库索引 + 关键约束
```
