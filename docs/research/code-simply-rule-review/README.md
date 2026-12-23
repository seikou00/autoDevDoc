# code-simply 最小代码审查规则集

[原 XML 逐项清单](./checkstyle.md)　·　[实验方法、样本和结果](./evidence.md)

**默认核心审查启用 15 个 Checkstyle 检查（8 项通用规则、7 项复杂度提示）和 5 个 PMD 检查。** 前端按改动文件加载 ESLint 及对应插件。七个复杂度指标只定位值得阅读的方法。AI 只处理需要调用方、生命周期或业务契约才能确认的风险。

[技能入口](../../../SKILL.md)的 `review start` 默认使用 `core`，`--after` 继承基线。独立 `scan` 同样默认使用核心配置，按文件类型调用 Java 或 Node 工具。原结构扫描可用 `scan --profile legacy`。升级后重新建立审查基线。

**迁移影响。** 核心模式不再运行旧版专属的 BigDecimal、资源、并发和安全等检查。需要这些信号时用 `review start --profile legacy` 选择原 [Checkstyle 9 项](../../../tools/java/checkstyle.xml)和 [PMD 23 项](../../../tools/java/pmd.xml)。两种模式不能直接比较告警总数。标准版的前端检查需有本地工具，Java 专用离线版无需 Node。详见[运行说明](../../../references/diagnostics.md)。

| 原 XML 的 84 个检查实例 | 数量 | 处理 |
|---|---:|---|
| 保留 | 6 | 缺大括号、未使用导入、双括号初始化、贯穿、表达式内赋值、未使用局部变量 |
| 调整 | 12 | 空捕获和循环变量收窄条件，字符串比较和两条输出正则转 PMD，七项度量由 Checkstyle 执行 |
| Remove | 66 | 移出格式、命名偏好、机械数量和其他低收益、重复或范围外检查。纯格式由 Spotless、Prettier 负责 |

**历史选型实验（577f721）。** 在 19 个 Java 目标样本中，原 XML 命中 15 个，核心 Java 工具命中 17 个。另外 2 个当时由结构分析给出 Review 线索，当前版本已移除该补充检测。20 个正常或合理边界样本中，产生候选的从 8 个降到 4 个。前端收窄规则后，19 个正常或边界样本中被标记的从 8 个降到 2 个，代价是额外漏掉一个有双层括号的条件赋值。选用这些设置是对低噪声的取舍。数据来自小规模定向测试，详见[实验记录](./evidence.md)。

## 1　级别与证据

| 级别 | 发布条件 |
|---|---|
| Error | 有高置信缺陷证据，能指出触发路径与后果。表内 Error 以同一行所列前提成立为准 |
| Warning | 可确认的结构或质量风险，可能有合理用法。先排除明确例外 |
| Review | 工具只能给线索。需要检查上下文，无法确认时说明缺口，不推断业务缺陷 |
| Remove | 不作为本次独立检查，不为它另起工具进程或发送上下文 |

[Checkstyle 配置](../../../tools/java/checkstyle.xml)中，warning 用于常规检查，info 用于复杂度提示，error 留给工具和解析错误。[PMD 核心配置](../../../tools/java/pmd-core.xml)直接引用内置规则。[ESLint 配置](../../../tools/eslint.json)按通用规则、复杂度、React 和 Vue 分组。调整默认值时修改配置，使用打包脚本重新生成分发包。

## 2　Java 通用规则

| 目标 | 唯一主检 | 级别 | 何时报告与何时放行 |
|---|---|---|---|
| 空异常捕获 | Checkstyle `EmptyCatchBlock` | Warning | 无处理且无理由，或只有 TODO、FIXME、纯标点。允许明确说明预期失败与恢复路径的捕获。注释不能证明恢复有效 |
| 字符串错误比较 | PMD `UseEqualsToCompareStrings` | Error | 两端确认为 String，业务需要内容相等却用 `==` 或 `!=`。排除 null 检查、明确驻留或身份契约。修复时保留 null 语义 |
| switch 意外贯穿 | Checkstyle `FallThrough` | Warning | 非空分支可进入下一组且无意图标记。共享空标签、已终止路径和规范的贯穿注释放行 |
| 表达式内意外赋值 | Checkstyle `InnerAssignment` | Warning | 优先看条件、嵌套表达式和调用实参。保留常见的读取后与终止值比较。确认赋值替代比较并改变分支时才按 Error |
| 循环控制变量异常修改 | Checkstyle `ModifiedControlVariable` | Warning | 跳过增强 for 的元素重绑定。常规 for 更新段之外又改变游标时核对漏项。成对消费、显式跳过和手动推进需看循环契约 |
| 控制体缺大括号 | Checkstyle `NeedBraces` | Warning | 仅 if、else、for、while、do。优先多行和缩进误导。对明确遵循项目约定的单行卫语句免报，允许提前返回 |
| 双括号初始化 | Checkstyle `AvoidDoubleBraceInitialization` | Warning | 关注隐式匿名子类与实例初始化。替换前核对可变性、空元素、顺序、序列化和外部引用 |
| 未使用导入 | Checkstyle `UnusedImports` | Warning | 保留 Javadoc 引用。星号、同名及静态重载不做未经验证的删除 |
| 未使用局部变量 | Checkstyle `UnusedLocalVariable` | Warning | 声明后未读。不能顺带删除有副作用的初始化、异常触发或资源管理。9.3 对模式变量有缺口 |

字符串主检需要类型证据。外部方法返回类型无法解析时，由审查者核对方法结果和字符串字面量的比较。静态工具不能证明驻留意图，PMD 的字符串与控制台输出信号先交 Review，经核实后再按表定级。PMD 失败单列缺口。原 `StringLiteralEquality` 留在兼容模式。

## 3　Spring 只审四项

| 专项 | 执行工具 | 级别 | 裁决条件 |
|---|---|---|---|
| 异常处理 | PMD `PreserveStackTrace` | Error | 捕获后另抛异常，能确认仅保留消息或完全丢失原因。自定义工厂、包装构造器、`initCause` 或 suppressed 链需沿实际路径核对 |
| 异常处理 | PMD `AvoidRethrowingException` | Warning | 只有原样再抛，且删除 catch 不改变其他 catch 的选择、清理和契约 |
| 异常处理 | PMD `AvoidPrintStackTrace` | Warning | 禁止直接调用无参 `Throwable.printStackTrace()`。带流重载与类型不明调用由 Review 核验，避免误伤同名方法 |
| 异常处理 | AI Review | Review | 空捕获复用 Java 结果。核查返回成功掩盖失败、重复捕获、包装和记录。允许全局处理器、边界转换与合理降级。不以捕获 Exception 本身定罪 |
| 依赖注入 | AI Review，参考声明和调用关系 | Review | 尊重项目规范，优先构造器注入。核查新增字段注入、可证实的 Bean 循环、绕过容器的实例化、未使用依赖和不相关职责。`@Bean` 工厂、DTO、测试替身、延迟依赖及生成构造器需区分。数量不能证明膨胀 |
| 分层职责 | AI Review，参考相邻入口和被调用方 | Review | Controller 接收请求、转换参数及响应，Service 处理业务与编排，Repository、Mapper、DAO 负责数据访问。找出复杂业务下沉机会、反向或混乱调用。已有扁平架构可直连，避免强建层、无意义接口和纯转发。保留有边界契约的方法 |
| 日志安全 | AI Review，核对来源、脱敏与输出点 | Error | 已证实明文密码、Token、密钥或敏感个人信息进入日志。仅展示脱敏证据。参数占位符不会自动脱敏 |
| 日志安全 | PMD `SystemPrintln` | Warning | 禁止用标准输出、错误流打印业务日志。限可确认的业务输出，排除合法 CLI 用法。规则仅识别部分 print 系列调用 |
| 日志安全 | AI Review | Review | 完整请求、响应或敏感对象需查序列化字段及脱敏。沿用统一框架和参数化日志，在负责处理的边界保留必要上下文和一次堆栈。与异常重复记录合并 |

## 4　JavaScript 通用规则

| 目标 | 执行工具 | 级别 | 范围与例外 |
|---|---|---|---|
| 未定义引用 | ESLint `no-undef` | Error | 先确认环境全局量、构建注入、模板宏与解析器。环境未知时记录缺口 |
| 未使用变量 | ESLint `no-unused-vars` | Warning | 对齐 JSX 和模板使用。原型采用 after-used、忽略下划线开头的约定参数及 catch 形参，交由空捕获规则检查处理行为 |
| 条件赋值 | ESLint `no-cond-assign` | Warning | 采用 except-parens，保留显式读取循环。带额外括号的错误赋值可能漏报 |
| 空控制块和空捕获 | ESLint `no-empty` | Warning | 不统一放过空 catch。含注释块通常放行，只有占位注释的吞错需 Review。空函数体不在此规则覆盖内 |
| 意外贯穿 | ESLint `no-fallthrough` | Warning | 排除共享空标签和紧邻的有意贯穿标记 |
| 意外类型转换 | ESLint `eqeqeq` | Warning | 严格比较，允许约定的 null 合并判空。仅覆盖宽松等值，不能推断加法、字符串拼接或接口值类型 |
| 不可达代码 | ESLint `no-unreachable` | Error | 可证实的终止路径后代码 |
| 重复或被覆盖的条件 | ESLint `no-dupe-else-if` | Warning | 核查表达式纯度与分支可达性。带副作用调用不能视作恒等 |
| 冗余表达式 | ESLint `no-self-assign`、`no-constant-binary-expression` | Warning | 分别覆盖自赋值、恒定比较或短路结果。属性访问器可能有副作用，两者指向同一修复时合并 |
| 其余隐式转换与重复逻辑 | AI Review，复用现有结构相似证据 | Review | 核对输入契约、求值顺序、异常与共同变更原因。重复字符串、形似条件或相同片段不直接要求抽象 |

## 5　React 专项

| 目标 | 执行工具 | 级别 | 裁决条件 |
|---|---|---|---|
| Hooks 顺序和位置 | `react-hooks/rules-of-hooks` | Error | 常规 Hooks 不能在条件、循环或普通回调内调用。按安装版本理解 React 的特殊 `use` API |
| 依赖遗漏与过期闭包 | `react-hooks/exhaustive-deps` | Warning | 确认捕获值和更新时机。不要靠补入不稳定对象制造重跑，也不要盲删依赖 |
| 列表缺 key | `react/jsx-key` | Warning | 同级迭代元素缺 key。插件不能证明运行时唯一性 |
| 不稳定或重复 key | `react/no-array-index-key`、AI Review | Review | 排序、插入、过滤或含输入状态时检查身份错配。静态不变列表可接受序号。随机 key、同值 ID 需看数据 |
| 直接写 props 或 state | `react-hooks/immutability`、`react/no-direct-mutation-state` | Error | 分别核对函数组件的共享输入、类组件的 state。前者还会命中其他可变值，先按 Review 筛选。排除局部副本和合法初始化 |
| Effect 资源清理 | AI Review | Review | 对照订阅、定时器、监听器等资源的所有者、依赖变化、卸载和过期结果。无外部资源的 Effect 不要求空清理函数 |
| 重复状态、冗余 Effect、重复请求 | AI Review | Review | 核查能否从已有状态同步派生、请求键及缓存，区分开发环境重挂载、重试、分页和真实重复 |

`react/jsx-uses-vars` 和 `react/jsx-uses-react` 只辅助绑定识别，不独立产生审查项。JSX 转换模式会影响 React 导入是否需要保留。

## 6　Vue 专项

| 目标 | 执行工具 | 级别 | 裁决条件 |
|---|---|---|---|
| 直接修改 props | `vue/no-mutating-props` | Error | 核心使用 shallowOnly，拦截直接重绑定。嵌套对象共享写入看所有权及父子约定，交 Review |
| computed 副作用 | `vue/no-side-effects-in-computed-properties` | Warning | 排查写响应式源或原地修改数组。先复制再排序可放行 |
| computed 异步操作 | `vue/no-async-in-computed-properties` | Error | 计算属性 getter 内 async、await 或已知异步操作。同一 getter 的多个异步证据只报一次 |
| computed 无有效返回 | `vue/return-in-computed-property` | Error | 明显漏返回或裸 return。显式 undefined 和领域上无效的值还需核对契约 |
| v-for 缺 key | `vue/require-v-for-key`、`vue/valid-v-for` | Warning | 前者负责普通元素，后者只取组件缺 key 的 requireKey 诊断。遵循项目的 Vue 版本和 template 放置规则 |
| key 身份不稳定 | AI Review | Review | 阅读模板，检查迭代序号作 key 的情形。核对列表是否重排、是否用稳定的对象属性名和同级唯一性 |
| 响应性丢失 | `vue/no-setup-props-reactivity-loss`、`vue/no-ref-object-reactivity-loss` | Review | 区分需要持续同步与有意快照。Vue 3.5 的同一 script setup 内响应式 defineProps 解构需按编译语义核对 |
| watch 反馈或重复执行 | AI Review | Review | 看源、回写、收敛条件、immediate 及是否已有初次请求。相同写入不一定触发循环 |
| 卸载清理 | AI Review | Review | 关注外部监听、定时器、异步创建的 watch 等。同步绑定到组件作用域且自动停止的观察器无需额外清理 |

## 7　复杂度与增量执行

Java 由 Checkstyle 检查，前端由 ESLint 检查。只把超限当成复核线索。核心模式下 Tree-sitter 为这两类源码提供方法位置和解析缺口，不再另算一遍。覆盖率工具的复杂度数据仅保留为辅助证据。

| 指标 | Checkstyle 9.3 | ESLint 9 |
|---|---|---|
| 行数 | MethodLength 40，包含花括号，跳过空行与单行 // 注释，块注释计入 | max-lines-per-function 40，跳过空行和纯注释行 |
| 参数 | ParameterNumber 5 | max-params 5 |
| 嵌套 | NestedIfDepth、NestedForDepth 各允许两层，XML 从零计数。混合 while 和 do 循环需另行复核 | max-depth 2，按混合层级计算 |
| 布尔表达式 | BooleanExpressionComplexity 3，仅逻辑与、或 | 无单独上限 |
| 圈复杂度 | CyclomaticComplexity 10 | complexity 10 |
| Lambda | LambdaBodyLength 15，按方法体跨度 | 箭头函数沿用普通函数行数上限 |

**范围与成本。** 沿用 Git 变更、`--base`、`--paths` 和 `--include` 选择文件。按完整文件解析以保留作用域和跨行引用。相邻和 `--related` 文件可用于相似度参照，不因参照而启动额外的 Java、ESLint 检查。工具处理到文件级，归因新增问题时再核对 diff，避免把同文件历史存量当成回归。每轮每种分析器批量处理，前端按需加载插件，Java 专用离线包不依赖 Node。格式化差异单列。

**去重顺序。**

1. 主检唯一。贯穿、内嵌赋值和未使用局部变量交 Checkstyle，核心不再叠加 PMD 同类规则。未使用导入、空捕获不再由 Tree-sitter 重复发出。JS 绑定交 ESLint，Vue 模板交插件。
2. 保留工具报告的规则名和位置。Vue 异步告警按 getter 归并。不同复杂度规则分别保留证据，审查时按实际修复合并。
3. 语义层按能否用同一个修复解决来合并。保留所有受影响位置，区别同一行的不同根因。相同异常在两个边界被记录只提一次。丢失原因和泄露敏感值若需不同修复则分列。审查者核实后再定级，不把静态信号数量当缺陷数。
4. 审查上下文按角色和批次分发，保留证据而不在提示中复制整份 XML、插件输出或源码。无工具时展示 SKIPPED、BLOCKED 或 PARTIAL 及原因，不能把零信号当作检查通过。
