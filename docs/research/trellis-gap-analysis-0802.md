# Trellis 六项领先能力 —— 分类、问题、收益

> 日期：2026-08-02
> 对照对象：[Trellis](https://docs.trytrellis.app/zh/start/how-it-works) v0.7-beta 文档
> 对照基线：本仓库 `board_core/board_config.json`、`hooks/hooks.json`、`hooks/render_session_context.py`、`skills/`、`agents/`

## 定位差异（一句话）

**我们做的是「不许走」，Trellis 做的是「记得住」。**

我们把力气押在硬门上——checkpoint 白名单转移、PreToolUse `onBlock` 拦截、validators 注册制；Trellis 的 workflow-state 只是 prose 面包屑，模型可以不听。但它把「每一轮、每一次碰文件都重新喂一遍该看的东西」做成了架构级机制，而这正是我们反复失败的那条线（技能框架吞掉注入、改措辞无用）。两件事正交，我们缺的是后者。

---

## 一、分类总览

六项不是并列的功能点，落在三条不同的轴上：

| 类别 | 条目 | 解决的核心问题 |
|---|---|---|
| **A 上下文投递**<br>喂什么、什么时候喂 | ① 每轮 workflow-state 注入<br>② 触点式 spec 注入<br>⑤ 上下文清单 JSONL | 模型手里的信息，在**需要用的那一刻**是不是还在 |
| **B 知识资产**<br>用完留下什么 | ③ update-spec / break-loop | 一次任务的产出是**一次性**的还是**复利**的 |
| **C 流程编排**<br>谁来跑、走哪条路 | ⑥ workflow 变体库<br>④ Channel 多代理 | 一条固定流水线是否能覆盖所有任务体量与协作形态 |

A 类是我们最短的板（三项全缺），B 类只有半条，C 类有形无实。

---

## 二、A 类：上下文投递

### ① 每轮 workflow-state 注入

**处理的问题**——注入被技能框架吞掉。模型读完 SKILL.md 后，手里的依据是**它自己当场写下的步骤清单**；没进清单的内容等于不存在。我们已经三次尝试用措辞把模型拉回原文，全部失效。Trellis 不指望模型回头看，而是每一轮按当前 status 重新把该状态的指令推到面前。

其机制为：hook 每轮执行 `resolve session key → 读 task.json.status → 从 workflow.md 抓 [workflow-state:STATUS]...[/workflow-state:STATUS] 块 → 注入`。找不到块退化成一句「参考 workflow.md」，无活跃任务用伪状态 `no_task`。状态块内还可带平台路由标记（`[Claude Code, Cursor, ...]...[/...]`），同一份 workflow.md 对不同宿主注入不同分支。

**流程收益**

- 长会话后期的行为漂移被压住——第 40 轮和第 3 轮拿到的当前步骤指令是同一份
- 走错分支能在下一轮被纠回，而不是错到阶段末尾才暴露
- 允许**把 SKILL.md 瘦身**：不再需要模型在入口一次性记住全流程，各状态的细则可以后置到各自的状态块

**token 影响：单轮小幅增加，全程大概率净减。** 每轮多几百 token 是确定成本；但换来两笔省：走错分支后整段重做的开销消失，以及入口 SKILL.md 可以从「全流程大块」拆成「按状态分摊的小块」。后者是结构性的——我们现在是每进一个节点灌一次大文档，改造后是每轮灌一小片。

### ② 触点式 spec 注入（glob + 预算 + 刷新窗口）

**处理的问题**——全量前置注入的两个病：与本轮无关的规范照样占满上下文；而真正相关的那条，因为在会话最开头，离使用点太远。我们的 `<SYSTEM>` / `<UNIT>` / `<DOMAIN_CONTEXT>` 三层是会话开头一次性灌完，不管这轮碰不碰得着。

其机制为：每份 spec 的 frontmatter 声明 `paths:` glob（`*` 单段、`**` 跨段、`?` 单字符、末尾 `/` 整目录），模型碰 Read/Edit/Write/MultiEdit 时按被碰文件匹配并注入。

| 条件 | 动作 |
|---|---|
| 会话内首次命中 | 注入全文（受 token 预算） |
| 刷新窗口内未变 | 静默 |
| 刷新窗口外未变 | 只给一行路径提醒 |
| spec 被改过 | 重新注入全文 |

```yaml
spec_injection:
  enabled: true
  max_spec_chars: 9400
  max_total_chars: 9500
  refresh_window_seconds: 2700
  tools: [Read, Edit, Write, MultiEdit]
```

多 spec 命中同一文件时**窄 pattern 优先**；预算不够就把剩余命中降级成索引而非截断。投递历史存在 `~/.trellis/spec-inject/`，按 agent session 分别记刷新窗口，clear/compact 后自动重置。

**流程收益**

- 规范在模型**即将动那个文件的瞬间**送达，遵守率与距离强相关
- 窄 pattern 优先，多份规范命中同一文件时不会互相打架
- spec 被改过会重新投递，规范更新能立刻生效，不用等下一个会话

**token 影响：明确的净减，且是六项里唯一的大头。** 三重节流——按 glob 只投相关的；刷新窗口内（默认 45 分钟）不重复投，超窗只给一行路径提醒；超预算时整份降级成索引而不是硬截断。规范库越大，相对节省越大。

### ⑤ 上下文清单 JSONL（implement / check 分离）

**处理的问题**——两件事：子代理的上下文靠 prompt 现拼、不可复查；以及评审方继承了实现方的上下文，看到的是同一套先入之见。

```jsonl
{"file": ".trellis/spec/docs-site/docs/style-guide.md", "reason": "Docs writing style"}
{"file": ".trellis/tasks/04-30-example/research/platforms.md", "reason": "Platform behavior research"}
```

**流程收益**

- 上下文本身成为**可评审的产物**，带 `reason` 字段说明为什么要读这份
- `check.jsonl` ≠ `implement.jsonl`，评审独立性从机制上保证，不靠 agent 提示词里写一句「请客观」
- 明确规则「只放 spec 和 research，排除即将被改的源文件」——避免把待改代码当成规范来读

**token 影响：净减。** worker 只拿显式列出的文件，不自动继承整个项目或主会话历史；评审方不背实现方那份上下文，相当于少了一整套重复投递。

---

## 三、B 类：知识资产

### ③ 规范自演进闭环（update-spec / break-loop）

**处理的问题**——本次踩的坑、定的约定、发现的禁用模式，做完就散了。我们的 `ops.archive` 只是把 feature 目录移到 `archive/{slug}-iter{N}`，是归档不是沉淀；`CONTEXT.md` 词汇表刻意划死了边界（只收术语的定义/Avoid/规范名/锚点，行为和决策明确排除在外）。也就是说我们**没有任何一条把教训固化成团队规范的路径**。

**流程收益**

- check 通过后强制判定「本次是否产生可复用规则」，是则写进规范库，否则留任务目录——有明确的去留判据
- 规范有分类学：code-specs（可执行契约：signatures / contracts / validation matrix / good-base-bad cases / required tests / wrong-vs-correct）与 guides（思维框架与检查清单）分开，不混成一锅；每层带 `index.md`
- 六种固定模板（Design Decision / Convention / Pattern / Forbidden Pattern / Common Mistake / Gotcha），每条必须带具体例子和理由——文档里那句判据值得直接抄：**没有理由的机械规则本身就是反模式**
- `break-loop` 单独处理调试绕圈：不只修 bug，还要产出防复发机制

**token 影响：单看是增加，配上 ② 之后转为净减。** 规范库变大意味着可注入的内容变多；但因为是 glob 触点式投递，只有相关的那几条会进上下文。真正的省来自下一次同类任务——不用重新探索，直接命中已固化的契约。

> ⚠️ **③ 单独上马是负收益。** 没有 ② 的按需匹配，规范越沉淀注入越贵，最后要么撑爆预算要么被迫停止沉淀。这两项必须成对。

---

## 四、C 类：流程编排

### ⑥ workflow 变体库 + 四级优先级

**处理的问题**——一条固定流水线强行覆盖所有任务体量。我们的 `profiles` / `dynamicStages`（`frontend_before_specs`、`detail_design_before_code`）是同一条管线内的参数化插拔，换不了管线本身；改个文案也得走完 11 个节点。

运行时四级优先级解析：

| 优先级 | 来源 | 作用域 | 提交 |
|---:|---|---|:---:|
| 1 | `task.json` 的 `workflow` | 当前任务 | 是 |
| 2 | `.trellis/.developer` | 开发者个人 | 否 |
| 3 | `.trellis/config.yaml` | 团队默认 | 是 |
| 4 | `.trellis/workflow.md` | 项目兜底 | 是 |

**流程收益**

- 任务级钉流程：某个任务走 TDD-first，另一个走 review-first，互不干扰
- 个人习惯（`.developer`，不提交）不污染团队配置（`config.yaml`，提交），分层干净
- 流程本身可分发：`trellis workflow --save tdd` 从市场取现成变体；`.trellis/workflows/` 下的文件受用户管理，`trellis update` 不覆盖

**token 影响：净减，且幅度可观。** 小任务走轻流程 = 少走节点、少产文档、少读产物。目前我们在小改上的流程开销是全额的。

### ④ Channel 多代理（事件溯源 / wait / interrupt）

**处理的问题**——子代理是一次性的：无地址、无多轮、无中断，结果回来就结束。多轮评审、并行独立验证、中途改道这些形态一个都做不了。这正对应「自动续跑驱动器」的缺口——`wait` / `interrupt` 就是 loop 控制原语。

```bash
trellis channel spawn design-review --provider claude --as reviewer-claude
trellis channel spawn design-review --provider codex  --as reviewer-codex
trellis channel wait  design-review --from reviewer-claude,reviewer-codex --all
```

**流程收益**

- `spawn --as <name>` 给 worker 稳定地址，可以在同一 channel 里同时开 claude 和 codex 做**跨供应商交叉评审**
- `wait --from a,b --all` 并行收敛；`interrupt` 软改道**保留 session**（不是重开），`kill` 硬杀
- `~/.trellis/channels/` 事件日志可审计——哪个 worker 说了什么、什么时候被打断，全可回溯；`--raw` 看未截断原文
- 内置资源约束：live worker 预算 6、空闲 TTL 5 分钟
- worker 只拿显式传的 `--file` / `--jsonl`，不自动继承项目文件（与 ⑤ 同源）
- forum 型 channel 做长期议题跟踪（区别于 chat 时间线）

**token 影响：主会话大幅减少，总消耗增加。** 这是六项里唯一的 token 净增项——并行 worker 各自有独立上下文。但它换的是**主会话上下文压力**这个真正的瓶颈：重活分流出去，主会话只收结论。

---

## 五、收益汇总

| 条目 | 类别 | 流程收益 | token 方向 |
|---|---|---|---|
| ① 每轮状态注入 | A | 行为不漂移、错误当轮纠正 | 单轮↑ / 全程↓ |
| ② 触点式 spec | A | 规范贴到使用点 | **↓↓ 最大头** |
| ⑤ JSONL 清单 | A | 评审独立性机制化 | ↓ |
| ③ 规范自演进 | B | 教训复利而非一次性 | 单独↑ / 配②后↓ |
| ⑥ workflow 变体 | C | 流程匹配任务体量 | ↓ |
| ④ Channel | C | 多轮 / 并行 / 可中断协作 | 主会话↓ / 总量↑ |

---

## 六、依赖关系与落地顺序

**两条硬依赖：**

- ③ 必须在 ② 之后 —— 否则沉淀越多越贵
- ④ 建议在 ⑤ 之后 —— worker 的上下文投递需要 JSONL 这类显式清单，否则并行会把 token 成本放大

**建议顺序：**

1. **② 触点式 spec 注入** —— token 收益最大、改造面最可控（在现有 PreToolUse 链路加匹配层，把 `<DOMAIN_CONTEXT>` 和单元级 AGENTS.md 从「开头全量」改成「按被碰文件 glob + 刷新窗口」）
2. **① 每轮状态注入** —— 命中撞了三次墙的问题，且与 ② 共用同一条 hook 链路，可以合并一次改造
3. **⑤ JSONL 清单** —— 独立性问题现在靠 agent 提示词，是软的；改成产物是硬的
4. **③ 规范自演进** —— 需要先想清楚沉淀物放哪（`sys/` 知识库还是会话工作区），涉及多仓库结构，不是纯 harness 改动
5. **⑥ workflow 变体** —— 需要 board_config 从单 workflow 扩成变体库 + 优先级解析，改造面最大
6. **④ Channel** —— 能力最强但依赖前置最多，且是唯一 token 净增项，放最后

前两项可以合成一个改造包，是投入产出比最高的切入点。

---

## 附：我们已领先的（用于校准，勿照抄）

- **硬门 vs 面包屑**：Trellis 的 status 只是字符串，转移没有白名单，workflow-state 块是散文，模型可以不听；我们有 `checkpoints.transitions` 白名单 + PreToolUse `onBlock` 真拦截 + validators 注册制。按「自证状态词不构成门」的结论，他们那套在关键节点上是会被绕的。
- **分层 AGENTS.md + 多部署单元**：系统级只认 remote 不走 local 兜底、单元级 remote 优先 local 兜底、同文件去重——这套企业多仓库映射 Trellis 没有对应物。
- **词汇表的强约束**：「读源码时以本表为准，冲突须停下确认」比他们的 spec 更硬。
- **看板 UI 作为宿主**：人工审批点可视化，他们全在 CLI。

## 附：资料来源

- [How It Works](https://docs.trytrellis.app/zh/start/how-it-works)
- [Architecture Overview](https://docs.trytrellis.app/beta/advanced/architecture.md)
- [Dynamic Spec Loading](https://docs.trytrellis.app/beta/advanced/dynamic-spec-loading.md)
- [Dynamic Workflow Switching](https://docs.trytrellis.app/beta/advanced/dynamic-workflow-switching.md)
- [Multi-agent Collaboration with Channel](https://docs.trytrellis.app/beta/advanced/channel.md)
- [Custom Workflow Format](https://docs.trytrellis.app/beta/advanced/custom-workflow.md)
- [Commands, Upgrades, Tasks & Specs](https://docs.trytrellis.app/beta/start/everyday-use.md)
