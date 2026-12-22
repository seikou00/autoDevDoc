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

## Core and legacy reviews

`review start` defaults to `--profile core`. It runs structural checks on selected files and dispatches each candidate once. Use `--profile legacy` for the former nine Checkstyle and 23 PMD rules, physical-line and mixed-depth alerts, and literal checks. The profiles have different coverage. Core excludes the legacy-only defect, resource, concurrency and security checks. Use legacy when the project relies on those checks. A follow-up with `--after` inherits the baseline profile and thresholds. Report any change in tool availability or versions.

### Offline Java checks

The core profile uses [Checkstyle](../tools/java/checkstyle.xml) for empty catches, fall-through, inner assignments, loop control changes, missing braces, double-brace initialization, unused imports and unused locals. PMD runs five [built-in rules](../scripts/review_java.py) for String equality, lost causes, pointless rethrows, stack printing and console output. Only legacy loads the [larger PMD ruleset](../tools/java/pmd.xml). The Java-only package selects Java 8 syntax. Both CLIs use local libraries and temporary source copies without a build, project classpath or network.

Inspect `java_checks`, then `metrics.json` for versions, profile, ruleset fingerprints, suppressions and errors. Treat a PMD string signal as Review until the equality contract is known. Checkstyle emits warnings so its parser errors remain distinguishable. The compact profile omits repeated Tree-sitter checks for imports and empty handlers. If PMD cannot prove a returned string type, review literal comparisons with method results. A known comparison appears once in the inventory. Stream overloads of stack printing need manual verification.

`SCANNED` means the tool ran. `PARTIAL` retains readable files. `BLOCKED` leaves the count unavailable. Inspect `gaps` and `errors`, run `doctor` and restore missing [bundled files](../tools/SOURCES.md) or a compatible runtime. Missing project types can limit PMD coverage. Report project lint and tests separately.

### Optional web checks

Only the standard package runs ESLint during core reviews of JS, JSX, MJS, CJS and Vue. Provide an absolute **trusted** `CODE_SIMPLY_NODE_MODULES` directory outside the inspected checkout or preinstall the packages in the skill's own `node_modules`. The adapter loads local packages and receives selected sources through stdin. It never installs packages, loads project ESLint configuration or runs project scripts. Use the same environment for both review rounds.

| Scope | Tested local packages |
| --- | --- |
| JavaScript | Node 24, ESLint 9.39.1, globals 16.5.0 |
| React | eslint-plugin-react 7.37.5 and eslint-plugin-react-hooks 6.1.1 |
| Vue | eslint-plugin-vue 10.5.1 and vue-eslint-parser 10.2.0 |

Check `web_checks` for versions and status. A missing optional toolchain is SKIPPED and requires manual review. Missing explicitly selected tools, unsupported rules and parse errors leave gaps. Check browser globals and CommonJS assumptions against the project. The adapter ignores inline lint configuration. It checks JSX bindings and uses Vue's template parser. Vue script metrics cover inline JavaScript only. External or typed scripts leave gaps. Vue has no CRAP, duplicate-pair or mutation support. TypeScript and other existing languages keep their previous structural analysis.

## Inspect the structural scan

Standalone `scan` defaults to the legacy structural report for compatibility. Use `scan --profile core` for review measurements without launching Checkstyle, PMD or ESLint. In Java, JavaScript, JSX and inline Vue JavaScript, core produces at most one complexity candidate per callable. A value equal to the maximum is allowed. These are Review hints only.

| Core maximum | Default | Interpretation |
| --- | ---: | --- |
| `--effective-lines` | 40 | Body lines with code excluding blank, comment-only and brace or semicolon-only lines. Skip nested callables. |
| `--max-parameters` | 5 | Count declared parameters. A destructured or variadic argument counts once. |
| `--if-depth` | 2 | Outermost if counts as one. An else-if chain uses one level. |
| `--loop-depth` | 2 | Count mixed loops together, separately from conditions. |
| `--boolean-operators` | 3 | Count short-circuit AND and OR operators within a logical expression. |
| `--cyclomatic` | 10 | Start at one. Add each if, loop, catch, ternary, non-default switch case and short-circuit AND or OR. The coverage tool has separate counting conventions. |
| `--lambda-lines` | 15 | Apply instead of the ordinary effective-line maximum to lambdas and arrow functions. |

For core, explicit `--lines` and `--parameters` also set the respective new maxima unless overridden. Raw physical spans and control paths remain available. Keep clear sequences and guard clauses intact.

### Legacy structural scan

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

Legacy thresholds are inclusive. The numeric literal check ignores 0, 1, and -1. The import check cannot resolve shadowing, dynamic uses or re-exports. Inspect wildcard and side-effect imports manually.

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
