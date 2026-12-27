# code-simply 约束复查试用

本版让脚本选择原文和代码范围，审查者判断代码是否违反原文，主审逐项裁决。无需提前让模型提炼规则。默认保留原四个角色。额外检查需要本次会话的知识快照。

## 最快验证

在 `autoDevDoc` 的 `codex/code-simply-compliance-v1` 分支根目录使用 Python 3.10 或更高版本。标准版首次运行按 [工具说明](../../references/tools.md) 准备解析器。直接执行以下命令即可用内置测试数据验证真实的代码扫描和派发，无需看板仓库。输出中 `knowledge_source` 为 `fixture`。

```bash
python3 -B scripts/demo_knowledge.py
```

要验证从会话收集、渲染到派发的完整流程，将配套的 `autobiz_kanban` 源码放在同级目录。使用下列命令时只替代内部应用类型查询，输出中 `knowledge_source` 为 `kanban`。

```bash
python3 -B scripts/demo_knowledge.py --kanban ../autobiz_kanban
```

在 Windows 上验证仓库内的 Java 离线版可运行下列命令。`--skill` 也可以指向解压后的 `code-simply` 目录。如需联调，追加 `--kanban ..\autobiz_kanban`。

```powershell
python -B .\scripts\demo_knowledge.py --skill .\code-simply
```

脚本创建一个独立的临时目录，输出项目路径、审查目录和 `dispatch.json`。保留目录供检查。默认每份合规输入最多 4096 个 UTF-8 字节，便于观察拆分。路径长度会影响分组。

- 只审查 A 单元的 `Payment.java`。应包含公共文档和 A 的长篇规范，`documents=2`、`excluded=1`、`gaps=[]`。四个原角色之外通常还有两个合规任务。
- 在 `<work>/batches/constraint_compliance*/1.json` 中，A 文末的“禁止在日志中写入完整账号。”应出现一次，B 的专属文本应为零次。若以 `--budget 24576` 重跑，示例应只需要一个合规任务。
- `plan_only=true` 表明未调用模型。此时 `INCOMPLETE` 和零份回执是预期结果。脚本退出成功仅证明输入与派发检查通过。

## 用真实宿主审查

1. 按[快照导出说明](https://github.com/seikou00/autobiz_kanban/blob/codex/code-simply-compliance-v1/docs/code-simply-knowledge.md)让会话渲染和审查共享一个新的私有 JSON 路径。对现有 `review start` 追加 `--knowledge-index <绝对路径>`，或给两个进程传递 `CODE_SIMPLY_KNOWLEDGE_INDEX`。不要把知识正文加到 `--context`。
2. 检查 `compliance` 的任务数、输入字节、排除数和缺口。对示例可直接使用输出的 `dispatch.json`。对真实项目执行 [review dispatch --all](../../references/tools.md#send-the-assignments)。按角色逐个转发，槽位不足时分轮执行。每份合规任务使用不同的独立审查者。只有主审能修改项目。
3. 对支持 `fork_turns` 的宿主使用 `--field message`，合规任务会请求 `none`。在测试会话给父上下文加一个唯一标记，对照宿主实际首请求或注入日志，检查是否仍继承完整历史或知识。若仍重复注入，先限制并发并修复宿主传参。单凭派发文件无法证实隔离。
4. 让审查者执行各自的 `receive` 和 `checkpoint`，主审依次 `submit`，用 `review status --brief` 复核。示例中的违规应能定位到 `Payment.java:3` 和 A 文档末尾原句。将完整账号改为固定的非敏感文本后，使用 `review start --after` 复审，原问题应消失。复审使用基线快照，重新计算代码范围。
5. 在实际部署的模型上，把同一条款轮换到文档开头、中间和结尾，比较全文、只按作用域、按作用域并分组的结果。加入统一拦截器已满足约束的反例。分别记录原始发现、最终裁决、漏报、误报、实际 token 和耗时。

## 结果判断与边界

| 字段 | 含义 |
| --- | --- |
| `NOT_REQUESTED` | 本轮没有启用知识复查 |
| `INCOMPLETE` | 仍有任务或主审裁决未完成 |
| `PARTIAL` | 缺正文、路径不明、证据不足、超预算或任务数超限等。查看 `gaps` 和 `blocked` |
| `COMPLETE` | 指定范围已完成回执和裁决。查看 `confirmed` 判断仍有多少已确认问题 |

预算默认 24576 字节，仅计算每份合规输入 JSON。用 `--knowledge-inherited` 扣除已知的额外继承字节。固定提示、工具扩读和输出需另留空间。按单元作用域先试整组，超限时再按文档、Markdown 章节、段落或行拆分。代码较长时退回当前源码行范围。独立任务上限 64。不可拆的超长内容及没有当前行号的删除均留下缺口，主审需结合 `changes.diff` 核对。

回执能验证原文引句、来源行、代码位置和关联关系。语义正确性及跨章节例外仍需人工或模型复核。试用前请确认宿主对内部原文的访问权限。勿将快照、审查目录或含真实内容的请求日志提交到仓库。
