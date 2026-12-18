# Language and reuse examples

Verify each example in the actual calling context. The examples assume ordinary data fields. Getters, dynamic proxies, and expressions with side effects need separate checks.

## Java / Spring Boot

### 1. Use guard clauses to show the main path

Before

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

After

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

Check missing orders, invalid orders, denied access, and success. Preserve error types, messages, validation order, and the number of calls to `execute`. An early return can skip an audit or cleanup after the original branch.

### 2. Keep a clear loop

Before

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

After

```java
List<String> activeUserIds = new ArrayList<>();
for (User user : users) {
    if (user == null || !user.isActive()) {
        continue;
    }
    activeUserIds.add(user.getId());
}
```

Preserve iteration order, duplicate IDs, possible null IDs, list mutability, and call order. A stream is optional. Before you change how the code builds the collection, check the Java version, mutability, and null handling.

### 3. Reuse a private method within its class

A single entry point already validates the name.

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

When a second creation path in the same class has the same name contract, reuse `normalizeName`. Keep it private. Decide where parsing, error aggregation, and batch state belong. Keep those responsibilities out of `normalizeName` and the original `create`.

Adding a path changes functionality. Test it separately from the regression checks for the original entry point.

### 4. Reuse an existing operation in a separate workflow

Suppose other modules can call `orderService.create`. The import creates one order at a time and stops at the first failure. The existing permissions, transactions, and error handling match those requirements.

```java
// Put this method in the project's import module.
public List<OrderId> importOrders(List<ImportRow> rows) {
    List<OrderId> orderIds = new ArrayList<>();
    for (ImportRow row : rows) {
        CreateOrderCommand command = toCreateCommand(row);
        orderIds.add(orderService.create(command));
    }
    return orderIds;
}
```

Preserve the contract of `create`. Avoid a `fromImport` flag for file parsing or batch state. The example makes no guarantees about atomic batches, idempotency, or recovery per row. Check the actual requirements.

In Spring, preserve `@Transactional`, bean call paths, and proxy calls. A call within the same class can bypass the proxy. Check how the project manages transactions before moving a transactional method.

## TypeScript / JavaScript

### 1. Replace nested ternaries with explicit branches

```typescript
// Before
const label = item.isNew ? 'New'
  : item.isUpdated ? 'Updated'
  : item.isArchived ? 'Archived' : 'Active';

// After. Preserve condition priority.
function getStatusLabel(item: Item): string {
  if (item.isNew) return 'New';
  if (item.isUpdated) return 'Updated';
  if (item.isArchived) return 'Archived';
  return 'Active';
}
const label = getStatusLabel(item);
```

### 2. Split a dense accumulator and preserve the container contract

Assume `items` is a dense array and each `id` is a string field.

```typescript
// Before
const countById = items.reduce((counts, item) =>
  counts.set(item.id, (counts.get(item.id) ?? 0) + 1),
  new Map<string, number>());

// After
const countById = new Map<string, number>();
for (const item of items) {
  const previousCount = countById.get(item.id) ?? 0;
  countById.set(item.id, previousCount + 1);
}
```

Both versions return a `Map` and preserve the order in which keys first appear. Changing an object or a `{ count: number }` result to a `Map` changes the contract.

### 3. Simplify conditional assignments and Boolean returns

```typescript
// Before
let displayName: string;
if (user.nickname) {
  displayName = user.nickname;
} else {
  displayName = user.fullName;
}

// After. Keep the same truthiness check.
const displayName = user.nickname || user.fullName;

// Before
function isValid(input: string): boolean {
  if (input.length > 0 && input.length < 100) return true;
  return false;
}

// After
function isValid(input: string): boolean {
  return input.length > 0 && input.length < 100;
}
```

Replacing `||` with `??` changes how the code treats empty strings. Before removing `async` or `await`, check synchronous errors, promises, exception handlers, cleanup, and caller expectations.

### 4. Filter an array

```typescript
// Before
const activeUsers: User[] = [];
for (const user of users) {
  if (user.isActive) activeUsers.push(user);
}

// After
const activeUsers = users.filter((user) => user.isActive);
```

Use this change for dense arrays and property reads without side effects. Check sparse arrays, mutation during iteration, and custom collections separately.

## Python

### 1. Build a dictionary

```python
# Before
result = {}
for item in items:
    result[item.id] = item.name

# After
result = {item.id: item.name for item in items}
```

Use this change for plain data fields when no one observes the intermediate dictionary. Keep a loop if it contains complex branches or side effects.

### 2. Flatten validation with early returns

```python
# Before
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

# After
def process(data):
    if data is None:
        raise TypeError("Data is None")
    if not data.is_valid():
        raise ValueError("Invalid data")
    if not data.has_permission():
        raise PermissionError("No permission")
    return do_work(data)
```

Preserve validation order, exception types, and messages. Check that the new returns do not skip later actions.

## React / JSX

```tsx
// Before
function UserBadge({ user }: Props) {
  if (user.isAdmin) {
    return <Badge variant="admin">Admin</Badge>;
  } else {
    return <Badge variant="default">User</Badge>;
  }
}

// After
function UserBadge({ user }: Props) {
  const variant = user.isAdmin ? 'admin' : 'default';
  const label = user.isAdmin ? 'Admin' : 'User';
  return <Badge variant={variant}>{label}</Badge>;
}
```

Sharing a more complex JSX structure can help. For a short example like this one, keeping both branches is also reasonable.

Passing props through several levels warrants review. Context or component composition can change state ownership and rendering behavior. Explain those tradeoffs before changing the design.
