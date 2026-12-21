# Review commands

Run [the launcher](../scripts/run.py) from the project root. Reserve a new private directory outside the project for each round. It holds code excerpts and test commands.

The [offline package](diagnostics.md#setup) targets Windows 10 x86 and JDK 8. Use local 32-bit CPython 3.12 for the small ZIP or the embedded ZIP on machines without Python. Both include the Java parser extensions. For mixed projects use the standard package with a local Python 3.10+, venv and pip.

## Start the review

```powershell
$skill = 'C:\skills\code-simply'
$run = Join-Path $skill 'scripts\run.py'
$python = Join-Path $skill 'runtime\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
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

Checkstyle and PMD only report candidates. A review request leaves project files untouched. For Java, check `java_checks` on start and in the brief. Each [offline rule hit](diagnostics.md#offline-java-checks) enters the assigned role's inventory for verification. Report these separately from the project's own lint command and test results.

### Spotless for Maven Java

Run from the Git root. Match the scope of `review start`. Choose one of these checks.

```powershell
# Working changes limited to the listed task files
$files = @('api/src/main/java/example/Shipping.java', 'api/src/test/java/example/ShippingTest.java')
& $python -I -B -X utf8 $run spotless check @files

# Last two commits on a clean checkout of the end revision
$base = 'HEAD~2'
& $python -I -B -X utf8 $run spotless check --base $base
& $python -I -B -X utf8 $run review start --work $work --goal 'Review the last two commits' --base $base

# Explicit targets even if unchanged since HEAD
& $python -I -B -X utf8 $run spotless check --paths @files
```

- `--base` compares the resolved commit with the working tree, including non-ignored untracked files. Positional files after the revision narrow that selection. Without a base, positional files filter staged, unstaged and untracked changes. A bare `check` skips Maven.
- `--paths` replaces Git discovery with files or directories. Use the same `--include` additions as the review. Keep comparison-only `--related` files out of Spotless. Only existing Maven Java files are eligible.
- For review only, use `check`. After authorized edits, pass only task files to `apply`. It accepts no scope flags and runs apply then check on working files changed since local `HEAD` and non-ignored untracked files. Repeat the original scoped check to cover committed targets.

```powershell
& $python -I -B -X utf8 $run spotless apply @files
git diff HEAD -- @files
```

- Spotless reads the **whole working file**. Warn about partially staged files before applying. It never updates the index. A staged edit whose working copy equals HEAD is checked in a working review and skipped by apply. Inspect untracked files separately. Never run `git add` for this step.
- Empty selection skips Maven. Each nearest Maven module runs separately with `-N` and absolute Java regexes in `-DspotlessFiles`. Never retry without the filter. Project includes, excludes and skip flags may further restrict coverage. Report incompatible project ratchets as coverage gaps.
- Reuse active plugins, including inherited ones. Maven resolves parents, profiles and managed versions via the Help plugin. If missing, the launcher passes a temporary sibling POM to Maven with [Spotless 2.30.0](../tools/java/spotless.xml), Eclipse 4.19.0, UTF-8 and Windows line endings. The temporary ratchet uses the resolved base or HEAD. It is omitted for explicit targets, included files and staged changes restored in the working tree. The launcher supplies [the bundled style](../tools/java/cmbcodestyle.eclipse.xml) only when needed and absent. The original POM stays untouched. Cleanup preserves files edited by another process and reports the conflict.
- Use the root wrapper or Maven on PATH. Offline execution needs the corresponding Maven cache, including Spotless, its Eclipse dependencies and Maven Help 3.4.0 when resolving the effective model. The skill ZIP supplies the configuration. Missing dependencies, unsupported filters and unresolved parents are verification gaps. Continue the other checks and record the gap. Distinguish a formatting diff from a Maven execution error. A skipped check gives no formatting evidence.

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

## Send the four assignments

Run once for all roles. The result contains separate host requests keyed by `complexity`, `maintainability`, `readability` and `test_effectiveness` (behavior preservation and regression risk). Forward each value unchanged to its own reviewer in parallel. Keep the host IDs.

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

After all four submissions, copy decisions.template.json to decisions.json. Set each finding to CONFIRMED or DISMISSED with a reason. Omit `--decisions` only for an initial review with no findings.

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
