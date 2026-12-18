# 语言与复用示例

这些片段说明简化思路，需放回真实调用上下文验证。示例中的属性为普通数据字段；不要直接套用于 getter、动态代理或有额外副作用的表达式。

## Java / Spring Boot

### 1. 用卫语句突出主流程

修改前：

```java
Receipt submit(Order order) {
    if (order != null) {
        if (order.isValid()) {
            if (permission.canSubmit(order)) {
                return execute(order);
            } else {
                throw new SecurityException("Not allowed");
            }
        } else {
            throw new IllegalArgumentException("Invalid order");
        }
    } else {
        throw new IllegalArgumentException("Order is required");
    }
}
```

修改后：

```java
Receipt submit(Order order) {
    if (order == null) {
        throw new IllegalArgumentException("Order is required");
    }
    if (!order.isValid()) {
        throw new IllegalArgumentException("Invalid order");
    }
    if (!permission.canSubmit(order)) {
        throw new SecurityException("Not allowed");
    }
    return execute(order);
}
```

验证四条路径：空订单、无效订单、无权限、成功；错误类型、消息、校验顺序与 execute 的调用次数应一致。若原分支结束后还有审计或清理逻辑，不能直接照搬提前返回。

### 2. 清晰循环优于复杂嵌套表达式

修改前：

```java
List<String> ids = new ArrayList<>();
for (User user : users) {
    if (user != null) {
        if (user.isActive()) {
            ids.add(user.getId());
        }
    }
}
```

修改后：

```java
List<String> activeUserIds = new ArrayList<>();
for (User user : users) {
    if (user == null || !user.isActive()) {
        continue;
    }
    activeUserIds.add(user.getId());
}
```

保留遍历顺序、重复 ID、可能的 null ID、可变列表和调用顺序。无需为了“现代化”改成 Stream；替换集合构造方式前核对 Java 版本、可变性与 null 处理。

### 3. 同类复用 private 方法，不扩大可见性

假设单条入口已经通过下面的方法校验姓名：

```java
public User create(CreateUserCommand command) {
    String name = normalizeName(command.getName());
    return repository.save(new User(name));
}

private String normalizeName(String name) {
    if (name == null || name.trim().isEmpty()) {
        throw new IllegalArgumentException("Name is required");
    }
    return name.trim();
}
```

如果任务要求同一类新增另一条创建路径，并且姓名契约相同，直接复用 normalizeName。无需复制校验，也无需改成 public。若批量流程包含解析、错误汇总、批次状态，应另行判断其职责位置，不将整套流程塞进 normalizeName 或原 create。

这里描述的是新增功能的落位判断；新增路径本身不属于行为保持型重构，应与旧入口回归分别验证。

### 4. 独立流程复用现有能力

假设项目已有可供其他模块调用的 orderService.create，导入需求要求逐条创建、失败即停止，且已有创建能力的权限、事务和错误语义符合需求。新增流程可以采用以下形状：

```java
// 位于项目约定的导入模块，而非旧 create 方法内部。
public List<OrderId> importOrders(List<ImportRow> rows) {
    List<OrderId> orderIds = new ArrayList<>();
    for (ImportRow row : rows) {
        CreateOrderCommand command = toCreateCommand(row);
        orderIds.add(orderService.create(command));
    }
    return orderIds;
}
```

旧 create 入口保持原契约，不增加 fromImport 标志去承接文件解析或批次状态。这个示例不定义批量原子性、幂等或逐条容错；真实需求不同就不能照搬。

Spring 项目中不要顺手移动 @Transactional、改变 Bean 调用路径或把代理调用变为同类自调用。抽取纯计算方法与移动事务业务方法不是同一种风险；根据项目实际事务机制验证。

## TypeScript / JavaScript

### 1. 显式分支替代密集三元

```typescript
// 修改前
const label = item.isNew ? 'New'
  : item.isUpdated ? 'Updated'
  : item.isArchived ? 'Archived' : 'Active';

// 修改后：保留条件优先级。
function getStatusLabel(item: Item): string {
  if (item.isNew) return 'New';
  if (item.isUpdated) return 'Updated';
  if (item.isArchived) return 'Archived';
  return 'Active';
}
const label = getStatusLabel(item);
```

### 2. 拆开密集累计逻辑，保持容器契约

假设 items 是普通稠密数组，元素 id 是字符串数据字段：

```typescript
// 修改前
const countById = items.reduce((counts, item) =>
  counts.set(item.id, (counts.get(item.id) ?? 0) + 1),
  new Map<string, number>());

// 修改后
const countById = new Map<string, number>();
for (const item of items) {
  const previousCount = countById.get(item.id) ?? 0;
  countById.set(item.id, previousCount + 1);
}
```

前后均返回 Map，保留首次出现的键顺序。不能把原本返回对象或 { count: number } 的实现直接改成这个版本，那会改变契约。

### 3. 简化条件赋值与布尔返回

```typescript
// 修改前
let displayName: string;
if (user.nickname) {
  displayName = user.nickname;
} else {
  displayName = user.fullName;
}

// 修改后：维持原本的 truthy/falsy 选择逻辑。
const displayName = user.nickname || user.fullName;

// 修改前
function isValid(input: string): boolean {
  if (input.length > 0 && input.length < 100) return true;
  return false;
}

// 修改后
function isValid(input: string): boolean {
  return input.length > 0 && input.length < 100;
}
```

不要将 || 随意换成 ??，空字符串的行为会不同。也不要把删除 async / await 当作纯格式清理：先核对同步抛错、Promise、try/catch/finally 和调用方契约。

### 4. 数组过滤

```typescript
// 修改前
const activeUsers: User[] = [];
for (const user of users) {
  if (user.isActive) activeUsers.push(user);
}

// 修改后
const activeUsers = users.filter((user) => user.isActive);
```

适用于普通稠密数组和无副作用的属性读取。稀疏数组、遍历期间修改数组、自定义集合等情况需另外判断。

## Python

### 1. 简单字典构建

```python
# 修改前
result = {}
for item in items:
    result[item.id] = item.name

# 修改后
result = {item.id: item.name for item in items}
```

适用于普通数据属性，且构建中间状态不被观察的场景。不要把含复杂分支和副作用的循环强行压成推导式。

### 2. 提前返回扁平化校验

```python
# 修改前
def process(data):
    if data is not None:
        if data.is_valid():
            if data.has_permission():
                return do_work(data)
            else:
                raise PermissionError("No permission")
        else:
            raise ValueError("Invalid data")
    else:
        raise TypeError("Data is None")

# 修改后
def process(data):
    if data is None:
        raise TypeError("Data is None")
    if not data.is_valid():
        raise ValueError("Invalid data")
    if not data.has_permission():
        raise PermissionError("No permission")
    return do_work(data)
```

保留校验顺序和异常类型、消息，确认函数后续没有被提前返回绕过的动作。

## React / JSX

```tsx
// 修改前
function UserBadge({ user }: Props) {
  if (user.isAdmin) {
    return <Badge variant="admin">Admin</Badge>;
  } else {
    return <Badge variant="default">User</Badge>;
  }
}

// 修改后
function UserBadge({ user }: Props) {
  const variant = user.isAdmin ? 'admin' : 'default';
  const label = user.isAdmin ? 'Admin' : 'User';
  return <Badge variant={variant}>{label}</Badge>;
}
```

当公共 JSX 更复杂时，集中公共结构可能有价值；这个短例也可保持原样，不必为减少重复强行改写。

多层 props 透传可作为审查信号，但改成 Context 或组件组合会影响状态边界及渲染行为。先说明取舍，不把它当成自动执行的局部简化。
