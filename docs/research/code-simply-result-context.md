# code-simply 审查结果读取实验

> 历史实验，记录已移除的多代理流程。当前用法见 [Java 技能与离线验证](code-simply-java-offline.md)。

子代理将完整记录写到 `ROLE.result.json`，正常情况下只在会话中返回文件路径、计数和缺口。`review submit` 由脚本读取并校验，保存为 `ROLE.accepted.json`。主代理现在先用 `review status --brief` 读取全部发现，需要逐项核对时用 `--evidence`。完整报告仍由 `review finish` 生成。

## 两组真实结果回放

使用[上次派发实验](code-simply-dispatch-comparison.md)中两组各四位审查者已经完成的结果。每组使用相同的一份结果比较不同读取方式，本次未重跑子代理。所有数字按 `js-tiktoken` 1.0.21 的 `o200k_base` 编码计算。

| 读取方式 | 路径派发组 | 全文派发组 |
| --- | ---: | ---: |
| 四份原始结果文件合计 | 6,250 | 5,968 |
| 只读一次 `--brief` | 2,613 | 2,438 |
| 精简视图加两条边界证据 C3、C7 | 2,793 | 2,614 |
| 精简视图加八条变异证据 C1 至 C8 | 3,185 | 2,967 |

相对读取四份原始文件，只看精简视图节省 58.2% 和 59.2%。取回全部八条变异证据后仍节省 49.0% 和 50.3%。基准是直接读取四份文件的文本量，旧流程允许自行筛选字段。这里未计入工具协议、源码、派发、子代理回复和主代理裁决。结果不能直接推算整个会话的成本或审查质量。

## 完整性核对

- 两组分别保留 10 项发现与 19 个位置、9 项发现与 22 个位置。发现 ID 与裁决清单一一对应。示例、影响、建议、取舍、验证方法、关联位置和候选 ID 均逐项比对。
- 每组 33 条单元和候选记录均能从已验收快照中按角色取回。原有 `review status` 输出逐字节一致。失效快照、篡改内容和无效条目仍会报错。
- 精简视图保留缺口、阻塞原因和验证状态。需要逐模块验证详情或缺失条目 ID 时使用原有 `review status`。主代理仍需逐条确认或驳回，脚本不会自动合并或忽略发现。

## 复核命令

在对应项目根目录中，将 `run` 和 `work` 分别指向技能启动脚本和该轮审查目录。示例中的 C3 与 C7 是本次样例的两个边界变异点，其他项目请使用实际条目 ID。

```sh
python3 "$run" review status --work "$work" --brief
python3 "$run" review status --work "$work" --evidence test_effectiveness C3 C7
python3 "$run" review status --work "$work" --evidence test_effectiveness C1 C2 C3 C4 C5 C6 C7 C8
```
