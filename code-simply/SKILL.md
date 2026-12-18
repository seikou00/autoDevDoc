---
name: code-simply
description: Review or simplify code while preserving existing behavior. Measure complexity and duplication, check readability and maintainability, and assess test effectiveness. Use for simplification, refactoring, or a review of changes for deep nesting, mixed responsibilities, reuse, or unnecessary abstractions. Exclude formatting alone and unauthorized repository-wide refactoring.
---

# Code Simply

## Overview

Make code easier to read, understand, and maintain. Reduce complexity while preserving existing behavior.

**Can other team members understand the modified code more quickly?**

## When to use

- Functionality is already implemented, but the control flow, naming, or structure is more complex than the actual requirements warrant.
- Deep nesting, mixed responsibilities, duplicate logic, or redundant abstractions are present.
- New functionality needs to reuse existing methods, and the boundary between shared capabilities and new responsibilities needs to be determined.

Leave clear code alone. If you do not yet understand the behavior or why the code exists, investigate first or give recommendations.

## Five core principles

### 1. Strictly preserve behavior

Change how the code expresses the same behavior. Preserve inputs, outputs, error handling, boundary conditions, and execution order. Pay particular attention to public interfaces, return structures, permissions, resource cleanup, retries, and asynchronous timing.

Check these questions before making changes.

- Do the same inputs produce the same results, including null values, exceptions, and edge cases?
- Do logs, database operations, external calls, cleanup, and recovery still occur in the same order?
- Do the existing tests of public behavior pass without weaker assertions?

If you cannot confirm the behavior, narrow the change or keep the original implementation. Report suspected business logic defects separately.

### 2. Apply project standards

1. Read `AGENTS.md` and the project rules that apply to the task.
2. Study how neighboring code handles similar cases.
3. Match the project's import order, module system, function declarations, naming conventions, error handling, and level of type detail.

Reduce inconsistencies in the project. Avoid imposing personal preferences. Check whether an existing method already handles the shared work before adding a service, interface, strategy class, or common module. Keep architectural migrations outside the scope of local reuse.

### 3. Choose clarity over cleverness

Minimize the reader's cognitive load. Can a teammate explain the intent, follow the execution path, and predict the result without keeping several unrelated details in mind?

Prefer explicit control flow, names that convey business meaning, and useful intermediate steps. Avoid nested ternaries, callbacks that are difficult to follow, and excessive chaining. Keep loops when they are clearer. Do not use recursion.

Keep comments that explain why the code works this way. Remove comments that only repeat the code. Preserve explanations of historical constraints, compatibility, performance, and business intent.

### 4. Maintain balance

- Do not inline meaningful helper functions just to eliminate one function call.
- Do not combine simple functions with different responsibilities into one complex function.
- Before removing an abstraction, check whether callers depend on it for compatibility or extension. Avoid adding abstractions for speculative needs.
- Allow a small amount of duplication arising from business semantics or changes.
- Extract methods to create meaningful steps, not merely to hide nesting in multiple vaguely named small methods.
- Judge whether the whole flow takes less effort to understand, even if it takes more lines.

### 5. Limit the scope

By default, simplify only recent changes for the current task. Distinguish staged, unstaged, and relevant untracked files. Check which changes belong to the task before editing.

Read related code to understand callers and dependencies. Expand the edit scope only when asked. Preserve the user's changes. Do not automatically commit, publish, or split changes into pull requests.

## Simplification process

### Step 1. Understand before modifying

Restate the user's goal and the problem in your own words. Identify the files, call paths, and behavior in scope. If the user asks for a review, report your findings without editing the code.

Before you change or remove code, understand why it exists. Apply the principle of Chesterton's Fence.

- What does the code do?
- Who calls it? What does it call?
- Which edge cases and error paths exist?
- Which tests define the expected behavior?
- Did performance, platform constraints, or historical decisions shape the implementation?

Before removing safeguards or changing surprising logic, check `git blame`, related commits, or project documentation as needed. If you cannot explain the behavior, read more context before editing.

### Step 2. Identify simplification opportunities

#### Measure the code on the first pass

As the lead agent, read [the tool guide](references/tools.md). Run [the launcher](scripts/run.py) from the project root. Keep the review directory outside the project.

1. Start with `review start`. State the user's goal, the applicable project rules, and the relevant tests. Check the selected files against the request. For a commit range, use a clean copy of the requested revision. Check deletions against the earlier revision.
2. Read the inventory, diff, and measurements together. Check the enclosing methods, even when the diff shows only part of a branch. Follow up on missing files, parse errors, and tool failures.
3. Use the same review directory for all four assignments. The script tracks coverage. You decide which problems warrant a change and whether the proposed change preserves behavior.

#### Review each dimension

Assign a separate subagent to each dimension. Run the reviews in parallel where possible. If there are fewer slots, send the remaining assignments as slots become available. Only the lead agent edits the project.

`review start` writes one Markdown file per dimension in the review directory's `prompts/` folder. **Send the full text of each file as the subagent's prompt, including the final command.** Use the [four prompt files](references/tools.md#send-the-four-assignments) from the current review. A path or summary alone leaves the assignment incomplete.

Each reviewer runs `receive` and returns their own result. Keep the host's agent or run ID. If delegation fails, retry with the same text. Report any remaining gap. Never fill in a review on a subagent's behalf.

Review every file and method, including those below the thresholds. Trace the normal path, boundaries, and failures. Report every issue that warrants a change and every affected location. Order findings by impact without a count limit. For large reviews, work through the inventory in batches and keep all results. Ask the reviewer to finish any missing items.

| Dimension | Question | Evidence |
| --- | --- | --- |
| Complexity | Which decisions and states must the reader track at once? | Check branches, loops, nesting paths, nested exception handlers, parameters, and cyclomatic complexity. |
| Maintainability | If a rule changes, which callers and implementations must change together? | Check responsibilities, dependencies, reuse, repeated literals, constants, imports, and ownership of cleanup and retries. |
| Readability | Where does the reader have to reconstruct the intent? | Follow the deepest path as well as a typical case. Check the six aspects below, including jumps between helpers. |
| Test effectiveness | Which incorrect results could still pass the tests? | Check assertions for boundaries, errors, cleanup, and side effects. Investigate surviving and uncovered mutations. |

The same code can cause several problems. For a method with three nested `try` statements inside five control levels, verify both paths in the source. Check which failure reaches each handler, who releases each resource, and which tests would detect a missed release. Report one issue with all relevant effects if one fix addresses them.

Each reviewer reports **finding**, **no finding**, or **insufficient evidence** and states what they checked. For each finding, give the file and line, a concrete example, the impact, a proposed change, its tradeoff, and a way to verify it.

#### Review readability

Check all six aspects. Give clarity the most weight. The percentages guide attention only. Never use them to limit which findings to report. Do not assign points or calculate a readability score.

| Focus | Weight | What to check |
| --- | ---: | --- |
| Clarity | 50% | Can you explain the business rule and predict the result and side effects on the first read? |
| Naming | 15% | Do names describe the business concepts and what each function does? |
| Control flow | 15% | Can you follow the main path and see where exceptional cases exit? |
| Locality | 10% | How far must you jump to find the facts that explain one decision? |
| Consistency | 5% | Does the code follow familiar project conventions? |
| Comments | 5% | Do comments explain constraints and decisions the code cannot express? |

#### Review signals

Use these signals to decide what to inspect. Apply the project's thresholds for complexity, depth, and length. Confirm the cause before changing code.

| Signal | Assessment and action |
| --- | --- |
| Deep nesting (3 or more levels) | Consider guard clauses, early filtering, or named steps. Verify side effects and cleanup actions |
| Long functions with multiple responsibilities | Check where each business step starts and ends. Extract a step only if it helps the reader follow the whole operation. |
| Nested `try` blocks or empty handlers | Trace exceptions, retries, and resource lifetimes. Preserve deliberate recovery and cleanup order. |
| Many parameters or repeated literals | Check whether the values describe one concept, carry unrelated state, or encode independent rules. |
| Suspected unused imports, qualified names, or TODOs | Check exports, side effects, name conflicts, and project conventions before suggesting removal. |
| Nested ternaries, dense chained expressions | Replace with if/else chains, switch statements, or lookup objects, preserving the order of conditional logic |
| A growing number of boolean parameters, source checks, or mode branches | Determine whether an existing method has taken on a separate new responsibility. Do not hide the problem by replacing parameters with an options object |
| Conditional checks repeated in multiple places | Extract into well-named predicate functions (functions that return a boolean) |
| Unused code, unreachable branches, commented-out implementations | Verify dynamic calls, framework conventions, and compatibility uses before removing |

##### Naming and readability

| **Pattern** | **Signal** | **Simplification approach** |
| --- | --- | --- |
| Generic names | `data`, `result`, `temp`, `val`, `item` | Rename to describe the specific contents, such as `userProfile` or `validationErrors` |
| Abbreviated names | `usr`, `cfg`, `btn`, `evt` | Use full words unless the abbreviation is widely recognized (`id`, `url`, `api`) |
| Misleading names | A function named `get` also modifies state | Rename to reflect its actual behavior |
| Comments explaining "what" | `// Increment the counter` above `count++` | The code itself is already clear enough. Remove the comment |
| Comments explaining "why" | `// Retry because the API is unstable under high load` | These convey intent that the code cannot express. Retain them |

##### Redundant code

| **Pattern** | **Signal** | **Simplification approach** |
| --- | --- | --- |
| Duplicate logic | The same block of more than 5 lines appears in multiple places | Extract a shared function if the blocks express the same rule and should change together |
| Dead code | Unreachable branches, unused variables, commented-out code blocks | Remove (after confirming they are truly unused) |
| Unnecessary abstractions | Wrappers that add no value | Inline the wrapper and call the underlying function directly |
| Overengineered patterns | Factories of factories, a strategy pattern with only one strategy | Replace with a simple, direct implementation |

#### Verify the findings

Run `review submit` for each result with the host's agent or run ID. Check [review coverage](references/tools.md#check-review-coverage) with `review status`. Follow up on missing methods, omitted candidates, repeated occurrences, and conflicting conclusions. Return incomplete work to the assigned reviewer.

Verify numbers and locations against the source or a repeatable command. For nesting, show the control path and line numbers. Count nested `try` statements separately. If the evidence conflicts, inspect the method and rerun the check before reporting a number. Recheck other methods for the same pattern when you find an omission.

#### Decide what to change

Wait for all four reviews. Merge reports of the same issue while retaining every affected location. Keep issues that require different fixes separate. Resolve conflicting advice against the five principles. Preserve behavior, project conventions, and scope first. Then choose the version that takes less effort to understand. Explain any tradeoff that affects the decision.

Record the decision and reason for each finding. Run `review finish` before editing or delivering a review. Only `COMPLETE` establishes that every required item has a disposition. Report gaps and their effect if you cannot complete the review. Never infer that the code is correct from the review status.

If extracting a helper lowers complexity but forces the reader to open three files to understand one condition, reconsider the extraction. If a test gap leaves behavior uncertain, narrow the change or keep the original code. In review mode, go straight to [delivery](#verification-checklist-and-delivery) and skip the edit checklist.

### Step 3. Apply incrementally and verify

Organize changes into small, reviewable logical units. After each group of related changes, run checks proportionate to its risk. A full test suite is not required after every line change.

- Distinguish refactoring from feature development and bug fixes, and avoid mixing in unrelated changes. Local extractions necessary for the current task may be implemented together, with the distinction explained in the change description.
- When checks fail, distinguish newly introduced failures from pre-existing issues. Fix the relevant changes and, if necessary, revert simplifications you introduced in this round without overwriting the user's original work.

#### Verification constraints

1. Find the actual commands in project documentation, build configuration, and scripts. Do not invent generic commands.
2. Establish a baseline first when necessary to distinguish pre-existing issues. You may reuse check results that still cover the final changes. When extracting shared capabilities, pay attention to regression coverage for both existing and new call paths.
3. Passing structure and complexity checks does not establish appropriate responsibility boundaries or behavioral equivalence. Semantic review and appropriate tests are still required.
4. When the environment, dependencies, or coverage are insufficient, state which checks were not run and the impact. Do not describe "unverified" as "passed."

### Step 4. Assess the overall result

Start a new review with `review start --after` and the completed baseline directory. Include new files. Repeat the four assignments with the new prompts. Account for each earlier finding and record the tests, build, and lint results before running `review finish`. If an extraction splits a function, follow the caller and its new helpers together. Flag any results that cannot be compared.

Compare the original and final code.

- Is the simplified version easier to understand?
- Can a reader explain the intent, trace the main path, and predict the result at the boundary?
- Did you introduce a pattern that conflicts with the codebase?
- Is the diff clean and easy to review?
- Would other team members approve this change?

If the code is harder to understand or review, revise or revert your simplification and report it. Apply this rule even when line count, duplication, or cyclomatic complexity falls.

## Concrete examples

Read the relevant sections of [Language and Reuse Examples](references/examples.md) for Java / Spring Boot, TypeScript / JavaScript, Python, or React / JSX.

Use the examples to understand the decision. Check how the actual code differs before applying a change.

## Common excuses and reality

| **Excuse** | **Reality** |
| --- | --- |
| "The code works. There is no need to touch it." | Working code that is difficult to read becomes extremely difficult to fix when something goes wrong. Simplifying now saves time on every future change. |
| "Fewer lines mean simpler code." | A one-line nested ternary is no simpler than a 5-line if/else. The core of simplification is how quickly the code can be understood, not the number of lines. |
| "I'll quickly simplify this unrelated code while I'm here." | Out-of-scope simplification creates cluttered commits and changes, and introduces regression risk in code you did not intend to modify. Stay focused. |
| "The type system already makes the code self-documenting." | Types document structure, not intent. A well-named function explains *why* far better than a type signature explains *what*. |
| "This abstraction might be useful later." | Do not retain speculative abstractions. If it is not needed now, it is complexity without value. Remove it first and add it back when needed. |
| "I'll refactor while adding this feature." | Separate refactoring from feature development. Mixed changes are harder to review, roll back, and understand in the history. |

## Warning signs

- A simplification that requires modifying tests to pass (you have likely changed the code's behavior)
- Simplified code that is longer and harder to understand than the original
- Renaming variables or functions based on personal preferences rather than project standards
- Removing error handling because "it makes the code cleaner"
- Simplifying code you do not yet fully understand
- Bundling many simplifications into one large, difficult-to-review commit
- Refactoring code outside the current task's scope without being asked

## Verification checklist and delivery

Check each item after simplifying the code.

- [ ] All existing tests pass without modification
- [ ] The build succeeds with no new warnings
- [ ] Linter / formatter checks pass (no code style regressions)
- [ ] Each simplification is an incremental, reviewable change
- [ ] The diff is clean and contains only related changes
- [ ] The simplified code follows project standards (checked against `AGENTS.md` or the system constraints document)
- [ ] No error handling has been removed or weakened
- [ ] No dead code remains (unused imports, unreachable branches)
- [ ] Each reviewer received the complete generated prompt and returned a separate result
- [ ] The final `review finish` returned `COMPLETE` for the code being delivered
- [ ] The scan and all reviews account for every file and method in scope or identify the gaps
- [ ] The lead agent verified the reported measurements, source locations, and effects across dimensions
- [ ] Each of the four dimensions has a conclusion backed by evidence or a stated limitation
- [ ] Every confirmed finding and affected location appears in the report, including any work still open
- [ ] Readers can follow the business rule without extra jumps or hidden assumptions
- [ ] The tests still check the affected behavior, including relevant boundaries and error paths
- [ ] Other team members would recognize this as a net improvement

State the scope, how many files and methods you checked, and which checks remain incomplete. Distinguish issues introduced by the change from existing issues. If part of the scope remains unchecked, qualify the conclusion.

Include a short table with one row each for complexity, maintainability, readability, and test effectiveness. In a review, show each conclusion and its evidence. After edits, show what improved, stayed the same, regressed, or remains unverified. Include comparable measurements where available. Keep the four conclusions separate.

Follow the table with the complete list of confirmed findings in order of impact. Include every affected file and line, the impact, and the recommended fix. If you made edits, mark each issue as fixed or still open and explain any remaining work. If there are no findings, say so directly. Disclose any gaps in review coverage.

Briefly explain what changed, why it is clearer, what was reused, the verification actually completed, and any remaining limitations. Do not make unverified claims about coverage, performance gains, or conclusions such as "the architecture is completely correct."
