# 附件 A　Checkstyle 原规则逐项决策

> 本文记录 577f721 的实验与当时的选择。当前规则和计数方式见[运行方案](./README.md)，历史数据不能直接代表当前版本。

[返回评估报告](./README.md)　·　[查看实验记录](./evidence.md)

本次评估的 Checkstyle XML共 278 行，SHA-256 为 `e8e97c9855beedf2d707a9bc7fa20338e07d6b68c0f9737654128ee1515f853d`。按 XML 实例计 **87 个模块，84 个检查，82 种检查名**。两个 RightCurly 和两个 RegexpSingleline 分别列出。保留 6 项，调整 12 项，移除 66 项。调整含 7 项度量迁移、2 项 Checkstyle 行为调整和 3 项 PMD 替代。级别是审查级别。

## 运行设置

| 附件行 | 模块 | 原设置与核对 | 建议 |
|---:|---|---|---|
|7|[Checker](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config.xml#L273)|UTF-8、仅 java、全局 error、相对缓存 build/cacheFile。9.3 默认全扩展、UTF-8、error、无缓存、遇异常中止。|保留编码与范围。现有适配器只接收 warning 作为信号，Error 在解析之后映射。沿用技能失败隔离，避免共享附件缓存。|
|27|[SuppressWarningsFilter](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_filters.xml#L1833)|9.3 还需要 TreeWalker 下的 [SuppressWarningsHolder](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_annotation.xml)。附件缺失。|Remove 孤立过滤器。需要保留项目抑制时成对处理，记录被抑制的证据。实测加了对应注解的错误字符串比较仍报告。|
|29|[TreeWalker](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config.xml#L508)|tabWidth 为 4。默认 8，TreeWalker 默认处理 java。|保留 Java AST 容器。对齐实际列坐标，不能用这个设置推断 Checker 下所有文件检查都按 4 展开。|

## 如何看表

规则名链接到 [9.3 官方文档源](https://github.com/checkstyle/checkstyle/tree/checkstyle-9.3/src/xdocs)对应行。版本来自该版本源码的 `@since`，说明检查首次提供的版本，单个参数可能更晚加入。表中列与决定相关的默认值，长 token 集与通用继承项参见链接。“沿用默认”表示附件没有另行设置相应属性。

CS 指 Checkstyle。实测列数字为原规则在对应上游样本组产生的诊断条数。**补测** 表示上游分组未命中附件特定条件，已用额外样本确认触发。不能按该列估算项目误报率。Remove 表示不进入本次核心审查。格式类统一由项目 Spotless 或 Prettier 处理，不要求格式器实现每一项原偏好。


## 文件和长度

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|13|[FileTabCharacter](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L591) · 5.0|`eachLine=false`、`fileExtensions=all files`|`eachLine=false`|Remove|2|Tab 只报每文件首个命中行，改由 Spotless 处理。|
|17|[FileLength](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_sizes.xml#L226) · 5.0|`max=2000`、`fileExtensions=all files`|`max=250`|Remove|补测|250 行无法区分业务分支、注释和声明。按函数看成本。|
|21|[LineLength](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_sizes.xml#L481) · 3.0|`fileExtensions=all files`、`ignorePattern="^$"`、`max=80`|`fileExtensions=java`、`max=150`、`ignorePattern=^package.*\|^import.*\|a href\|href\|http://\|https://\|ftp://`|Remove|补测|自定义忽略式还会跳过含 href 或 URL 的长行。9.3 内部另跳过行首 package 和 import。交格式器。|

## 规模与复杂度

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|32|[AnonInnerLength](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_sizes.xml#L19) · 3.2|`max=20`|`max=100`|Remove|补测|只量匿名内部类。100 行不能证明职责混杂。|
|36|[MethodLength](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_sizes.xml#L855) · 3.0|`max=150`、`countEmpty=true`、`tokens=METHOD_DEF, CTOR_DEF, COMPACT_CTOR_DEF`|`tokens=METHOD_DEF`、`max=20`、`countEmpty=false`|调整 · Tree-sitter · Review|补测|仅方法体起止花括号区间。关闭 countEmpty 会扣空行和识别出的注释行。改按有效行上限 40。|
|42|[LambdaBodyLength](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_sizes.xml#L324) · 8.37|`max=10`|`max=10`|调整 · Tree-sitter · Review|6|按 lambda 体跨度检查。统一为有效行上限 15，单独归属。|
|46|[ParameterNumber](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_sizes.xml#L1086) · 3.0|`max=7`、`ignoreOverriddenMethods=false`、`tokens=METHOD_DEF, CTOR_DEF`|`tokens=METHOD_DEF`、`max=4`|调整 · Tree-sitter · Review|12|限方法 4 参，未选构造器。改为声明参数上限 5，框架固定签名可豁免。|
|51|[MethodCount](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_sizes.xml#L639) · 5.3|`maxTotal=100`、`maxPrivate=100`、`maxPackage=100`、`maxProtected=100`、`maxPublic=100`|`maxPublic=10`|Remove|补测|public 限 10，其他上限仍在。公开 API 多不等于职责过多。|
|55|[ReturnCount](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L6294) · 3.2|`max=2`、`maxForVoid=1`、`format="^equals$"`|`max=2`|Remove|15|max 只管有值返回。无值返回仍限 1，默认豁免 equals。样本中的卫语句遭误报。|
|59|[RecordComponentNumber](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_sizes.xml#L1228) · 8.36|`max=8`、`accessModifiers=public, protected, package, private`|`max=5`|Remove|34|限制 record 头部组件数量，普通构造器不受它约束。|
|63|[ThrowsCount](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_design.xml#L953) · 3.2|`max=4`、`ignorePrivateMethods=true`|`max=4`|Remove|13|附件实际为 4，注释写 5。统计 throws 声明且默认略过私有方法，无法判断异常链。|
|67|[NestedIfDepth](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L4899) · 3.2|`max=1`|`max=2`|调整 · Tree-sitter · Review|补测|9.3 以外层为 0，max 2 到第 4 层才报。新口径外层为 1。|
|71|[NestedTryDepth](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L5020) · 3.2|`max=1`|沿用默认|Remove|6|默认允许嵌套 1 层。资源清理或局部恢复常有合理嵌套。只在异常处理有风险时看上下文。|
|73|[NestedForDepth](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L4788) · 5.3|`max=1`|`max=2`|调整 · Tree-sitter · Review|6|9.3 以外层为 0，只跟踪 for 类节点。改为所有循环混合计数，外层为 1。|
|77|[BooleanExpressionComplexity](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_metrics.xml#L19) · 3.4|`max=3`、`tokens=LAND, BAND, LOR, BOR, BXOR`|`max=3`|调整 · Tree-sitter · Review|10|9.3 也计部分按位运算，调用实参等有例外。跨语言仅取逻辑与、或。|
|81|[CyclomaticComplexity](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_metrics.xml#L1022) · 3.2|`max=10`、`switchBlockAsSingleDecisionPoint=false`|`max=4`|调整 · Tree-sitter · Review|6|附件上限 4。恢复起始上限 10，统一决策点及函数边界。|

## 块与声明

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|85|[LeftCurly](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_blocks.xml#L645) · 3.0|`option=eol`、`ignoreEnums=true`|`tokens=附件 86–90 行`|Remove|173|只管左括号位置。交格式器。|
|93|[RightCurly](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_blocks.xml#L1221) · 3.0|`option=same`|`id=RightCurlySame`、`tokens=附件 95–96 行`|Remove|55|同行策略，另选 do 等。交格式器。|
|99|[RightCurly](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_blocks.xml#L1221) · 3.0|`option=same`|`id=RightCurlyAlone`、`option=alone`、`tokens=附件 102–103 行`|Remove|327|单独成行策略，覆盖类、方法、循环等。与上一实例分开统计。|
|106|[NeedBraces](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_blocks.xml#L916) · 3.0|`allowSingleLineStatement=false`、`allowEmptyLoopBody=false`、`tokens=LITERAL_DO, LITERAL_ELSE, LITERAL_FOR, LITERAL_IF, LITERAL_WHILE`|沿用默认|保留 · CS · Warning|138|控制体须有一对花括号。保留 if、else、for、while、do，允许项目明确许可的简洁卫语句经复核免报。|
|110|[InnerTypeLast](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_design.xml#L543) · 5.2|见规则定义|沿用默认|Remove|12|限制内部类型放置顺序。局部就近定义可能更清楚。|
|112|[DeclarationOrder](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L639) · 3.2|`ignoreConstructors=false`、`ignoreModifiers=false`|沿用默认|Remove|75|检查声明与访问级别次序。重排静态或实例初始化可能改变行为。|
|114|[ArrayTypeStyle](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_misc.xml#L19) · 3.1|`javaStyle=true`|沿用默认|Remove|20|数组方括号位置属于风格。|
|116|[UpperEll](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_misc.xml#L2629) · 3.0|见规则定义|沿用默认|Remove|1|限制 long 字面量后缀为大写 L。收益不足以单列。|

## 名称

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|118|[AbbreviationAsWordInName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L29) · 5.8|`allowedAbbreviationLength=3`、`allowedAbbreviations={}`、`ignoreFinal=true`、`ignoreStatic=true`、`ignoreStaticFinal=true`、`ignoreOverriddenMethods=true`|`ignoreStatic=true`、`ignoreStaticFinal=true`、`ignoreOverriddenMethods=true`、`allowedAbbreviationLength=3`|Remove|125|长度 3 可容许连续 4 个大写字母。默认也忽略 final 等情形。缩写长度无法判断业务命名。|
|125|[AbstractClassName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L383) · 3.2|`format="^Abstract.+$"`、`ignoreModifier=false`、`ignoreName=false`|沿用默认|Remove|25|同时核对名称和 abstract 修饰符。项目命名偏好。|
|127|[ClassTypeParameterName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L694) · 5.0|`format="^[A-Z]$"`|沿用默认|Remove|6|约束类泛型参数为单个大写字母，可能损失领域含义。|
|129|[InterfaceTypeParameterName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L1212) · 5.8|`format="^[A-Z]$"`|沿用默认|Remove|2|约束接口泛型名，非正确性检查。|
|131|[RecordTypeParameterName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L2799) · 8.36|`format="^[A-Z]$"`|沿用默认|Remove|9|约束 record 泛型名，与构造器无关。|
|133|[ConstantName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L806) · 3.0|`format="^[A-Z][A-Z0-9]*(_[A-Z0-9]+)*$"`|沿用默认|Remove|18|常量大小写与下划线偏好。|
|135|[LambdaParameterName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L1306) · 8.11|`format="^[a-z][a-zA-Z0-9]*$"`|沿用默认|Remove|补测|约束 lambda 参数名，无法评价局部语义。|
|137|[LocalVariableName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L1557) · 3.0|`format="^[a-z][a-zA-Z0-9]*$"`、`allowOneCharVarInForLoop=false`|`format=^[a-z](_?[a-zA-Z0-9]+)*$`|Remove|9|附件另外允许部分下划线。属于变量命名偏好。|
|141|[MemberName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L1747) · 3.0|`format="^[a-z][a-zA-Z0-9]*$"`|`format=^[a-z][a-zA-Z0-9]*$`|Remove|45|实例成员命名约束，无语义判断。|
|145|[MethodName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L1921) · 3.0|`format="^[a-z][a-zA-Z0-9]*$"`、`allowClassName=false`|`format=^[a-z][a-zA-Z0-9]*$`|Remove|33|方法命名正则不检查职责表达。|
|149|[PackageName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L2245) · 3.0|`format="^[a-z]+(\.[a-zA-Z_][a-zA-Z0-9_]*)*$"`|`format=^[a-z]+(\.[a-zA-Z_]\w*)*$`|Remove|补测|附件仅严格约束首段小写，后续段可有大写或下划线。交项目约定。|
|153|[ParameterName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L2365) · 3.0|`format="^[a-z][a-zA-Z0-9]*$"`、`ignoreOverridden=false`、`accessModifiers=public, protected, package, private`|`format=^[a-z][a-zA-Z0-9]*$`|Remove|补测|方法和构造器参数命名，与参数是否有用无关。|
|157|[RecordComponentName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L2695) · 8.40|`format="^[a-z][a-zA-Z0-9]*$"`|`format=^[a-z][a-zA-Z0-9]*$`|Remove|12|约束 record 组件名，与普通构造器参数无关。|
|161|[TypeName](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_naming.xml#L3048) · 3.0|`format="^[A-Z][a-zA-Z0-9]*$"`|`format=^[A-Z][a-zA-Z0-9]*$`|Remove|24|类型命名格式交项目约定。|

## 导入与注解

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|165|[AvoidStarImport](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_imports.xml#L19) · 3.0|`excludes={}`、`allowClassImports=false`、`allowStaticMemberImports=false`|沿用默认|Remove|24|星号导入是组织偏好。离线不推断通配符展开结果。|
|167|[RedundantImport](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_imports.xml#L2332) · 3.0|见规则定义|沿用默认|Remove|8|识别重复、同包及 java.lang 等冗余导入。和未使用导入部分相交，剩余交已有导入整理。|
|169|[UnusedImports](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_imports.xml#L2425) · 3.0|`processJavadoc=true`|沿用默认|保留 · CS · Warning|39|保留 Javadoc 使用。星号、同名遮蔽、静态重载和方法引用需核查，禁止盲删。|
|171|[AnnotationLocation](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_annotation.xml#L19) · 6.0|`allowSamelineMultipleAnnotations=false`、`allowSamelineSingleParameterlessAnnotation=true`、`allowSamelineParameterizedAnnotation=false`|沿用默认|Remove|111|默认允许单个无参注解同行。注解位置交格式器。|
|173|[MissingDeprecated](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_annotation.xml#L706) · 5.0|`violateExecutionOnNonTightHtml=false`|沿用默认|Remove|29|核对 Deprecated 注解与 Javadoc 标签双向配对。超出本次范围。|

## 空格与换行

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|175|[EmptyForInitializerPad](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L19) · 3.4|`option=nospace`|沿用默认|Remove|3|只管 for 空初始化段前后的空格。交格式器。|
|177|[EmptyForIteratorPad](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L114) · 3.0|`option=nospace`|沿用默认|Remove|9|只管 for 空迭代段空格。交格式器。|
|179|[GenericWhitespace](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L759) · 5.0|见规则定义|沿用默认|Remove|38|泛型尖括号空格交格式器。|
|181|[MethodParamPad](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L888) · 3.4|`allowLineBreaks=false`、`option=nospace`|沿用默认|Remove|78|方法名与左括号间留白及换行交格式器。|
|183|[NoLineWrap](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L1085) · 5.8|`tokens=PACKAGE_DEF, IMPORT, STATIC_IMPORT`|`tokens=PACKAGE_DEF`|Remove|2|附件仅选 package 声明，未选 import。交格式器。|
|187|[NoWhitespaceAfter](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L1294) · 3.0|`allowLineBreaks=true`|沿用默认|Remove|156|约束指定记号之后的空白，默认允许换行。交格式器。|
|189|[NoWhitespaceBefore](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L1476) · 3.0|`allowLineBreaks=false`|沿用默认|Remove|43|约束指定记号之前的空白。交格式器。|
|191|[NoWhitespaceBeforeCaseDefaultColon](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L1690) · 8.45|见规则定义|沿用默认|Remove|13|case 和 default 冒号前空白交格式器。|
|193|[ParenPad](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L2079) · 3.0|`option=nospace`|沿用默认|Remove|480|一般圆括号内侧留白交格式器。|
|195|[TypecastParenPad](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L2720) · 3.2|`option=nospace`|沿用默认|Remove|4|强制类型转换的括号留白交格式器。|
|197|[WhitespaceAfter](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L2860) · 3.0|见规则定义|沿用默认|Remove|42|指定记号后的留白交格式器。|
|199|[OperatorWrap](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L1778) · 3.0|`option=nl`|沿用默认|Remove|40|运算符换行位置交格式器。|
|201|[SeparatorWrap](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L2376) · 5.8|`option=eol`|沿用默认|Remove|15|分隔符换行位置交格式器。|
|203|[SingleSpaceSeparator](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_whitespace.xml#L2583) · 6.19|`validateComments=false`|沿用默认|Remove|36|多空格和对齐交格式器。|

## 编码与控制流

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|205|[AvoidDoubleBraceInitialization](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L235) · 8.30|见规则定义|沿用默认|保留 · CS · Warning|13|匿名子类加实例初始化器带来额外类型和潜在外部引用。改写需保留可变性、顺序、空值与序列化行为。|
|207|[EqualsAvoidNull](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L1091) · 5.0|`ignoreEqualsIgnoreCase=false`|沿用默认|Remove|122|倾向用字面量作为 equals 或 equalsIgnoreCase 接收者，不检查空串禁用或 ==。与目标不符。|
|209|[FallThrough](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L1479) · 3.4|`checkLastCaseGroup=false`、`reliefPattern="falls?[ -]?thr(u\|ough)"`|沿用默认|保留 · CS · Warning|68|关注非空组落入下一组。识别正常终止和紧邻的约定注释，末组默认不查。|
|211|[MissingSwitchDefault](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L4221) · 3.1|见规则定义|沿用默认|Remove|4|缺省分支不等于贯穿。穷尽式分支和刻意忽略可能合理。|
|213|[IllegalCatch](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L2241) · 3.2|`illegalClassNames=Error, Exception, RuntimeException, Throwable, java.lang.Error, java.lang.Exception, java.lang.RuntimeException, java.lang.Throwable`|`illegalClassNames=NullPointerException, RuntimeException, Exception`|Remove|10|仅按 catch 中的类型名拦截。无法判断全局处理、恢复或重复记录。转交异常语义复核。|
|217|[IllegalThrows](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L2633) · 4.0|`illegalClassNames=Error, RuntimeException, Throwable, java.lang.Error, java.lang.RuntimeException, java.lang.Throwable`、`ignoredMethodNames=finalize`、`ignoreOverriddenMethods=true`|`illegalClassNames=RuntimeException, Throwable, Exception, Error`|Remove|4|只查 throws 声明，不检查 throw 的原因链。改看 PreserveStackTrace 的证据。|
|221|[InnerAssignment](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L3490) · 3.0|见规则定义|沿用默认|保留 · CS · Warning|18|能查条件及调用实参中的赋值，允许部分赋值后比较的读取循环。无需并开 PMD AssignmentInOperand。|
|223|[MagicNumber](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L3621) · 3.1|`ignoreNumbers=-1, 0, 1, 2`、`ignoreHashCodeMethod=false`、`ignoreAnnotation=false`、`ignoreFieldDeclaration=false`、`ignoreAnnotationElementDefaults=true`|`ignoreNumbers=-1, 0, 1`、`ignoreFieldDeclaration=true`、`ignoreAnnotation=true`|Remove|280|附件重新纳入数字 2，又忽略字段和注解。值的重复不能证明业务抽象相同。|
|229|[ModifiedControlVariable](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L4407) · 3.5|`skipEnhancedForLoopVariable=false`|沿用默认|调整 · CS · Warning|12|改为跳过增强 for 元素重绑定。关注常规 for 中额外推进，不能覆盖任意 while、数组下标或别名写入。|
|231|[MultipleStringLiterals](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L4557) · 3.5|`allowedDuplicates=1`、`ignoreStringsRegexp="^""$"`、`ignoreOccurrenceContext=ANNOTATION`|沿用默认|Remove|21|按单文件相同字符串计次。文本相同不能证明业务逻辑重复。|
|233|[MultipleVariableDeclarations](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L4695) · 3.4|见规则定义|沿用默认|Remove|9|单行多声明和共享类型声明是写法偏好。|
|235|[OneStatementPerLine](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L5610) · 5.3|`treatTryResourcesAsStatement=false`|沿用默认|Remove|13|每行语句数不代表控制流错误。|
|237|[ParameterAssignment](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L5937) · 3.2|见规则定义|沿用默认|Remove|12|重绑定参数可能是合法规范化。嵌入式赋值已有专项。|
|239|[RequireThis](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L6027) · 3.4|`checkFields=true`、`checkMethods=true`、`validateOnlyOverlapping=true`|`validateOnlyOverlapping=false`|Remove|185|附件扩大到非遮蔽成员，增加 this 前缀噪声。|
|243|[StringLiteralEquality](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L6703) · 3.2|见规则定义|沿用默认|调整 · PMD · Error|14|检查字面量、文本块及部分拼接。主检改用 PMD 识别两端已知 String。仅在 PMD 不可用时用原规则降级。|
|245|[UnusedLocalVariable](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_coding.xml#L7838) · 9.3|见规则定义|沿用默认|保留 · CS · Warning|60|9.3 新增。检测普通未读局部变量，不覆盖模式变量和数组元素。不可丢弃初始化副作用。|

## 类型和块

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|247|[NoCodeInFile](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_misc.xml#L1568) · 8.33|见规则定义|沿用默认|Remove|4|无代码文件可能用于包文档或保留占位。|
|249|[OuterTypeFilename](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_misc.xml#L1767) · 5.3|见规则定义|沿用默认|Remove|3|文件名与外部类型名约定。非 public 辅助类型可合理不一致。|
|251|[MissingOverride](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_annotation.xml#L880) · 5.0|`javaFiveCompatibility=false`|沿用默认|Remove|32|仅在 Javadoc 含 inheritDoc 等限定条件下检查，不能识别所有缺失的 Override。|
|253|[HideUtilityClassConstructor](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_design.xml#L425) · 3.1|见规则定义|沿用默认|Remove|2|静态入口类也可能命中。PetClinicApplication 已实测。|
|255|[InterfaceIsType](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_design.xml#L617) · 3.1|`allowMarkerInterfaces=true`|沿用默认|Remove|2|检查接口是否表示类型，默认允许标记接口。无法判断抽象是否有业务价值。|
|257|[AvoidNestedBlocks](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_blocks.xml#L19) · 3.1|`allowInSwitchCase=false`|沿用默认|Remove|8|额外作用域可缩小资源或变量寿命。交上下文判断。|
|259|[EmptyBlock](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_blocks.xml#L174) · 3.0|`option=statement`|沿用默认|Remove|48|默认 statement 模式不含 catch。Java 通用空块不在选定范围，空捕获单独负责。|
|261|[EmptyCatchBlock](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_blocks.xml#L397) · 6.4|`exceptionVariableName="^$"`、`commentFormat=".*"`|沿用默认|调整 · CS · Warning|6|首条注释第一行默认任意内容可放行。改为不让 TODO、FIXME 或纯标点充当理由。解释是否充分仍需复核。|
|263|[IllegalImport](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_imports.xml#L973) · 3.0|`illegalPkgs=sun`、`illegalClasses={}`、`regexp=false`|`regexp=true`、`illegalClasses=^java\.util\.(Vector\|HashTable), ^java\.lang\.StringBuffer`|Remove|补测|正则全串匹配。HashTable 拼写漏掉 Hashtable，且默认 sun 包仍在。移除这类 API 偏好。|

## 文本匹配

| 行 | 检查 · 自版本 | 9.3 关键默认值 | 附件覆盖 | 去向与级别 | 实测 | 判断依据 |
|---:|---|---|---|---|---:|---|
|269|[RegexpSingleline](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_regexp.xml#L1044) · 5.0|`format="$."`、`message=null`、`ignoreCase=false`、`minimum=0`、`maximum=0`、`fileExtensions=all files`|`format=System\.(out)\|(exit)\|(err)\.print(ln)?\(`|调整 · PMD · Warning|15|正则交替未分组，连 exitHandler、字符串和注释都命中。仅保留业务控制台日志意图，System.exit 超出范围。|
|274|[RegexpSingleline](https://github.com/checkstyle/checkstyle/blob/checkstyle-9.3/src/xdocs/config_regexp.xml#L1044) · 5.0|`format="$."`、`message=null`、`ignoreCase=false`、`minimum=0`、`maximum=0`、`fileExtensions=all files`|`format=(.*?)\.printStackTrace\(`|调整 · PMD · Warning|补测|文本匹配会命中注释和同名方法。改查 Throwable 的无参调用，有参重载另复核。|

## 兼容性结论

- 附件的 DTD 1.3 仅规定配置文档结构。实测所有模块与属性由 9.3 加载成功。若降到 9.2 或更早版本，至少 `UnusedLocalVariable` 不可沿用。Record 相关检查能加载，也不保证另一分析器按 Java 8 语法接受 record。
- 核查使用 [9.3 发布源码](https://repo.maven.apache.org/maven2/com/puppycrawl/tools/checkstyle/9.3/checkstyle-9.3-sources.jar)和同版本文档。9.3 的行为优先于现行网站其他版本示例。原 XML 中的中文注释仅用来核对意图。
- 任何工具未运行、解析失败或符号缺失都要单列覆盖缺口。不要把空结果解释成项目通过全部审查。
