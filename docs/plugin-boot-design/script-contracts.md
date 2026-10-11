# 基础脚本接口草案

关联：[总体设计](./README.md)。本文件描述拟实现的接口，不代表脚本已存在。目标解释器为 Python 3.7.3，首版仅使用标准库。

## 1. plugin.py：作者工具

| 命令 | 输入 | 输出与副作用 |
|---|---|---|
| `init` | `--name --output` | 创建配置和源码目录；目录冲突不覆盖；不自动安装插件 |
| `check` | `--plugin` | 解析 JSON、检查技能资源与引用、输出编译诊断；不写文件 |
| `build` | `--plugin [--output]` | 默认写 dist、锁文件和 ZIP；临时生成成功后提交 |
| `doctor` | `--plugin` | 检查解释器、包完整性、导出一致性、技能清单、源码与锁文件是否一致、命令参数和旧生命周期残留；默认只读，不连接知识仓库 |
| `selftest` | `--plugin [--keep-temp]` | 在临时项目中按节点顺序走通流程并输出自测报告；不调用智能体，不读写用户现有项目 |
| `migrate-state` | `--plugin --workspace [--project] --dry-run/--apply` | 迁移阶段增加的工具；先生成变更摘要，apply 备份并原子替换状态 |

check 至少覆盖：

1. schemaVersion、字段类型、未知字段、重复 JSON key、节点/技能/产物 ID 唯一性。
2. 技能路径、frontmatter name、references、agents 和自定义 validator 是否存在。
3. 输入生产节点必须位于前面；external 输入例外；输出 ID 不重复归属。
4. 所有配置路径位于允许的资源根目录；Feature slug 与 project 为单个合法目录名。
5. host.nodeIds 映射必须唯一且不能引用未知节点。
6. runtimePolicy 所需宿主能力是否在适配器支持集合内；未知模式不能静默降级为 solo。
7. 源技能中的旧生命周期命令是否与框架接入重复；发现时给出文件与段落位置。
8. 带可选字段的源码配置只能编译成一种确定结果，不保留第二套手写 transitions。
9. 技能目录与节点按名称双向一致：节点引用的技能必须存在（同第 2 项）；`skills/` 下的每个技能必须被某个节点引用，或列入 `standaloneSkills`；列入 standaloneSkills 的技能不能再绑定节点。只比较数量发现不了改名造成的错配，因此逐个比对名称。

doctor 的命令检查使用临时项目，不操作用户现有 Feature；真实宿主行为需要另外联调。

doctor 另做两项一致性检查：

- dist 中的最终技能与编译契约按名称一一对应（节点技能加 standaloneSkills，不多不少），用于发现手工改动 dist 的情况。
- 能定位到插件源码和锁文件时（dist 位于源码目录下的默认布局），比对当前作者配置、技能与资源的摘要和锁文件记录；不一致返回 E_BUILD_STALE，提示重新 build。只有 dist 时跳过此项，并在结果中注明。

check 和 doctor 都不修改插件源码、dist 和用户项目，可以随时运行；build 开始前自动执行 check。插件仓库建议在 pre-commit 或 CI 中运行 `plugin.py check`，改配置或增删技能时即可发现不一致。

selftest 是接入者的自测入口：doctor 检查包和命令是否可用，selftest 在此基础上按配置把流程完整走一遍。它复用 Runtime 和 kanban adapter，不另写一套推进逻辑；不调用智能体，不读写用户现有项目。步骤如下：

1. 先执行 doctor 的只读检查，失败即停止。
2. 在系统临时目录复制插件包，创建示例项目和 Feature。副本 `runtime/workflow.json` 中各节点的 validators 引用被移除，validator 改由第 5 步单独检查；正式包和 flow.py 不提供跳过 validator 的参数。
3. 正向流程：按节点顺序执行 begin，向返回的输出路径写入占位内容，再执行 complete。占位内容按产物类型生成：text 为非空文本，json 为 `{}`，file 为非空字节；glob 产物生成一个匹配文件；external 输入在首次被消费前写入；`required: false` 的产物不写。
4. 每步检查：begin 返回的路径都在 Feature 目录内；经宿主实际调用的入口执行项目查询、Feature 查询、模板查询和 context，输出符合 kanban-v1 协议，context 保持五字段；节点状态逐个推进，next 指向后继节点，终点完成后 nextAction 的 slashSkill 为空。
5. validator：用占位产物按第 4 节协议调用每个已注册的 validator。返回 ok:true 或业务拒绝（退出 1 且 ok:false）均记为通过，因为占位内容本就可能不满足业务规则；超时、其他退出码或无法解析的输出记为失败。
6. 反向用例，各用一个新 Feature：推进到第一个有必需输出的节点，不写输出直接 complete，应返回 E_ARTIFACT_MISSING，且 cursor 与 revision 不变；首节点未完成时 begin 第二个节点，应返回 E_TRANSITION_INVALID。插件没有必需输出或只有一个节点时跳过对应用例，并在报告中注明。

stdout 输出一个 JSON 对象：ok 表示全部检查通过，data.checks 逐项列出结果，失败项沿用第 3 节的 code、message 和 repair。退出码：0 全部通过；3 有检查失败；2、4 与第 3 节相同。临时目录默认在结束后删除，`--keep-temp` 保留现场并在报告中给出路径。

```json
{
  "ok": false,
  "schemaVersion": 1,
  "data": {
    "summary": {"passed": 15, "failed": 1, "skipped": 0},
    "checks": [
      {"check": "forward.complete", "nodeId": "specs", "ok": true},
      {
        "check": "validator",
        "nodeId": "plan",
        "validatorId": "plan-structure",
        "ok": false,
        "code": "E_VALIDATOR_PROTOCOL",
        "message": "校验器 stdout 不是单个 JSON 对象",
        "repair": "按 validator 协议只在 stdout 输出一个 JSON 对象，诊断信息写到 stderr。"
      }
    ]
  }
}
```

selftest 通过只说明插件包和流程配置可以运行。技能正文能否被智能体正确执行、validator 的业务判断是否正确、真实看板如何渲染，仍需 validator 作者自测、代表任务验证和宿主联调，见[总体设计](./README.md)第 10 节。

## 2. flow.py：流程入口

公共定位参数：`--workspace` 为项目目录；同时传 `--project` 时，workspace 表示项目父目录。命令行参数优先于兼容环境变量，feature 冲突直接报错。新增生成入口始终显式传参。

| 命令 | 特有参数 | 行为 |
|---|---|---|
| `init-project` | 无 | 创建项目状态容器，已有内容保留 |
| `init-feature` | `--feature` | 创建 Feature，初始 cursor 为首节点 in_progress；此时尚无 attempt |
| `inspect` | `--mode project/run`、可选 `--projects` | 返回现有宿主看板协议；不创建目录 |
| `templates` | 无 | 返回 standard 模板与节点信息 |
| `next` | `--feature` | 返回下一可执行节点、技能、输入、阻断原因；不改 checkpoint |
| `begin` | `--feature --node [--resume]` | 校验顺序/输入，生成或复用 attempt；返回绝对路径和完成所需参数 |
| `complete` | `--feature --node --attempt --expected-revision --result` | result 仅接受 success；重验输入/输出和 validators 后提交完成 |
| `reopen` | `--feature --node --reason --expected-revision` | 当前或前序节点重开，失效目标及下游回执，保留文件 |
| `context` | `--feature` 及既有知识选择参数 | 按 next 解析当前执行目标，装配宿主五字段上下文 |
| `sync-knowledge` | knowledge starter 的仓库参数 | 仅安装 knowledge starter 时可用；更新缓存与派生宿主视图 |

`--dry-run` 可用于 complete/reopen；整个检查过程不得创建文件、锁文件或写状态。dry-run 结果不构成随后提交成功的保证，提交时重新检查。

complete 校验失败时保留当前状态和 attempt，输出补齐产物或恢复节点的操作；修复产物后可以重试。没有业务成功声明、未完成或仍需用户澄清时，技能不调用 complete。

begin 示例：

```sh
python3 "${pluginPath}/scripts/flow.py" begin \
  --workspace "${pluginWorkspace}" --project "${projectDir}" \
  --feature "${feature}" --node plan
```

以下是内部 CLI 成功结果样例；路径以示例项目为准：

```json
{
  "ok": true,
  "schemaVersion": 1,
  "data": {
    "nodeId": "plan",
    "skill": "autodev-plan",
    "attemptId": "attempt-opaque-id",
    "revision": 6,
    "featureDir": "/work/demo/.autobizdevops/features/add-auth",
    "requiredReads": [
      "/plugins/lite/skills/autodev-plan/SKILL.md",
      "/work/demo/.autobizdevops/features/add-auth/PRD.md",
      "/work/demo/.autobizdevops/features/add-auth/proposal.md",
      "/work/demo/.autobizdevops/features/add-auth/design.md",
      "/work/demo/.autobizdevops/features/add-auth/specs/auth/spec.md"
    ],
    "outputs": [
      {"id": "plan", "path": "/work/demo/.autobizdevops/features/add-auth/plan.md"}
    ],
    "completeArgs": [
      "complete", "--workspace", "/work/demo", "--feature", "add-auth",
      "--node", "plan", "--attempt", "attempt-opaque-id",
      "--expected-revision", "6", "--result", "success"
    ]
  },
  "warnings": []
}
```

completeArgs 是参数数组，调用方用已解析的绝对 flow.py 路径和当前 Python 解释器执行；无需引入新的技能路径占位符。

## 3. 共用错误协议

内部 CLI：stdout 仅输出一个 JSON 对象，stderr 输出诊断日志。argparse 参数错误也转换为统一错误，而不是只抛 traceback。

```json
{
  "ok": false,
  "schemaVersion": 1,
  "error": {
    "code": "E_ARTIFACT_MISSING",
    "message": "任务计划缺少必需输入 design.md",
    "location": "workflow.nodes[2].inputs[3]",
    "nodeId": "plan",
    "artifactId": "design",
    "path": "/work/demo/.autobizdevops/features/add-auth/design.md",
    "repair": {
      "message": "在规格阶段补齐 design.md，再重新开始任务计划。若需修改已完成阶段，先重开 specs。",
      "action": "reopen",
      "nodeId": "specs"
    }
  }
}
```

| 错误码 | 修复指引 |
|---|---|
| E_CONFIG_INVALID | 指明 JSON 路径、期望值和合法值 |
| E_SKILL_MISSING | 指明缺失技能绝对路径，提示补文件或改 skill |
| E_SKILL_UNBOUND | 列出未被节点引用的技能，提示绑定到节点或列入 standaloneSkills |
| E_EMBEDDED_LIFECYCLE | 列出旧状态脚本引用位置，提示清理重复入口 |
| E_DEPENDENCY_ORDER | 指明消费者与生产者，提示调整顺序或声明 external |
| E_TRANSITION_INVALID | 返回当前节点和合法后继 |
| E_ARTIFACT_MISSING / EMPTY / INVALID | 指明产物路径、生产节点和修复动作 |
| E_VALIDATOR_FAILED / TIMEOUT / PROTOCOL | 返回校验器名和其修复内容；格式错误指明输出契约 |
| E_STALE_ATTEMPT / REVISION_CONFLICT | 提示重读 next/state；不得盲目重试旧完成请求 |
| E_WORKFLOW_CHANGED | 指明已有/当前摘要，提示恢复旧包或执行迁移预检 |
| E_BUILD_STALE | 列出与锁文件摘要不一致的源文件，提示重新 build |
| E_PATH_OUTSIDE_ROOT | 返回允许的基目录与待修正路径 |
| E_RUNTIME_VERSION | 返回当前解释器版本与需要的 3.7.3 |

内部退出码：0 成功；2 配置或参数错误；3 状态、产物或校验器拒绝；4 I/O、锁或内部故障。宿主 wrapper 保持各既有入口的退出码兼容：例如 context 的失败通过 ok:false 表达，同时始终保持五字段形状。内部错误定位可折叠进宿主 message，不为所有宿主返回强行添加 data 包装。

## 4. Validator 扩展协议

作者按需在根配置注册，节点只引用 ID：

```json
{
  "validators": {
    "plan-structure": {
      "script": "validators/check_plan.py",
      "timeoutSeconds": 30
    }
  }
}
```

script 相对插件资源根解析为绝对路径；stdin 传入 `schemaVersion/pluginId/feature/nodeId/attemptId/workspace/featureDir/inputs/outputs`，inputs/outputs 包含展开后的实际文件路径。业务校验器只读当前产物，不修改 runtime 状态。

结果：

```json
{
  "ok": false,
  "code": "PLAN_TASKS_EMPTY",
  "message": "计划没有可执行任务",
  "repair": "在 plan.md 中补充任务、依赖与验证方法。",
  "evidence": [{"path": "/work/demo/.autobizdevops/features/add-auth/plan.md"}]
}
```

成功：退出 0 且 ok:true；业务拒绝：退出 1 且 ok:false；其他退出码、超时或无法解析的 JSON 均为工具故障。禁止把“进程退出 0”单独当成通过。Runtime 汇总结构化结果，提交前再次确认 attempt/revision 和输入输出摘要未改变。

对于耗时校验，不持有项目锁等待外部脚本：先读取一致快照，运行校验，再加锁核对 revision 与文件摘要并提交。快照变化返回冲突；不会自动覆盖其他 Feature 更新。revision 按 Feature 计数，项目锁只串行化实际状态读改写。

## 5. 关键函数轮廓

以下仅为职责草图，不是已交付代码：

```python
def compile_plugin(source, plugin_root, adapter):
    normalized = normalize_and_validate(source, plugin_root)
    contract = compile_linear_workflow(normalized)
    return adapter.build_bundle(contract, plugin_root)


def begin_stage(context, node_id, resume=False):
    # 校验契约与输入；在锁内复用/创建 attempt 并提交 cursor。
    pass


def complete_stage(context, node_id, attempt_id, expected_revision):
    # 快照 -> 产物与 validator 检查 -> 锁内核对 -> 原子提交。
    pass


def resolve_next(contract, feature_record):
    # next、context、看板 nextAction 共用；不执行技能或修改状态。
    pass
```

明确区分：`resolve_next` 选谁执行，宿主智能体执行业务，`complete_stage` 判断是否允许推进。三者共用一份编译契约。
