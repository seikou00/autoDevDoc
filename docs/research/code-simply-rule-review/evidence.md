# 附件 B　规则验证与适用边界

> 本文记录 577f721 的实验与当时的选择。当前规则和计数方式见[运行方案](./README.md)，历史数据不能直接代表当前版本。

[评估结论和规则分工](./README.md)　·　[84 项原规则](./checkstyle.md)

## 1　方法

- 以仓库 `33e93dc` 的原技能作比较，远端 `448a684` 更新了 Spotless 流程，未改这两套规则和度量实现。基线分别是用户 XML、旧技能和新核心模式，三者分开统计。用户 XML 的规则清单、属性与摘要见附件 A。
- 在 Linux、OpenJDK 21、CPython 3.12、Node 24 上验证。先准备公开样本和工具依赖，后续分析仅用本地源码。未编译业务工程，未提供业务 classpath，未运行 Spring、React 或 Vue 应用。JAR 按仓库清单校验，Checkstyle 9.3、PMD 7.17.0 的主类文件版本为 52。Java 8 语法模式和真实的 JDK 8 运行环境是两个验证项。未在 Windows x86 或 JDK 8 实机运行。
- 标注样本每个文件有一个目标场景或一个预期放行的场景。命中率按**命中目标规则的正例文件数 ÷ 正例数**计算。例如在丢失 cause 的例子里只报 IllegalCatch 不计命中。负例受扰数按至少收到一条候选的正常及边界文件数计算，表示在本次审查目标下的误报代理值。一个合法卫语句也可能确实违反大括号规范，不能把所有受扰都解释为分析器错误。
- 重复按同一根因和同一修复计算。真实工程没有穷尽人工标注，只报告信号与抽查结果。所有数字均为本轮定向样本的实测，规则级别、降低噪声的取舍和架构裁决属于经验建议。未测 AI 的召回率或线上缺陷率。

## 2　原 XML 与 Java

按 [Checkstyle 9.3 文档源](https://github.com/checkstyle/checkstyle/tree/checkstyle-9.3/src/xdocs)逐项取默认参数，再核查[官方源码](https://repo.maven.apache.org/maven2/com/puppycrawl/tools/checkstyle/9.3/)和实际加载。来自同一标签的 559 个 Java 测试输入按规则名和样本目录匹配。按附件参数运行时有 73 个实例在对应样本中触发，另 11 个用长文件、超长匿名类、4 层 if、参数命名、导入和堆栈输出等专门样本触发。确认 84 项均能运行。该验证没有重跑上游完整测试套件。

**容易误读的行为。** Checkstyle 9.3加载了 record 样本并报组件数超限，PMD 的 Java 8 模式将该文件标为解析错误。四层 if 到第四层才报。两层 try 未触发默认 NestedTryDepth。缺少 Holder 时，带对应 SuppressWarnings 注解的比较仍报告。Hashtable 未被原非法导入规则识别。输出正则还命中了 exitHandler、注释和字符串。原 XML 的全局 error 不能直接供现有 warning 解析器使用。

### 39 个 Java 对照文件

| 方案 | 正例命中 | 负例受扰 | 原始诊断 | 紧凑信号 Token |
|---|---:|---:|---:|---:|
| 用户 XML | 15/19 | 8/20 | 35 | 436 |
| 旧技能两套 Java 工具 | 8/19 | 1/20 | 12 | 150 |
| 用户 XML 叠加旧 PMD | 16/19 | 9/20 | 43 | 538 |
| 核心组合再叠加 4 个重合检查 | 18/19 | 5/20 | 28 | 365 |
| 核心 8 个 Checkstyle ＋ 5 个 PMD | 17/19 | 4/20 | 21 | 275 |

这里以 Java 两个工具的输出为准，排除了结构、变异和 AI 判断。相较原 XML，核心 Java 工具的候选减少 40%，正例命中从 78.9% 到 89.5%。与旧技能相比新增信号也带来更多边界复核。旧结构扫描还会报仅注释的 catch 和仅用于 Javadoc 的导入，不能把本表当成旧版完整审查召回率。

| 目标组 | 样本 | 核心工具实测 |
|---|---|---|
| 空捕获 | 无内容、只有 TODO | 2/2。带解释的可选解析失败放行 |
| 字符串 | 字面量、两个 String 变量、未知外部返回值与字面量 | PMD 2/3。原检查命中字面量和外部返回，漏掉变量之间的比较 |
| 控制流 | 贯穿、条件赋值、实参赋值、游标额外推进、缺大括号 | 5/5 |
| 结构清理 | 双括号初始化、未使用导入、未使用局部变量 | 3/3 |
| 异常 | 丢失原因、仅原样重抛、无参和带流的堆栈输出 | 3/4。带流重载未命中 |
| 日志 | System.err.println、System.out.printf | 2/2。CLI 合法输出也会命中 |

5 个正常文件覆盖 equals、带 cause 包装、求和、null 比较和合法导入。15 个边界覆盖有说明的 catch、贯穿注释、读取循环、增强 for 重绑定、全局异常处理、文本中的打印、CLI 输出、驻留身份、连续卫语句、Javadoc 导入、显式跳步、单行卫语句、正常增强循环、降级返回和普通对象身份比较。核心剩余 4 个受扰样本是 CLI、两端 intern、手动跳步和无括号的单行卫语句。

**去重验证。** 叠加 Checkstyle 的 StringLiteralEquality 和 PMD 的 ImplicitSwitchFallThrough、AssignmentInOperand、UnusedLocalVariable 后，出现 5 条重复，分别落在字面量、贯穿、两处内嵌赋值和局部变量。另增加一次读取循环误报，以及一次未知外部返回命中。选择核心组合后这 5 条跨工具重复归零。交付代码用两个限定的结构线索补充外部方法结果与字面量比较及带流的堆栈输出。两条均为 Review，不计为已确认缺陷。另测同一行存在已知与未知类型的两个比较，保留各自的证据。

### Spring 的四项语义边界

在 20 个对照片段中试验 Tree-sitter 结构筛选，再人工核对。以下原型只用于评估，未将结构猜测作为新增硬规则。

| 专项 | 观察 | 建议 |
|---|---|---|
| 异常处理，4 例 | 记录后再抛能定位。返回成功吞错和合法降级都会匹配 catch 内 return。全局处理器可合理记录并转换 | 跟踪调用方对成功状态的解释，按异常链合并 |
| 依赖注入，5 例 | 可见相互注入的两个字段和同文件中手动实例化的服务。按标识符出现次数判断未使用依赖同时有漏报和误报 | 检查容器身份、实际引用、生成代码、注入规范与职责。局部源码不能构建完整 Bean 图 |
| 分层职责，5 例 | 复杂和简单 Controller 都能直连 Repository。纯转发和带事务语义的转发形状相近 | 先看邻近约定和方法提供的行为，避免为满足规则引入空层 |
| 日志安全，6 例 | 密码参数、全请求对象、字符串拼接可作线索。经过 mask、仅提取订单号、参数化普通 ID 的对照需区别 | 核查值来源、实际脱敏和日志落点。不复制真实敏感值到报告 |

## 3　前端

使用 [ESLint 9.39.1](https://eslint.org/docs/latest/rules/)、[eslint-plugin-react 7.37.5](https://www.npmjs.com/package/eslint-plugin-react/v/7.37.5)、[eslint-plugin-react-hooks 6.1.1](https://react.dev/reference/eslint-plugin-react-hooks)、[eslint-plugin-vue 10.5.1](https://eslint.vuejs.org/rules/)、vue-eslint-parser 10.2.0、globals 16.5.0。使用对应版本实际导出的规则实现与规则元数据，文档链接仅供查阅。原仓库没有相同的前端 lint 基线，参照组是实验构建的直接启用方案。

| 55 个文件 | JS 正例 | React 正例 | Vue 正例 | 负例受扰 | 原始诊断 | 紧凑信号 Token |
|---|---:|---:|---:|---:|---:|---:|
| 直接启用，未声明运行环境，所有条件赋值和宽松比较都报 | 12/14 | 7/11 | 8/11 | 8/19 | 46 | 686 |
| 标注浏览器环境，豁免约定参数、catch 形参、null 判空和带括号赋值 | 11/14 | 7/11 | 8/11 | 2/19 | 29 | 462 |
| 同一实验省略 Hooks immutability | 11/14 | 5/11 | 8/11 | 2/19 | 27 | 430 |

- JS 命中未定义、未使用、条件赋值、空块、空 catch、贯穿、宽松比较、不可达、重复条件、自赋值和恒定空值合并。漏掉依赖接口类型的加法、双层括号的条件赋值和两侧相同的业务逻辑。直接启用组的条件赋值多抓一个，也会误报刻意读取循环。
- React 命中条件 Hook、缺失依赖、漏 key、索引 key、直接改 props、Hook 状态和类组件 state。漏掉清理缺失、随机 key、派生状态与重复请求。额外实验中 no-deriving-state-in-effects 找到了派生状态例，set-state-in-effect 未命中该例，单例不足以支持扩大默认检查。
- Vue 命中直接写 props、computed 原地修改、异步、两种漏返回、原生和组件漏 key、setup props 解构。插件组遗漏索引 key、watch 回写和卸载清理。显式 return undefined 不一定报。Vue 3.5 合法 defineProps 解构样本未报。
- 6 个正常与 13 个合理边界文件还覆盖稳定 key、正确清理、React 特殊 use、不可变副本及正常 computed。剩余 2 个受扰是固定列表使用序号和有意保存 ref 快照。插件在一个 getter 上分别报告 async 与 await。合并后 28 条、443 Token。交付版本再从 Vue 模板 AST 提取索引别名线索，最终 29 条、27/36 个目标有线索、负例仍为 2/19。额外的 key 线索仅用于 Review。

## 4　真实项目与阈值

| 公开来源 | 取样范围 | 实测和人工复核 |
|---|---|---|
| [Spring Petclinic 3be767b](https://github.com/spring-projects/spring-petclinic/tree/3be767b4d6ebde5e331302c546d31a3e6884737c/src/main/java/org/springframework/samples/petclinic) | 全部 30 个生产 Java 文件 | 原 XML 报 106 条。RequireThis 25、制表符 22、重复字符串 19、分隔符换行 13，合计 79 条。旧版与核心的两个 Java 工具均为 0。4 个 Controller 直接持有 5 处 Repository 依赖，符合该项目的常见结构 |
| [Redux v4.2.1](https://github.com/reduxjs/redux/tree/v4.2.1/examples) | async 与 todos 的 src，排除 spec，共 19 个 JS 文件 | Posts.js 第 7 行使用序号作 key。async/src/index.js 第 11 行依赖 process.env 的构建注入，保留 Review。AddTodo.js 中局部 ref 变量重绑定不属于 props、state 修改，已过滤 |
| [Vuex v4.1.0](https://github.com/vuejs/vuex/tree/v4.1.0/examples) | classic 与 composition 的 shopping-cart、todomvc 组件，共 10 个 Vue 文件 | 两个 todomvc/App.vue 第 36 行静态筛选器列表缺 key。第 24 行 filteredTodos 使用 index，筛选后身份可能改变，更值得优先核查 |

框架示例是公开工程中的可定位源文件。没有将这些候选一律标为缺陷。实际应用的项目级规则、插件版本和数据契约可能不同。

使用 Python Tree-sitter 0.25.2、Java 文法 0.23.5、JavaScript 文法 0.25.0 和 Vue compiler-sfc 3.5.22 做阈值原型。交付的标准版复用现有 tree-sitter-language-pack 0.13.0 提取 Vue 脚本，未引入新的 Python 依赖。每项按上限减一、等于、加一构造 Java 和 JavaScript 片段，共 42 例，触发结果全部符合严格大于。另测嵌套函数、else-if、组合条件、模板坐标和无方法体声明。

下表基于 59 个文件的 206 个有实现的可执行单元，其中 Java 96、JS 51、Vue 内联脚本 59。列顺序为有效行、参数数、if 深度、循环深度、布尔运算符、圈复杂度、Lambda 或箭头函数有效行数。另有 5 个 Java 接口声明，审查保留其签名与参数，不为其生成虚构的 CC。

| 组别 | 七项上限 | 各指标超限次数 | 合并后单元数 |
|---|---|---|---:|
| 收紧 | 30 / 4 / 1 / 1 / 2 / 8 / 10 | 0 / 2 / 4 / 0 / 0 / 2 / 5 | 11 |
| 推荐起点 | 40 / 5 / 2 / 2 / 3 / 10 / 15 | 0 / 0 / 0 / 0 / 0 / 0 / 1 | 1 |
| 放宽 | 50 / 6 / 3 / 3 / 4 / 12 / 20 | 0 / 0 / 0 / 0 / 0 / 0 / 0 | 0 |

唯一超限项是 [Redux posts reducer 第 16 行](https://github.com/reduxjs/redux/blob/v4.2.1/examples/async/src/reducers/index.js#L16)，19 个有效行，CC 为 4。分支直接对应动作和状态返回，建议保留。样本中普通函数最多 25 个有效行，循环最深 1 层。这组数据能验证计数和提示量，不能证明 40 行或 2 层循环是最优阈值。

## 5　耗时和上下文

冷启动各 5 次，顺序交替，表中为中位数。Checkstyle 通过 JPype 启动新 JVM，以相同监听器调用 Java API，禁用缓存。PMD 使用独立 CLI、单线程、Java 8 源码模式和内置规则。ESLint 用独立 Node 进程。热测复用进程，预热 3 次再取 21 次中位数。所有耗时仅适用于当前机器、进程模型和样本。

| 工具及样本 | 基线 | 调整后 |
|---|---:|---:|
| Checkstyle，30 个 Java 文件，冷 | 原 XML 1,985 ms，旧技能 1,516 ms | 1,563 ms |
| Checkstyle，30 个 Java 文件，热 | 原 XML 126.4 ms，旧技能 41.8 ms | 41.7 ms |
| PMD，30 个 Java 文件，冷 | 旧技能 2,336 ms | 1,989 ms |
| ESLint，29 个前端文件，冷 | 直接启用 1,218 ms | 1,315 ms，关闭 immutability 为 1,107 ms |
| 单个 OwnerController，冷 | 未单测旧版 | Checkstyle 1,087 ms，PMD 1,601 ms |
| 单文件热测 | 未单测旧版 | Checkstyle 8.6 ms，React Posts 4.3 ms，Vue App 18.0 ms |

单独的 Tree-sitter 计数原型对 59 个文件耗时中位数 28.1 ms，单个 OwnerController 为 2.9 ms。重复 25 次，输入已读入内存，不含 SFC 提取和启动。核心模式没有在所有工具上加速。优先减少无关分析器启动和重复信号，保留能识别 props、state 写入的 immutability。

以 js-tiktoken 1.0.21 的 o200k_base 分词。表中紧凑信号使用文件、行、列、规则名四列，制表符连接，排序后按换行拼接。原 XML 本身为 3,275 Token，无需在每轮附给审查者。Petclinic 原 XML 106 条为 2,871 Token。紧凑信号只代表消息大小，不能代表完整审查。

### 交付版本的同范围复测

标准包解压后分别用 `review start --profile legacy` 和默认 core，选同一批 Petclinic 文件、不运行项目测试。对两份 inventory 逐项断言文件、方法名和起止行一致。两个模式都有 **30 个文件单元、101 个方法或声明单元**。两边都保留 95 个变异位置和 1 对重复候选。旧结构扫描产生 38 组信号，展开后含 82 个重复字符串位置、9 个数字和 2 处混合嵌套。该样本中核心结构扫描没有超限提示。

| 相同 131 个单元 | 四个角色的提示 | 批次与上下文文件 | 合计 | 本次启动耗时 |
|---|---:|---:|---:|---:|
| legacy | 3,994 | 60,329 | 64,323 | 5.592 s |
| core | 4,196 | 43,156 | 47,352 | 4.923 s |

按每份提示 Markdown 和批次 JSON 各编码一次求和。**输入材料减少 26.4%**，包含角色指令、结构证据和候选，不含实际读取的业务源码、模型回复、重试或计费开销。启动时间为单轮实测，不能当作稳定提速承诺。另用 59 个公开文件运行核心版，识别 211 个方法或声明、1 条复杂度提示和 6 条前端信号。标准工具未报解析缺口。Vue 的覆盖率、重复对和变异仍不支持，单独在 web_checks 中披露。

## 6　复核入口与限制

- [核心回归用例](../../../tests/test_core_review.py)覆盖七个阈值、混合嵌套、无方法体契约、Java 主检及其覆盖边界、SFC 定位、插件缺失和前端增量范围。执行 `python3 -m unittest discover -s tests -v`。前端集成用例需要事先指定可信的 `CODE_SIMPLY_NODE_MODULES`。
- [PMD 旧规则用例](../../../tests/test_pmd_rules.py)保留 23 条原始规则逐条阳性断言。[工作流用例](../../../tests/test_workflow.py)保留兼容模式的抑制、错误隔离、结果完整性与复查。离线包运行 `doctor` 验证两个 Java 工具。所有源代码样本均在独立工作区分析，无需将实验材料或前端依赖复制进技能。
- 对照试验的一次性生成器、原 XML 和外部项目源码未入库。仓库中的测试覆盖关键验收条件，不能单靠它们逐字复现所有样本、Token 或耗时数字。公开来源、取样条件和测量口径列于上文。
- 规则行为参照 [PMD 7.17.0 最佳实践](https://docs.pmd-code.org/pmd-doc-7.17.0/pmd_rules_java_bestpractices.html)、[易错代码](https://docs.pmd-code.org/pmd-doc-7.17.0/pmd_rules_java_errorprone.html)、[设计规则](https://docs.pmd-code.org/pmd-doc-7.17.0/pmd_rules_java_design.html)、[Vue 插件规则](https://eslint.vuejs.org/rules/)、[React Hooks 规则](https://react.dev/reference/eslint-plugin-react-hooks/lints/rules-of-hooks)。PMD 的实际签名匹配与可用性另核对了随包 JAR 内的分类规则说明和 XPath。
