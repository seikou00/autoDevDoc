---
name: code-simply
description: Simplifies Java code for clarity. Use when refactoring code for clarity without changing behavior. Use when code works but is harder to read, maintain, or extend than it should be. Use when reviewing code that has accumulated unnecessary complexity. Use when asked to simplify, clean up, or reduce the nesting of a function or module that already works, even when the code is pasted inline and nothing else needs to change.
---

# Code Simplification

> Inspired by the [Claude Code Simplifier plugin](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/code-simplifier/agents/code-simplifier.md). Adapted here as a model-agnostic, process-driven skill for any AI coding agent.

## Overview

Simplify code by reducing complexity while preserving exact behavior. The goal is not fewer lines — it's code that is easier to read, understand, modify, and debug. Every simplification must pass a simple test: "Would a new team member understand this faster than the original?"

## When to Use

- After a feature is working and tests pass, but the implementation feels heavier than it needs to be
- During code review when readability or complexity issues are flagged
- When you encounter deeply nested logic, long functions, or unclear names
- When refactoring code written under time pressure
- When consolidating related logic scattered across files
- After merging changes that introduced duplication or inconsistency

**When NOT to use:**

- Code is already clean and readable — don't simplify for the sake of it
- You don't understand what the code does yet — comprehend before you simplify
- The code is performance-critical and the "simpler" version would be measurably slower
- You're about to rewrite the module entirely — simplifying throwaway code wastes effort

## The Five Principles

### 1. Preserve Behavior Exactly

Don't change what the code does — only how it expresses it. All inputs, outputs, side effects, error behavior, and edge cases must remain identical. If you're not sure a simplification preserves behavior, don't make it.

```
ASK BEFORE EVERY CHANGE:
→ Does this produce the same output for every input?
→ Does this maintain the same error behavior?
→ Does this preserve the same side effects and ordering?
→ Do all existing tests still pass without modification?
```

### 2. Follow Project Conventions

Simplification means making code more consistent with the codebase, not imposing external preferences. Before simplifying:

```
1. Read CLAUDE.md / project conventions
2. Study how neighboring code handles similar patterns
3. Match the project's style for:
   - Package declarations and import ordering
   - Method declaration style
   - Naming conventions
   - Error handling patterns
   - Use of generics and type inference
```

Simplification that breaks project consistency is not simplification — it's churn.

### 3. Prefer Clarity Over Cleverness

Explicit code is better than compact code when the compact version requires a mental pause to parse.

```java
// UNCLEAR: Dense ternary chain
private String getStatusLabel(Item item) {
    return item.isNew() ? "New" : item.isUpdated() ? "Updated" : item.isArchived() ? "Archived" : "Active";
}

// CLEAR: Readable mapping
private String getStatusLabel(Item item) {
    if (item.isNew()) return "New";
    if (item.isUpdated()) return "Updated";
    if (item.isArchived()) return "Archived";
    return "Active";
}
```

```java
// UNCLEAR: Repeated lookups inside a conditional
private Map<String, Integer> countItems(List<Item> items) {
    Map<String, Integer> result = new HashMap<>();
    for (Item item : items) {
        String id = item.getId();
        result.put(id, result.containsKey(id) ? result.get(id) + 1 : 1);
    }
    return result;
}

// CLEAR: Named intermediate step
private Map<String, Integer> countItems(List<Item> items) {
    Map<String, Integer> countById = new HashMap<>();
    for (Item item : items) {
        String id = item.getId();
        int previousCount = countById.getOrDefault(id, 0);
        countById.put(id, previousCount + 1);
    }
    return countById;
}
```

### 4. Maintain Balance

Simplification has a failure mode: over-simplification. Watch for these traps:

- **Inlining too aggressively** — removing a helper that gave a concept a name makes the call site harder to read
- **Combining unrelated logic** — two simple functions merged into one complex function is not simpler
- **Removing "unnecessary" abstraction** — some abstractions exist for extensibility or testability, not complexity
- **Optimizing for line count** — fewer lines is not the goal; easier comprehension is

### 5. Scope to What Changed

Default to simplifying recently modified code. Avoid drive-by refactors of unrelated code unless explicitly asked to broaden scope. Unscoped simplification creates noise in diffs and risks unintended regressions.

## The Simplification Process

### Step 1: Understand Before Touching (Chesterton's Fence)

Before changing or removing anything, understand why it exists. This is Chesterton's Fence: if you see a fence across a road and don't understand why it's there, don't tear it down. First understand the reason, then decide if the reason still applies.

```
BEFORE SIMPLIFYING, ANSWER:
- What is this code's responsibility?
- What calls it? What does it call?
- What are the edge cases and error paths?
- Are there tests that define the expected behavior?
- Why might it have been written this way? (Performance? Platform constraint? Historical reason?)
- Check git blame: what was the original context for this code?
```

If you can't answer these, you're not ready to simplify. Read more context first.

### Step 2: Identify Simplification Opportunities

Scan for these patterns — each one is a concrete signal, not a vague smell:

**Structural complexity:**

| Pattern | Signal | Simplification |
|---------|--------|----------------|
| Deep nesting (3+ levels) | Hard to follow control flow | Extract conditions into guard clauses or helper functions |
| Long functions (50+ lines) | Multiple responsibilities | Split into focused functions with descriptive names |
| Nested ternaries | Requires mental stack to parse | Replace with if/else chains, switch, or lookup maps |
| Boolean parameter flags | `doThing(true, false, true)` | Replace with options objects or separate functions |
| Repeated conditionals | Same `if` check in multiple places | Extract to a well-named predicate function |

**Naming and readability:**

| Pattern | Signal | Simplification |
|---------|--------|----------------|
| Generic names | `data`, `result`, `temp`, `val`, `item` | Rename to describe the content: `userProfile`, `validationErrors` |
| Abbreviated names | `usr`, `cfg`, `btn`, `evt` | Use full words unless the abbreviation is universal (`id`, `url`, `api`) |
| Misleading names | Function named `get` that also mutates state | Rename to reflect actual behavior |
| Comments explaining "what" | `// increment counter` above `count++` | Delete the comment — the code is clear enough |
| Comments explaining "why" | `// Retry because the API is flaky under load` | Keep these — they carry intent the code can't express |

**Redundancy:**

| Pattern | Signal | Simplification |
|---------|--------|----------------|
| Duplicated logic | Same 5+ lines in multiple places | Extract to a shared function |
| Dead code | Unreachable branches, unused variables, commented-out blocks | Remove (after confirming it's truly dead) |
| Unnecessary abstractions | Wrapper that adds no value | Inline the wrapper, call the underlying function directly |
| Over-engineered patterns | Factory-for-a-factory, strategy-with-one-strategy | Replace with the simple direct approach |
| Redundant casts | Casting an expression to its existing Java type | Remove the cast if overload resolution and runtime behavior stay the same |

### Step 3: Apply Changes Incrementally

Make one simplification at a time. Run tests after each change. **Submit refactoring changes separately from feature or bug fix changes.** A PR that refactors and adds a feature is two PRs — split them.

```
FOR EACH SIMPLIFICATION:
1. Make the change
2. Run the test suite
3. If tests pass → commit (or continue to next simplification)
4. If tests fail → revert and reconsider
```

Avoid batching multiple simplifications into a single untested change. If something breaks, you need to know which simplification caused it.

**The Rule of 500:** If a refactoring would touch more than 500 lines, invest in automation (codemods, sed scripts, AST transforms) rather than making the changes by hand. Manual edits at that scale are error-prone and exhausting to review.

### Step 4: Verify the Result

After all simplifications, step back and evaluate the whole:

```
COMPARE BEFORE AND AFTER:
- Is the simplified version genuinely easier to understand?
- Did you introduce any new patterns inconsistent with the codebase?
- Is the diff clean and reviewable?
- Would a teammate approve this change?
```

If the "simplified" version is harder to understand or review, revert. Not every simplification attempt succeeds.

## Language-Specific Guidance

### Java Methods and Expressions

```java
// SIMPLIFY: Unnecessary local variable around an asynchronous result
// Before
private CompletableFuture<User> getUser(String id) {
    CompletableFuture<User> user = userService.findById(id);
    return user;
}
// After
private CompletableFuture<User> getUser(String id) {
    return userService.findById(id);
}

// SIMPLIFY: Verbose conditional assignment
// Before
private String displayName(User user) {
    String nickname = user.getNickname();
    String name;
    if (nickname == null || nickname.isEmpty()) {
        name = user.getFullName();
    } else {
        name = nickname;
    }
    return name;
}
// After
private String displayName(User user) {
    String nickname = user.getNickname();
    return nickname == null || nickname.isEmpty() ? user.getFullName() : nickname;
}

// SIMPLIFY: Manual list building
// Before
private List<User> activeUsers(List<User> users) {
    List<User> activeUsers = new ArrayList<>();
    for (User user : users) {
        if (user.isActive()) {
            activeUsers.add(user);
        }
    }
    return activeUsers;
}
// After
private List<User> activeUsers(List<User> users) {
    return users.stream()
            .filter(User::isActive)
            .collect(Collectors.toCollection(ArrayList::new));
}

// SIMPLIFY: Redundant boolean return
// Before
private boolean isValid(String input) {
    if (input.length() > 0 && input.length() < 100) {
        return true;
    }
    return false;
}
// After
private boolean isValid(String input) {
    return input.length() > 0 && input.length() < 100;
}
```

### Java Maps and Guard Clauses

```java
// SIMPLIFY: Verbose map building
// Before
private Map<String, String> namesById(List<Item> items) {
    Map<String, String> names = new LinkedHashMap<>();
    for (Item item : items) {
        String id = item.getId();
        String name = item.getName();
        if (names.containsKey(id)) {
            names.replace(id, name);
        } else {
            names.put(id, name);
        }
    }
    return names;
}
// After
private Map<String, String> namesById(List<Item> items) {
    Map<String, String> names = new LinkedHashMap<>();
    for (Item item : items) {
        names.put(item.getId(), item.getName());
    }
    return names;
}

// SIMPLIFY: Nested conditionals with early return
// Before
private Result process(Data data) {
    if (data != null) {
        if (data.isValid()) {
            if (data.hasPermission()) {
                return doWork(data);
            } else {
                throw new SecurityException("No permission");
            }
        } else {
            throw new IllegalArgumentException("Invalid data");
        }
    } else {
        throw new NullPointerException("Data is null");
    }
}
// After
private Result process(Data data) {
    if (data == null) {
        throw new NullPointerException("Data is null");
    }
    if (!data.isValid()) {
        throw new IllegalArgumentException("Invalid data");
    }
    if (!data.hasPermission()) {
        throw new SecurityException("No permission");
    }
    return doWork(data);
}
```

### Java Business Logic

```java
// SIMPLIFY: Duplicate calls that differ only in the delivery method
// Before
private Money shippingFee(Order order) {
    if (order.isExpress()) {
        return rates.quote(order, Delivery.EXPRESS);
    } else {
        return rates.quote(order, Delivery.STANDARD);
    }
}
// After
private Money shippingFee(Order order) {
    Delivery delivery = order.isExpress() ? Delivery.EXPRESS : Delivery.STANDARD;
    return rates.quote(order, delivery);
}

// SIMPLIFY: Passing the same order details through several service layers
// Consider whether a parameter object would clarify which values belong together.
// This is a judgment call — flag it, don't auto-refactor.
```

## Common Rationalizations

| Rationalization | Reality |
|---|---|
| "It's working, no need to touch it" | Working code that's hard to read will be hard to fix when it breaks. Simplifying now saves time on every future change. |
| "Fewer lines is always simpler" | A 1-line nested ternary is not simpler than a 5-line if/else. Simplicity is about comprehension speed, not line count. |
| "I'll just quickly simplify this unrelated code too" | Unscoped simplification creates noisy diffs and risks regressions in code you didn't intend to change. Stay focused. |
| "The types make it self-documenting" | Types document structure, not intent. A well-named function explains *why* better than a type signature explains *what*. |
| "This abstraction might be useful later" | Don't preserve speculative abstractions. If it's not used now, it's complexity without value. Remove it and re-add when needed. |
| "The original author must have had a reason" | Maybe. Check git blame — apply Chesterton's Fence. But accumulated complexity often has no reason; it's just the residue of iteration under pressure. |
| "I'll refactor while adding this feature" | Separate refactoring from feature work. Mixed changes are harder to review, revert, and understand in history. |

## Red Flags

- Simplification that requires modifying tests to pass (you likely changed behavior)
- "Simplified" code that is longer and harder to follow than the original
- Renaming things to match your preferences rather than project conventions
- Removing error handling because "it makes the code cleaner"
- Simplifying code you don't fully understand
- Batching many simplifications into one large, hard-to-review commit
- Refactoring code outside the scope of the current task without being asked

## Verification

After completing a simplification pass:

- [ ] All existing tests pass without modification
- [ ] Build succeeds with no new warnings
- [ ] Linter/formatter passes (no style regressions)
- [ ] Each simplification is a reviewable, incremental change
- [ ] The diff is clean — no unrelated changes mixed in
- [ ] Simplified code follows project conventions (checked against CLAUDE.md or equivalent)
- [ ] No error handling was removed or weakened
- [ ] No dead code was left behind (unused imports, unreachable branches)
- [ ] A teammate or review agent would approve the change as a net improvement

## Report Directly

Report in the user's language. Start with the scope and revision, or identify the supplied snippet. For a review, leave the code unchanged and label the revised code as a proposal. For an applied change, compare the saved original with the actual result, excluding unrelated edits.

### [Severity] Name the concrete problem

For each finding, use the following order. Show the original and revised code in separate fenced `java` blocks so the reader can compare them directly.

1. **Location** — Give the file path, method or declaration, and line range. For a snippet, use its line numbers.
2. **Original code** — Quote the smallest relevant block verbatim. For duplication, show both sites.
3. **Why it matters** — Explain the problem and its effect on the reader or execution path. Distinguish observed behavior from inferred risk.
4. **Revised code** — Show the corresponding block in full. If you cannot establish equivalence, leave the original in place and explain what needs confirmation.
5. **Benefit** — Explain what became easier to read, change, or verify.
6. **Behavior and trade-offs** — State which boundaries, exceptions, side effects, and evaluation order matter here. Explain when keeping the original would be preferable.

### Finish the Report

Summarize unresolved issues and the checks actually run, including failures and skipped checks. If there are no findings, say so without inventing a change.
