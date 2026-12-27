# Review commands

Run [the launcher](../scripts/run.py) from the project root. Reserve a new private directory outside the project for each round. It holds code excerpts and test commands.

The [Java offline package](diagnostics.md#setup) supports Windows 10 and JDK 8. Use 64-bit CPython 3.10 or 32-bit CPython 3.12 with the small ZIP. The embedded ZIP has its own interpreter. Both include the Java parsers. Never install dependencies during an offline review. Mixed-language projects use the separate standard package.

## Start the review

```powershell
$skill = 'C:\skills\code-simply'
$run = Join-Path $skill 'scripts\run.py'
$python = Join-Path $skill 'runtime\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
& $python -I -B -X utf8 $run doctor
if ($LASTEXITCODE -ne 0) { throw 'See the launcher diagnostics before scanning.' }
$work = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
& $python -I -B -X utf8 $run review start --work $work --goal 'Review checkout pricing' --context 'API and preview must agree. Preserve audit timing.' --paths api/Shipping.java
```

| Scope | Selection |
| --- | --- |
| Working changes | Omit paths for staged, unstaged and untracked changes. For staged changes alone, use a copy of the index and select the relevant files. |
| Revision range | Use `--base REF` from a clean checkout of the end revision. |
| Specific files or directories | Use `--paths` instead of Git discovery. Supply the comparison revision in `--context` and inspect the diff separately. |
| Additional files | Use `--include` to expand scope. Use `--related` for comparison sources or tests outside the edit scope. |

Check `inputs.excluded` in manifest.json. Explicitly select any skipped source that belongs in scope. Untracked files have no patch. Compare inventory.json and changes.diff with the working tree. The scanner reads whole files. The bundled tools measure complexity, compare duplicates against nearby and related sources, and identify mutation sites. Use project thresholds where available. See [diagnostics](diagnostics.md) for threshold definitions, setup and incomplete measurements.

Use the default `core` profile for compact reviews. Choose `--profile legacy` when earlier checks are required, including the larger Java ruleset. Repeat a completed baseline with `--after` and no profile flag. For web sources, verify [local ESLint support](diagnostics.md#optional-web-checks) and report `web_checks` separately. A skipped analyzer has no pass result.

Checkstyle and PMD only report candidates. A review request leaves project files untouched. For Java, check `java_checks` on start and in the brief. Each [offline rule hit](diagnostics.md#offline-java-checks) enters the assigned role's inventory for verification. Report these separately from the project's own lint command and test results.

### Spotless for Maven Java

From the Git root, reuse the same scope for both commands. For review only, stop after `check`.

```powershell
$scope = @('--base', 'HEAD~2')
& $python -I -B -X utf8 $run spotless check @scope

# After authorized edits
$edited = @('api/src/main/java/example/Shipping.java')
& $python -I -B -X utf8 $run spotless apply @scope --edit @edited
git diff HEAD -- @edited
```

- Match `review start`. Use task filenames for working changes, `--base REF` for a revision, or `--paths` for explicit files or directories. Filenames after the base narrow the check. Keep `--include` additions and omit `--related`. A bare `check` skips Maven.
- Only list authorized files in `--edit`. The launcher formats working changes since HEAD and non-ignored untracked files, then checks the review scope and formatted files. It merges compatible checks automatically. Rerun after further edits.
- Spotless reads **whole working files**. Warn about partially staged files first. Inspect untracked files separately and never stage changes. Each module uses `-N` and absolute `-DspotlessFiles` filters. Never retry unfiltered.
- The offline package runs local `mvn --offline` from PATH. It skips the wrapper because it can download Maven. Report missing Maven or uncached plugins as a Spotless gap and continue the Java scan. The standard package uses the root wrapper or Maven on PATH.
- The launcher reuses active plugins or a temporary sibling POM with [Spotless 2.30.0](../tools/java/spotless.xml), Eclipse 4.19.0 and the [bundled style](../tools/java/cmbcodestyle.eclipse.xml). Offline runs need cached dependencies, including Maven Help 3.4.0 for effective models.
- Counts show selected files. Report skips, project exclusions, incompatible ratchets and execution errors as coverage gaps. Distinguish format violations from tool failures and continue other checks.

### Choose test evidence

Inspect project scripts and test sources before choosing flags. Detection never runs project commands. Check the resulting `verification.modules` against `inputs.modules` in manifest.json and any shared or external suites. Java and web modules use the nearest Maven, Gradle or package.json descriptor.

| Mode | Action |
| --- | --- |
| STATIC | No conventional tests detected. Omit both flags. The workflow retains mutation sites for static review. |
| TEST | Tests or an external test command are available. Verify the command covers the intended modules. |
| FULL | At least one method has coverage. Check individual measurements and report provenance. |
| UNKNOWN | Inspect the reason and supply missing evidence. Unexplained untested sites keep the review partial. |

For business rules, control flow or shared logic with tests, add a trusted `--test-command` using relative paths. It runs a baseline even without mutation sites. The disposable copy excludes generated directories, dependencies such as node_modules and symlinks. Commands retain the user's permissions. A command supplied for an entirely test-free scope selects an external suite. Check for executed tests in output or fresh JUnit XML. Zero tests, unverifiable runs and failures leave gaps.

For MIXED reviews, one command covers the testable modules. Review them separately if needed. Use `--scan-only 'Only local names changed'` when mutation execution does not apply or to document a verified nonstandard test-free layout. Never use it to conceal a failure.

Existing module JaCoCo XML and LCOV reports older than selected sources, tests or the descriptor are ignored. Confirm the revision independently. Missing measurements are unavailable. A measured zero remains 0%. Restart if sources or evidence change.

## Project constraints

Use an explicit `--knowledge-index <absolute-path>` at `review start`, or set `CODE_SIMPLY_KNOWLEDGE_INDEX` for this session only. The file is the private JSON snapshot exported by the kanban session renderer. Select the one for this task, machine and checkout. Do not send the file, its contents or a long session prompt via `--context`. Keep the snapshot and the work directory outside all code repositories. If a requested index is missing or invalid, report it. Never silently rerun without knowledge.

```powershell
& $python -I -B -X utf8 $run review start --work $work --goal 'Review checkout pricing and constraints' --knowledge-index $index --knowledge-budget 24576
```

The UTF-8 byte cap applies to each compliance input JSON, including code, knowledge and JSON overhead. Reserve room for the host prompt, tools, additional reads and replies before setting the cap. Subtract any additional inherited history via `--knowledge-inherited BYTES`. These are bytes, not measured model tokens. Verify whether the host actually omits the parent history and session knowledge. If the host injects the full set, report that limitation.

Each scoped group gets its own role (`constraint_compliance`, `constraint_compliance_2`, ...). Use the complete dispatch output. Start fresh, isolated agents without inherited history where supported. Run in waves when slots are limited. One task has one batch. U rows cover assigned code, K rows cover source document ranges. Read relevant removed code in changes.diff, callers, and exceptions across boundaries. Check mandates that point to other files. For omissions, verify that a framework or interceptor has not supplied the behavior. Review cross-unit effects with the lead.

Check `compliance` separately on start, status and finish. `NOT_REQUESTED` means no index was supplied. Resolve missing or stale sources, ambiguous roots, unreviewed ranges and insufficient budgets before claiming coverage. The planner stops at 64 independent tasks and records any overflow. `COMPLETE` describes checked submissions and decisions, not proof of correctness. Inspect confirmed findings even after a complete review. `--after` uses the sealed baseline snapshot and recomputes the scope. To change knowledge versions start an independent baseline.

## Send the assignments

Run once for all roles. The result contains separate host requests keyed by `complexity`, `maintainability`, `readability` and `test_effectiveness` (behavior preservation and regression risk). With a knowledge index it also contains all applicable constraint tasks. Forward each value unchanged to its own reviewer in parallel. Keep the host IDs.

```powershell
& $python -I -B -X utf8 $run review dispatch --work $work --all --field message
```

Pass the exported JSON arguments to the host, or send the exact message text. Use `--field prompt` for hosts that expect `prompt`. The default `--mode path` sends the absolute path and SHA-256. The reviewer checks the hash, reads the complete assignment and runs its final `receive` command.

Replace `--all` with a role name for a single request. Retry delivery failures with the same message. If the reviewer cannot read the prompt file, rerun the command with `--mode full` and send the complete text to that reviewer. The reviewer still needs the project, review data and launcher. Report unavailable access as a gap. A missing or modified source prompt on the lead's side requires a fresh review.

### Resume a reviewer

The assigned reviewer runs the generated `receive --batches` command. It returns a role context, one batch input, reply path and checkpoint command. Follow the prompt. Each checkpoint validates the reply and saves progress outside the project. Rerun the original receive command to continue at the first unsaved batch. To correct a prior batch, edit only its numbered reply and repeat `review checkpoint --work $work $role N`. Define a finding once across batches and reference its ID in all affected rows. The last checkpoint checks all links and generates `ROLE.result.json`. Missing evidence remains incomplete. Legacy receive without `--batches` still uses the original full template.

Use `review status --work $work --brief` to see saved batches, remaining rows, role input and reply sizes, and timing. Times named `at` and `last_checkpoint` are Unix seconds. Command durations measure launcher work inside the review process. Dispatch timing covers the whole export. Elapsed time between events includes host queues and reviewer work. `DISPATCH_EXPORTED` records export only. `REVIEWING` means a receive exists and there are unsaved batches. `CHECK_MERGE` means all batches were saved but merge did not finish. Rerun receive to diagnose it. `AWAITING_SUBMIT` means the merged output awaits lead submission. `SUBMITTED` means the role was accepted. A saved checkpoint does not imply that a reviewer is still running. For changed sources or an integrity error, start a fresh review.

## Check review coverage

```powershell
$role = 'readability'
& $python -I -B -X utf8 $run review submit --work $work $role --agent-id 'actual-host-run-id'
& $python -I -B -X utf8 $run review status --work $work --brief
```

Submit each role separately, then read one brief for the round. The script reads `ROLE.result.json` directly. Use `--result FILE` for a different path. If the host recorded outbound arguments, use `--request FILE` with the successful delivery. The single `prompt` or `message` must match the exact path message or full assignment. Only the host can verify what it sent.

Use `--brief` for every finding, its locations, candidate IDs and all gaps. It keeps separate decision IDs even when fixes overlap. Check the relevant source. For high-risk paths, conflicts or conclusions needing support, request the relevant accepted rows. Replace `U2` and `C3` below with actual unit or candidate IDs.

```powershell
& $python -I -B -X utf8 $run review status --work $work --evidence test_effectiveness U2 C3
```

Omit row IDs to inspect one role's evidence. Use plain `review status` for module details and missing IDs. All views validate the same submissions and use the same review states. Resolve blocked rows with the same reviewer and resubmit.

After all assigned submissions, copy decisions.template.json to decisions.json. Set each finding to CONFIRMED or DISMISSED with a reason. Omit `--decisions` only for an initial review with no findings.

```powershell
& $python -I -B -X utf8 $run review finish --work $work --decisions "$work\decisions.json"
```

Only a successful finish writes report.json. Check the current result.

| Status | Next step |
| --- | --- |
| INCOMPLETE | Collect missing assignments, rows or decisions. |
| PARTIAL | Resolve gaps or blocked checks and repeat affected work. |
| BLOCKED | Correct invalid inputs. Restart for changed evidence. |
| READY | Run finish. |
| COMPLETE | Report findings, test evidence and limits separately. |

Finish exits 0 for COMPLETE, 1 for outstanding work and 2 for invalid or stale evidence. A standalone scan or the older check_review.py worksheet cannot complete the review.

## Review the final diff

```powershell
$after = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
& $python -I -B -X utf8 $run review start --work $after --after $work --include api/Limits.java
$work = $after
```

Omit `--include` if no new files need review. Repeat the exact baseline test command if supplied, or renew any scan-only reason. Compare the two briefs and look up only the relevant measurements or evidence in before.json. For each prior finding record FIXED, OPEN or DISMISSED with a reason. Record tests, build and lint as PASSED, FAILED, NOT_APPLICABLE or BLOCKED with evidence. For NO_TESTS keep the prefilled NOT_APPLICABLE. Failed and blocked checks leave the review partial.
