# code-simply 的 Java 单机离线审查

本文复现旧版规则的离线实验。当前默认模式与旧版的覆盖差异见[核心规则评估](./code-simply-rule-review/README.md)。

离线包的 `legacy` 模式启用 [Checkstyle 的 9 条规则](../../tools/java/checkstyle.xml)和 [PMD 的 23 条规则](../../tools/java/pmd.xml)。两套规则随 `review start` 和 `review start --after` 自动运行。离线包只分析 Java，使用本机 JDK 8。

## Windows 10 离线包

在仓库根目录运行 `python scripts/package_skill.py --wheels code-simply/wheels` 生成 `code-simply-offline.zip`。打包脚本会校验并解压仓库内的四个 wheel。将 ZIP 解压到新目录，避免混入旧版文件。启动器按运行中的 Python 选择解析器。

| 本机解释器 | 解析器目录 |
| --- | --- |
| 64 位 CPython 3.10（含 3.10.6） | `vendor/win_amd64` |
| 32 位 CPython 3.12 | `vendor/win32` |

没有兼容解释器时，可在打包命令后加 `--embed-python` 生成 `code-simply-offline-embedded.zip`，该包自带 32 位 CPython 3.12.10。两种离线包均无需运行 pip 或创建虚拟环境。`doctor` 会打印两个解析器的来源，若加载失败则报告原因，不要自动下载依赖。

## 检查结果与修改边界

Checkstyle 和 PMD 只读取临时副本。`review start` 将原始命中写入工作目录的 `metrics.json`，待核实的候选项进入 `inventory.json`。四个角色提交证据后，由主代理判断哪些问题成立。只有 `review finish` 返回 `COMPLETE` 时才会生成 `report.json`。

只要求审查时，技能返回问题清单、证据、影响和修改建议，业务文件保持不变。要求精简时，主代理会在完成基线审查后进行保留行为的改动。会改变行为的缺陷修复需要单独授权。修改后再次审查最终差异。

## 会员折扣示例

约定 VIP 的折扣比例是精确的十进制 0.1。等级来自接口，可能是新建的字符串对象。其他等级和空值的折扣比例为 0。

```java
import java.util.List;
import java.math.BigDecimal;
import org.springframework.stereotype.Service;

@Service
class DiscountService {
    BigDecimal discount(String level) {
        if (level == "VIP") {
            return new BigDecimal(0.1);
        }
        return BigDecimal.ZERO;
    }
}
```

| 工具及规则 | 行 | 实际风险 | 处理 |
| --- | ---: | --- | --- |
| Checkstyle · `UnusedImports` | 1 | 读者容易误以为代码会处理列表 | 删除无用导入。Tree-sitter 同时命中，合并进同一条审查记录 |
| Checkstyle · `StringLiteralEquality` | 8 | `==` 比较对象引用。内容相同的 VIP 可能拿不到折扣 | 使用 `"VIP".equals(level)`，空值仍返回 0 |
| PMD · `AvoidDecimalLiteralsInBigDecimalConstructor` | 9 | 先产生二进制浮点近似值，再将它传给 BigDecimal，导致折扣比例偏大 | 改用 `new BigDecimal("0.1")` |

这两项行为修复以示例约定为依据。实际进行代码精简时，需要先确认业务约定，将修复与保持行为的重构分开。

### 修正后的源码

```java
import java.math.BigDecimal;
import org.springframework.stereotype.Service;

@Service
class DiscountService {
    BigDecimal discount(String level) {
        if ("VIP".equals(level)) {
            return new BigDecimal("0.1");
        }
        return BigDecimal.ZERO;
    }
}
```

### 实际结果

| 项目 | 原始代码 | 修正后 |
| --- | --- | --- |
| Checkstyle 9.3 | 2 项 | 0 项 |
| PMD 7.17.0 | 1 项 | 0 项 |
| `discount("VIP")` | `0.1000000000000000055511151231257827021181583404541015625` | `0.1` |
| `discount(new String("VIP"))` | `0` | `0.1` |
| `discount("REGULAR")` 和 `discount(null)` | 均为 `0` | 均为 `0` |

静态审查直接读取源码，没有编译 Spring 项目。四种输入的返回值由单独的 Java 程序实测。编译示例时仅从本机缓存引用 spring-context 5.3.39，无需启动 Spring 容器。

## 如何复现

在临时目录放置 `DiscountService.java` 和内容为 `<project/>` 的 `pom.xml`。解压离线包后，从该目录运行以下 PowerShell 命令。每次独立扫描应使用新的工作目录。

```powershell
$skill = 'C:\skills\code-simply'
$python = Join-Path $skill 'runtime\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
$run = Join-Path $skill 'scripts\run.py'
$work = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
& $python -I -B -X utf8 $run doctor
if ($LASTEXITCODE -ne 0) { throw '离线自检失败，请查看上方诊断信息。' }
& $python -I -B -X utf8 $run review start --profile legacy --work $work --goal '检查会员折扣' --paths DiscountService.java
(Get-Content -Raw -Encoding UTF8 "$work\metrics.json" | ConvertFrom-Json).java | ConvertTo-Json -Depth 8
```

`java_checks` 列出两个工具的状态与命中数。`inventory.json` 的可维护性审查包含无用导入，行为与回归风险审查包含字符串比较和折扣精度。这三个命中之外，原有结构分析还保留了数字常量和变异点等候选项。无测试模块显示 `STATIC`、`NO_TESTS` 和 `SCAN_ONLY`，覆盖率和变异分数均不可用。

[完整审查流程](../../references/tools.md)仍需四个角色分别提交证据并由主代理完成决策。单次扫描结束时的 `INCOMPLETE` 是预期结果。

## Windows x64 验证

在 Wine 10 下使用 Windows 版 CPython 3.10.6 x64 和 Git，禁用 pip 索引。分别用 OpenJDK 8u202 和 Temurin JRE 8u514 验证，后者同时用 `-S` 禁用 Python 的 site 加载。测试环境中未预装 Tree-sitter。

`doctor` 从 `vendor/win_amd64` 加载两个解析器。`review start --base HEAD~1` 扫描样例提交中的 1 个 Java 文件、1 个方法，无解析缺口。Checkstyle 检出无用导入，PMD 检出用 `==` 比较字符串。扫描后 Git 工作树保持干净，未创建 Python 依赖缓存。此验证未覆盖 Windows 10 真机。

## 旧版实验的验证范围

- 本机 JDK 1.8.0_472 环境通过 39 项回归测试。四角色的收发和提交由测试夹具模拟，Java 分析器实际运行。
- macOS arm64 使用系统禁网策略，搭配本机 Python、同版本原生解析器和 JDK 8 运行离线包的 8 项 Java 集成测试，全部通过。两个示例合计命中 Checkstyle 3 项、PMD 3 项，扫描前后两个 Java 文件的 SHA-256 均一致。
- Windows 包的 32 个 EXE、DLL 和 PYD 均为 x86 PE32。两份 win32 wheel 由上游源码交叉编译，已核对导入符号和安装内容。未在 Windows 真机运行。包内 `doctor` 会解析一段临时源码，确认两个检查器能分别检测到预期问题。
- 漏交 PMD 候选项会拒绝提交，篡改 `metrics.json` 会阻止完成。缺少 Java 时其余分析仍继续，四角色提交后只能得到 `PARTIAL`。损坏 PMD 的副本会触发校验错误，同时保留 Checkstyle 的结果。
- 在另一个文件读取样例中，Checkstyle 命中空 `catch`，PMD 命中可能解引用空值的 `path == null && path.isEmpty()`，以及未关闭的 `FileInputStream`。
- [SonarQube](https://docs.sonarsource.com/sonarqube-server/user-guide/code-metrics/metrics-definition)覆盖可靠性、安全性、可维护性等指标。本包使用 PMD 和 Checkstyle 进行部分同类源码检查，不运行 SonarQube 服务，也不生成它的质量门禁结果。缺少项目类型信息时，部分依赖类型解析的规则可能漏报。
