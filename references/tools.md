# Run the bundled checks

Run [the launcher](../scripts/run.py) from the project root. Use Python 3.10 or later with `venv` and `pip`. Set `skill` to the directory containing this skill's `SKILL.md`. Choose an empty review directory outside the project. Keep it private. It contains source excerpts, test commands, and review evidence.

## Start the review

The following example uses Windows PowerShell. Replace the sample paths, goal, and test command with the ones for the project. On other platforms, use `python3` and the same launcher arguments.

```powershell
$skill = 'C:\skills\code-simply'
$run = Join-Path $skill 'scripts\run.py'
$work = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
py -3.10 $run doctor
py -3.10 $run review start --work $work --goal 'Review the price threshold' --context 'Preserve rounding and the inclusive lower bound. See tests/test_price.py.' --test-command 'py -3.10 -m unittest tests.test_price'
```

Check the scope before delegating.

- With no paths, the script includes staged, unstaged, and untracked files. For a range, use `--base REF` from a clean checkout of the requested end revision. For staged changes alone, work from a copy of the index and select the requested files.
- Use `--paths FILE DIR` for a narrower review or a project without Git. Use `--include FILE DIR` to add files. The script reads whole files. Check `inputs.excluded` in the manifest for skipped directories. Select an excluded source file explicitly if it belongs in scope. For explicit paths, read the relevant diff separately and give the reviewers the comparison revision in `--context`.
- Use `--related DIR FILE` to include other implementations and tests as evidence. The script also compares source files in the same directories. Related files do not expand the edit scope. Include the relevant tests here so a change to them invalidates the review.
- Supply a trusted project test command for changes to control flow, shared logic, permissions, amounts, and other business rules. The script scans mutation sites first. If sites exist, it runs the baseline and mutants on a disposable project copy. Use relative paths so the tests exercise that copy. The copy omits build outputs, dependencies in skipped directories, and symbolic links. Project commands still have the user's permissions.
- When mutation testing does not apply, give the reason with `--scan-only 'Only a local name changed'`. If tests are needed but unavailable, omit both options. Untested sites remain a gap. A scan alone gives no mutation score.

Read `inventory.json`, `metrics.json`, `manifest.json` and `changes.diff`. Compare the file list and method ranges with the request. Check deleted files against the diff. New untracked files only appear in the inventory and working tree. A missing or unsupported file, parse error, or failed check remains visible. An analyzer that fails gets one retry. A project test command never retries automatically.

The script calls the packaged scanner, `crapper`, `dryer` and `mutator` directly. It measures cyclomatic complexity without assuming coverage. It compares duplicate pairs with at least one side in scope. It assigns each scan hit, repeated occurrence, duplicate pair, and untested or surviving mutation to a reviewer. Each reviewer still checks all files and methods. The thresholds below also apply to `review start`.

## Send the four assignments

`review start` writes four complete prompts in `$work\prompts\`. Open each file and **send its entire contents to a separate subagent**. Use `prompt` in Harness or `message` if the host uses that field.

- `complexity.md`
- `maintainability.md`
- `readability.md`
- `test_effectiveness.md`

Include the final command. Each reviewer runs it and returns their own result. Keep the agent or run ID for each submission.

## Check review coverage

Submit each result separately using the ID returned by the host.

```powershell
$role = 'readability'
py -3.10 $run review submit --work $work $role --agent-id 'actual-host-run-id'
py -3.10 $run review status --work $work
```

The script checks the prompt file, ticket, receipt, distinct agent IDs, source hashes, source locations, and coverage. If the host records outbound arguments, add `--request FILE` to compare the sent text with the file. Only the host can confirm what it sent.

Use `PASSED` for a checked item, `FINDING` for a problem, `NOT_APPLICABLE` with a reason, or `BLOCKED` with the missing evidence. Each file row covers code outside methods. A method row covers the entire method. Resolve any blocked rows with the same reviewer and resubmit. A rejected result never counts toward completion.

After all four submissions, copy `decisions.template.json` to `decisions.json`. Mark each finding `CONFIRMED` or `DISMISSED` and explain why. Retain every location when merging reports. With no findings on the initial review, omit `--decisions`.

```powershell
py -3.10 $run review finish --work $work --decisions "$work\decisions.json"
```

Only `finish` writes `report.json`. Check the current exit code and status before delivery.

| Status | Next step |
| --- | --- |
| `INCOMPLETE` | Obtain the missing assignments, rows, or decisions. |
| `PARTIAL` | Report blocked checks. Resolve the gap and rerun the affected work. |
| `BLOCKED` | Correct invalid inputs. If sources or measurements changed, start a fresh review. |
| `READY` | Run `finish`. |
| `COMPLETE` | Review coverage is accounted for. Report findings, test results and limitations separately. |

`finish` exits 0 only for `COMPLETE`, 1 for outstanding work, and 2 for invalid or stale evidence. Do not claim completion when the host cannot delegate. A standalone tool run or the older `check_review.py` worksheet cannot complete this workflow.

## Review the final diff

Keep the completed baseline. Use a new directory and repeat the original test command, or explain why a scan alone still applies. Include any new helpers outside the original scope.

```powershell
$after = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
py -3.10 $run review start --work $after --after $work --include src/limits.py --test-command 'py -3.10 -m unittest tests.test_price'
$work = $after
```

Send the contents of the four new files in `$work\prompts\` and submit the results. Compare with `before.json`. For each prior finding record `FIXED`, `OPEN` or `DISMISSED` and the reason. For tests, build and lint, record `PASSED`, `FAILED`, `NOT_APPLICABLE` or `BLOCKED` with the actual evidence. Run `finish` with the new decisions file. Failed and blocked checks leave the review partial.

## Diagnose tool failures

The following commands run individual checks. Use them to investigate gaps or obtain additional evidence. The examples below use a POSIX shell. Set `skill` and `work` to the same directories.

### Prepare the tools

```sh
python3 "$skill/scripts/run.py" doctor
```

The launcher loads `crapper`, `dryer`, and `mutator` from `tools/` in this package. If your default Python is older than 3.10, the launcher looks for a newer interpreter, including the Codex runtime on macOS. The first run creates a shared virtual environment under `~/.cache/code-simply`. Set `CODE_SIMPLY_CACHE` to a writable cache directory if needed. Run setup once before starting parallel checks.

The Windows x64 offline package includes wheels for CPython 3.10, 3.11, 3.12, and 3.13. When `wheels/` exists, setup uses only those files. The smaller package fetches [pinned dependencies](../scripts/requirements.txt) through pip. To use a separate offline directory, run `python3 "$skill/scripts/run.py" setup --wheels "$wheel_dir"`. The parsers work offline after setup. Project tests still need their own dependencies.

### Inspect the structural scan

Choose the command that matches the request. Use a fresh output path for each run.

```sh
python3 "$skill/scripts/run.py" scan --files-from "$work/files.txt" --output "$work/before.json"
python3 "$skill/scripts/run.py" scan --changed --output "$work/working.json"
python3 "$skill/scripts/run.py" scan "$file" "$other_file" --output "$work/selected.json"
```

Use one project-relative path per line in the UTF-8 file list. Paths may name files or directories. Use `--changed` only if the whole working diff is in scope. It scans the current working copies of staged, unstaged, and untracked files. For a staged-only review or a commit range, scan a copy of the requested revision. Review deleted code in the diff.

[The scanner](../scripts/scan.py) parses Java, Python, JavaScript, TypeScript, JSX, and TSX with Tree-sitter. It includes tests. Directory scans list skipped folders, unsupported files, and symlinks in `gaps`. Pass an excluded source file explicitly if it belongs in scope. Exit 0 means the scan finished. Exit 1 means gaps or no measured files. Exit 2 means the command failed. Read the report even when the scan returns 1.

For each file, compare `checks`, `methods`, and `parse_errors` with the source. Each method includes its range, parameter count, maximum depths, and the first path to each maximum. The report lists every threshold hit. Lines and UTF-8 byte columns start at 1. Read the entire path at each flagged location.

| Signal | Default | Interpretation |
| --- | --- | --- |
| `--lines` | 60 | Count physical lines from the declaration through the final line, including comments and blank lines. |
| `--parameters` | 7 | Count declared parameters. A variadic parameter counts once. Python counts explicit receivers and excludes separators. |
| `--depth` | 3 | Count enclosing decisions, loops, exception regions, and synchronization or context blocks. Braces alone add nothing. An `else if` chain stays at one level. Each nested function starts a new count. |
| `--try-depth` | 2 | Count enclosing `try` statements, including Java resource blocks. Handlers and cleanup share their owner's level. |
| `--repeats` and `--string-length` | 2 and 6 | Compare exact literal contents across the invocation. Inspect every location before extracting a constant. |

All thresholds are inclusive. Use project limits when available. Lower the limits to inspect smaller constructs. Thresholds flag candidates. Inspect changed methods below the thresholds too.

Check numeric literals outside named constants. The scanner ignores 0, 1, and -1. Confirm whether a value has a domain meaning. Check empty handlers, qualified Java names, and unfinished comments. Confirm suspected unused imports with the compiler or linter. A name search cannot resolve shadowing, dynamic uses, or re-exports. Wildcard and side-effect imports require manual review.

### Inspect complexity and reuse

Set `file` to a source path. Set `module` to a directory that includes relevant unchanged implementations. Use a temporary copy of the current project for commands that write reports during a read-only review. Keep relative paths intact. Save each result before the next run overwrites `.metrics/`.

```sh
python3 "$skill/scripts/run.py" crapper --use-existing-coverage "$file"
python3 "$skill/scripts/run.py" dryer "$module"
```

Use a current coverage report from the project's test command. A failed coverage run can appear as 0%. Without a valid report, run `crapper --no-coverage` through the launcher. Report cyclomatic complexity alone. With coverage, check whether a high CRAP score comes from many branches, weak coverage, or both. Measure nesting separately with `scan`.

Keep duplicate pairs with at least one side in scope. `dryer --changed` compares only changed files. A similarity of 1.0 can hide different business rules. Check callers and ownership before proposing shared code.

By default, `dryer` skips functions under four lines or 20 normalized syntax nodes. Check short methods yourself or lower `--min-lines` and `--min-nodes` for the relevant module.

### Investigate test effectiveness

Set `test_command` to the command that runs the relevant tests from the project root. Use relative source paths so the tests exercise the modified copy. Scan the sites first. Run mutation tests for control flow, shared logic, and business rules. For permissions, amounts, and other high-risk paths, run them before and after the change. Skip mutation execution for a rename alone.

```sh
python3 "$skill/scripts/run.py" mutator --scan "$file"
python3 "$skill/scripts/run.py" mutator --use-existing-coverage --test-command "$test_command" "$file"
```

A scan runs no tests. Without valid coverage, replace `--use-existing-coverage` with `--no-coverage` to test selected sites regardless of coverage. Use `--mutate-all` to retest cached kills when only tests changed. If Windows denies symbolic link creation, the worker copies ordinary files and directories. Allow space for the copies.

A mutation survives if the tests still pass. For example, tests at 45 and 55 can cover both outcomes of `total >= 50` and still pass when the operator changes to `>`. A test at 50 distinguishes the two. Check whether each survivor changes observable behavior before recommending a test.

Report killed, survived, and uncovered counts separately. Divide killed by the sum of killed and survived. If the denominator is zero, the score is unavailable. Timeouts and compilation failures can count as kills. Inspect the output for skipped files and missing sites even on exit 0. Exit 3 signals survivors. A failed baseline or worker check invalidates the result.

## Recover missing evidence

If a command fails, keep its error and continue the other checks. Run `doctor` to locate missing dependencies. Retry setup with compatible wheels or a writable cache. Do not skip a whole dimension because one tool failed.

| Missing check | Next step |
| --- | --- |
| Structural scan or unsupported syntax | Use the project's parser, compiler, or linter. Inventory the remaining methods and trace each control path in source. Record line ranges. Mark uncertain counts as unverified. |
| Complexity or coverage | Use measured paths and branch points. Report unavailable scores separately. |
| Duplicate search | Search existing methods, callers, constants, and related modules for the same rule. |
| Mutation testing | Run focused regression tests where possible. Check which assertions distinguish each boundary and failure path. Leave the mutation score unavailable. |

Use the three bundled tools for Go, Rust, Swift, and Clojure where supported. Apply the same manual checks to files outside the structural scanner's language set. Never infer a clean review from an empty report.
