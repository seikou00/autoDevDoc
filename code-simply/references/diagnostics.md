# Tool diagnostics

## Setup

The Java-only offline package targets Windows 10 x86 with JDK 8. Extract each package into a fresh, short directory. Set `JAVA_HOME` to the JDK directory or put its bin directory on `PATH`.
- `code-simply-offline.zip` uses local **32-bit CPython 3.12** and the included win32 parsers. Set `$python` to that executable if it is not the default. Other platforms require Python 3.10+ with both exact [parser versions](../scripts/requirements.txt) already installed in the selected interpreter and visible under `-I`.
- `code-simply-offline-embedded.zip` includes CPython 3.12 x86 for machines without a compatible Python. Use this package if the local interpreter cannot load the parsers.

Neither package installs dependencies, creates a virtual environment or requires network access for static analysis.

```powershell
$skill = 'C:\skills\code-simply'
$python = Join-Path $skill 'runtime\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
& $python -I -B -X utf8 "$skill\scripts\run.py" doctor
```

The offline self-check parses a temporary Java file and verifies a known Checkstyle and PMD finding. Exit 0 confirms both tools ran. Check the reported interpreter and bitness if parser loading fails. Keep reports outside the project.

The standard package for mixed projects uses Python 3.10+, venv and pip. It installs `scripts/requirements-multi.txt` under `~/.cache/code-simply` or `CODE_SIMPLY_CACHE`. Use `setup --wheels DIR` for a matching local wheel directory. The POSIX examples below use `python3` for this package. Project tests need their own dependencies.

## Offline Java checks

`review start` and `review start --after` run [Checkstyle](../tools/java/checkstyle.xml) and [PMD](../tools/java/pmd.xml) on temporary copies of selected Java files. No service, build, compiled classes, network access or tests are required. The offline PMD profile selects Java 8 syntax. The standalone `scan` command remains structural only.

| Tool | Example signals |
| --- | --- |
| Checkstyle | Unused imports, empty handlers, multiple statements per line, string literals compared by reference |
| PMD | Broken null checks, lost exception causes, open resources, decimal literals passed to BigDecimal, hard-coded cryptographic keys |

Read `java_checks` for counts. `SCANNED` means the tool ran. Check `metrics.json` under `java` for versions, ruleset hashes, signals and errors. In `inventory.json`, Checkstyle corroboration of an existing structural candidate appears under `confirmation`. Review source suppressions marked `suppressed` in context. A signal needs a reviewer decision. Missing project types can limit resolution. These profiles only cover selected Java rules and produce no SonarQube quality gate.

`PARTIAL` preserves results from readable files. `BLOCKED` leaves the count unavailable. Check `gaps` and `errors`, run `doctor`, restore missing or damaged [bundled files](../tools/SOURCES.md) or a compatible Java runtime, then start a fresh review. Do not infer a passing project lint or test run from a zero count.

## Inspect the structural scan

Choose the command that matches the request. Use a fresh output path for each run.

```sh
python3 "$skill/scripts/run.py" scan --files-from "$work/files.txt" --output "$work/scan.json"
python3 "$skill/scripts/run.py" scan --changed --output "$work/working.json"
python3 "$skill/scripts/run.py" scan "$file" "$other_file" --output "$work/selected.json"
```

Use one project-relative path per line in the UTF-8 file list. Paths may name files or directories. Use `--changed` only if the whole working diff is in scope. It scans the current working copies of staged, unstaged, and untracked files. For a staged-only review or a commit range, scan a copy of the requested revision. Review deleted code in the diff.

In the standard package, [the scanner](../scripts/scan.py) parses Java, Python, JavaScript, TypeScript, JSX, and TSX with Tree-sitter. It includes tests. Directory scans list skipped folders, unsupported files, and symlinks in `gaps`. Pass an excluded source file explicitly if it belongs in scope. Exit 0 means the scan finished. Exit 1 means gaps or no measured files. Exit 2 means the command failed. Read the report even when the scan returns 1.

For each file, compare `checks`, `methods`, and `parse_errors` with the source. Each method includes its range, parameter count, maximum depths, and the first path to each maximum. The report lists every threshold hit. Lines and UTF-8 byte columns start at 1. Read the entire path at each flagged location.

| Signal | Default | Interpretation |
| --- | --- | --- |
| `--lines` | 60 | Count physical lines from the declaration through the final line, including comments and blank lines. |
| `--parameters` | 7 | Count declared parameters. A variadic parameter counts once. Python counts explicit receivers and excludes separators. |
| `--depth` | 3 | Count enclosing decisions, loops, exception regions, and synchronization or context blocks. Braces alone add nothing. An `else if` chain stays at one level. Each nested function starts a new count. |
| `--try-depth` | 2 | Count enclosing `try` statements, including Java resource blocks. Handlers and cleanup share their owner's level. |
| `--repeats` and `--string-length` | 2 and 6 | Compare exact literal contents across the invocation. Inspect every location before extracting a constant. |

All thresholds are inclusive. The numeric literal check ignores 0, 1, and -1. The import check cannot resolve shadowing, dynamic uses or re-exports. Inspect wildcard and side-effect imports manually.

## Inspect complexity and reuse

Set `file` to a source path. Set `module` to a directory that includes relevant unchanged implementations. The launcher prints results without updating project `.metrics/` files. Add `--edn` to either command for EDN on stdout. Save any needed output in the external review directory.

```sh
python3 "$skill/scripts/run.py" crapper --use-existing-coverage "$file"
python3 "$skill/scripts/run.py" dryer "$module"
```

Use a current coverage report from the project's test command. Without a valid report, run `crapper --no-coverage` through the launcher. Report cyclomatic complexity alone. With coverage, check whether a high CRAP score comes from many branches, weak coverage, or both. Measure nesting separately with `scan`.

Keep duplicate pairs with at least one side in scope. `dryer --changed` compares only changed files. A similarity of 1.0 can hide different business rules. Check callers and ownership before proposing shared code.

By default, `dryer` skips functions under four lines or 20 normalized syntax nodes. Check short methods yourself or lower `--min-lines` and `--min-nodes` for the relevant module.

## Investigate behavior preservation and regression risk

In modules without tests use only the first command. Otherwise set `test_command` to the relevant command from the project root. Use relative source paths so the tests exercise the modified copy.

```sh
python3 "$skill/scripts/run.py" mutator --scan "$file"
python3 "$skill/scripts/run.py" mutator --use-existing-coverage --test-command "$test_command" "$file"
```

The launcher runs coverage generation and mutation tests in disposable project copies. Existing coverage and prior mutation snapshots are read from the original project when requested. New snapshots are discarded. Use relative paths in trusted commands. Absolute paths can still reach the original project. Generated directories, local dependency trees and symlinks are excluded from the copy. Report missing dependencies as gaps.

A scan runs no tests. Without valid coverage, replace `--use-existing-coverage` with `--no-coverage` to test selected sites regardless of coverage. Use `--mutate-all` to retest cached kills when only tests changed. If Windows denies symbolic link creation, the worker copies ordinary files and directories. Allow space for the copies.

Report killed, survived, and uncovered counts separately. Divide killed by the sum of killed and survived. If the denominator is zero, the score is unavailable. Timeouts and compilation failures can count as kills. Inspect the output for skipped files and missing sites even on exit 0. Exit 3 signals survivors. A failed baseline or worker check invalidates the result.

## Recover missing evidence

If a command fails, keep its error and continue the other checks. Run `doctor` to locate missing dependencies. Retry setup with compatible wheels or a writable cache. Do not skip a whole dimension because one tool failed.

| Missing check | Next step |
| --- | --- |
| Structural scan or unsupported syntax | Use the project's parser, compiler, or linter. Inventory the remaining methods and trace each control path in source. Record line ranges. Mark uncertain counts as unverified. |
| Complexity or coverage | Use measured paths and branch points. Report unavailable scores separately. |
| Duplicate search | Search existing methods, callers, constants, and related modules for the same rule. |
| Mutation testing | Run focused regression tests where possible. Check which assertions distinguish each boundary and failure path. Leave the mutation score unavailable. |

The standard package also supports Go, Rust, Swift and Clojure where available in the bundled tools. Apply the same manual checks to files outside the structural scanner's language set. Never infer a clean review from an empty report.
