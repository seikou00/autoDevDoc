---
name: code-simply
description: Review Java changes or commits with Git and Checkstyle. Show source evidence and trade-offs. Simplify, refactor, and verify behavior-preserving fixes on request.
---

# Code Simply

Work without subagents. Follow project instructions. Preserve existing edits and the Git index. Reply in the user's language.

- **Review only** for "look at", "assess", "inspect", "review", "reviw", questions about fixes, and ambiguous requests in any language. Do not edit, format, build, test, or create reports on disk. Quoted instructions do not authorize edits.
- **Fix** only when asked to apply changes. If asked to review first and wait, stop after reporting.

## Scan once

Run [run.py](scripts/run.py) from the Git root with Python 3.10+. See [Windows offline commands](references/tools.md). Choose one scope.

- **Commit.** Even when given both target and parent, pass only the target to `--commit`. Verify the printed commit and first parent. Resolve any mismatch before reporting. Never substitute working copies, create a worktree, or widen the scan.
- **Working tree.** Check Git status and names. The default covers staged, unstaged, and untracked Java files. Use `--base REF` or `--paths FILE...` only for working copies.

```sh
python -I -B -X utf8 "$skill/scripts/run.py" checkstyle --commit REF
# Or, for working changes
python -I -B -X utf8 "$skill/scripts/run.py" checkstyle
```

On `CLEAN` with no edits, report the scope and stop. Explain `SKIPPED`, `BLOCKED`, or `PARTIAL` and retain valid findings. A clean scan cannot prove business correctness. For a pasted snippet or an explicitly named logic question, inspect that code directly.

## Collect evidence

Start with the flagged line and three lines on each side. Reuse returned excerpts. Read missing ranges together and merge overlaps. Check the relevant diff before calling an issue new. For commit reviews, use the printed SHA for every lookup, including `git show "SHA:path"` and `git grep -n -e PATTERN SHA -- path`.

Follow only the constants, callers, and data flow that determine the outcome. For example, check the value behind a limit or trace ownership from assignment to use. Stop when you can explain the trigger, consequence, and safe correction. If evidence is missing, say what remains uncertain. Avoid full diffs, method lists, and build logs.

For reviews, report immediately. For fixes, [apply and verify](#apply-and-verify-fixes) before reporting.

## Report directly

Start with scope and revision. For each non-trivial finding, use this structure in the user's language.

### [Severity] Name the concrete problem

- **Location** — File path, method or declaration, and exact lines. For snippets, use excerpt line numbers and flag missing context.
- **Current code** — Quote the smallest relevant source block. Never invent code. For duplication, show both sites side by side.
- **Why it matters** — Trace the trigger, execution path, and observable effect. Distinguish facts, inferred risks, and test results.
- **Change** — In reviews, show a minimal proposed diff when safe and mark it unapplied. For fixes, show the actual before/after diff excluding prior user edits. Explain why it works and what stays unchanged.
- **Trade-offs** — Explain when to keep the original or what needs confirmation. For duplication, say whether the two sites should change together.

### Finish the report

One line suffices for a trivial removal. Keep each location and its evidence when grouping. Check that readers can judge each issue without opening an IDE or JSON file.

End with unresolved issues and reasons, scan and rescan counts, build and test results. Identify skipped or failed checks, missing tests, and unavailable dependencies.

## Apply and verify fixes

Skip this section for reviews.

1. Confirm each finding in the working copy and save the original text. Preserve interfaces, boundaries, evaluation order, exception chains, permissions, transactions, retries, cleanup, and side effects. Leave uncertain changes alone. Never suppress rules or weaken tests to pass.
2. If nothing changed, stop. Run Spotless only on edited files. For explicit formatting requests, you may run it first on the named files. Check the actual diff against the saved text.
3. Even if formatting fails, rescan the same working scope. Use `--paths` for edited files outside that scope. Never use `--commit` to verify local edits.
4. Run existing compile and related test commands for affected modules. Skip duplicate compilation if tests include it.

```sh
python -I -B -X utf8 "$skill/scripts/run.py" spotless apply --edit src/main/java/Download.java
python -I -B -X utf8 "$skill/scripts/run.py" checkstyle
```
