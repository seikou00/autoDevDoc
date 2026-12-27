---
name: code-simply
description: Review or simplify code while preserving behavior. Use for refactoring, deep nesting, duplication, unclear responsibilities, or regression risk, including projects without tests. Exclude formatting alone.
---

# Code Simply

Make the business rule easier to follow from entry to outcome. Leave clear code alone. For a review request, report findings without editing the project.

## Offline Java environment

Use the [bundled launcher](references/diagnostics.md#setup) with JDK 8. The small Windows ZIP includes parsers for **64-bit CPython 3.10** (including 3.10.6) and **32-bit CPython 3.12**. The embedded ZIP uses its own `runtime\python.exe`.

Run `scripts/run.py doctor` before the first scan and check its exit code. Never run pip, create a virtual environment, download dependencies or change system settings to fix an offline review. If a parser cannot load, use an already available compatible interpreter or embedded package. Otherwise report the diagnostic and stop. Only run Maven checks with a locally available distribution and cached dependencies.

## Five core principles

1. **Preserve behavior.** Keep contracts, boundary values, exceptions, permissions, side effects, call order, cleanup, retries and timing intact. Never weaken assertions. Report suspected defects separately.
2. **Follow project standards.** Read applicable `AGENTS.md` files and neighboring code. Match conventions and check existing implementations before adding abstractions.
3. **Prefer clarity.** Use direct control flow, domain names and comments explaining constraints. Keep clear loops. Do not use recursion.
4. **Balance reuse and locality.** Keep meaningful helpers and separate responsibilities. Share logic when callers should change together. Check compatibility before removing abstractions.
5. **Limit scope.** Default to recent task changes. Preserve user edits. Expand scope, commit, publish or open pull requests only when asked.

## Simplification process

When the host or user provides a [knowledge snapshot](references/tools.md#project-constraints), use it at review start. Keep knowledge out of shared prompts. Dispatch every returned `constraint_compliance*` assignment with a fresh context and distinct host ID, including after edits. Report any inherited context, missing knowledge, exact rule citations, confirmed violations and gaps separately. If no snapshot is available, state that the additional check did not run. Do not claim compliance from task completion.

1. **Establish the baseline.** Restate the goal. Identify relevant staged, unstaged and untracked changes. Trace callers and contracts. Check history before removing safeguards you cannot explain. For Maven Java, run [Spotless check](references/tools.md#spotless-for-maven-java) with the review scope before scanning. Use [the command guide](references/tools.md) to run `review start` from the project root. Reconcile the diff, selected files, method ranges, measurements and detected tests with the request. Check deleted code against the earlier revision.
2. **Delegate independently.** Run
   [`review dispatch`](references/tools.md#send-the-assignments)
   for each role. Dispatch validates the assignment and produces
   a ready-to-send message.

   Immediately forward each message unchanged to a separate
   subagent. Run all assigned reviews in parallel as slots allow. Keep the
   host IDs. No additional inspection or preparation is needed
   between dispatch and delegation.

   Each reviewer independently verifies the hash, reads the
   complete assignment, runs `receive` and returns its own result.
   Never perform these steps on a reviewer's behalf.

   Retry delivery failures with the same message. Use `--mode full`
   only when the reviewer cannot read the prompt file. Stop on
   integrity errors. Only the lead edits the project.

3. **Decide.** Submit each result by path. Read `review status --brief` for all findings and gaps. Use [targeted evidence](references/tools.md#check-review-coverage) to verify risks, resolve conflicts and support conclusions. Return omissions to the assigned reviewer. After all assigned reviews, check findings against source and reproducible checks. Record each decision and reason. Run `review finish` before editing or delivering a review. If incomplete, report gaps and their impact. For review only, go to [delivery](#delivery).
4. **Simplify incrementally.** Separate refactoring from fixes and features. After authorized Maven Java edits, run [Spotless apply](references/tools.md#spotless-for-maven-java) with the original scope and edited files. Inspect the full diff and preserve unrelated work. Run relevant project tests, builds, type checks and lint. Compare failures with the baseline. Fix or revert only your own regressions and reverify affected changes. Without tests, compare normal, boundary and failure paths and document manual cases. Never add test frameworks or change build settings for a score.
5. **Review the final diff.** Run `review start --after` against the completed baseline in a fresh directory. Include new files and follow extracted helpers with callers. Repeat all assigned reviews and decisions with fresh prompts. Reconcile prior findings and record verification before `review finish`. Revise changes that make the whole flow harder to follow, even if metrics improve.

## Decision rules

- Prefer behavior, project conventions and scope over metric improvements. If behavior is uncertain, narrow the change or keep the original. Leave unresolved high-risk changes as recommendations.
- Verify each reported number, location and effect. Recheck similar sites when evidence conflicts. Merge findings only when one fix addresses them, retaining every affected location.
- Use [language examples](references/examples.md) when a specific reuse or language choice is unclear. Consult [diagnostics](references/diagnostics.md) for tool failures, missing evidence or measurement details.
- Only `COMPLETE` from `review finish` establishes review completeness. Report runtime verification separately. A static review cannot establish that tests passed.

## Delivery

Use the core review profile by default. Verify each candidate against the changed behavior and project conventions. Merge evidence for the same fix across tools and roles. Classify findings as Error, Warning or Review. Omit removed rules and formatting preferences. Check web_checks for skipped plugins and report any missing coverage.

Report Spotless scope, skips, failures and cleanup separately from project lint. State the scope, file and method counts, gaps and their effect. Give one table row each for complexity, maintainability, readability, and behavior preservation and regression risk. Include evidence or limitations. After edits, compare results and flag incomparable measurements.

List all confirmed findings by impact with file and line, consequence, recommended fix and verification. Separate existing issues from regressions. Mark fixes and remaining work, or say when there are no findings. Explain important tradeoffs and reuse. Distinguish executed checks from proposed manual cases by module. Leave unavailable scores unreported or mark them N/A.
