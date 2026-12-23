# Bundled source

The launcher imports the Python packages directly. Each directory includes the project's original 0BSD license.

| Package | Local source revision | Changes in this distribution |
| --- | --- | --- |
| [crapper](crapper/LICENSE) | `fdd0c01387e4211c74b23c2cdd11c06d90883838` | Use the shared parser provider. Preserve missing coverage and CRAP as unavailable. Read Gradle JaCoCo reports. |
| [dryer](dryer/LICENSE) | `ad371d460854b937039410d2c3889a4da94a753a` | Use the shared parser provider and the JavaScript grammar for JS and JSX. Treat Swift's anonymous `nil` token as a literal. |
| [mutator](mutator/LICENSE) | `264dc965fa79b60942018143e7e323b517635a69` | Distinguish Swift prefix negation from force unwraps. Set the Windows directory link flag, copy files when Windows denies link creation, and stop timed out Windows processes. Check baseline and worker test execution before scoring mutants. |

## Windows 10 offline packages

Build `code-simply-offline.zip` with `python scripts/package_skill.py --wheels code-simply/wheels`. The packager verifies the wheels against `scripts/windows-wheels.sha256` and extracts the extensions and licenses. The launcher selects `vendor/win_amd64` for 64-bit CPython 3.10 and `vendor/win32` for 32-bit CPython 3.12. Add `--embed-python` to build the self-contained x86 variant.

The win_amd64 wheels come directly from PyPI. [tree-sitter 0.25.2](https://pypi.org/project/tree-sitter/0.25.2/#files) uses the CPython 3.10 ABI. [tree-sitter-java 0.23.5](https://pypi.org/project/tree-sitter-java/0.23.5/#files) uses the CPython stable ABI starting with 3.9. Verify the SHA-256 values against PyPI when updating them.

Only the embedded variant includes the [CPython 3.12.10 embeddable win32 distribution](https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-win32.zip) with its original license. The distribution ZIP has SHA-256 `084b9eb24cb848605c895d05b738fbc2572efc8b4c18c415a824065864a2b853`. The packager checks the extracted files against `scripts/win32-runtime.sha256`.

The two win32 wheels are local builds from unmodified source. Each carries the upstream MIT license. The packager extracts the two wheels once and includes their licenses. To rebuild them, extract the [tree-sitter 0.25.2 sdist](https://pypi.org/project/tree-sitter/0.25.2/#files), [tree-sitter-java 0.23.5 sdist](https://pypi.org/project/tree-sitter-java/0.23.5/#files) and [Java grammar v0.23.5 source](https://github.com/tree-sitter/tree-sitter-java/releases/tag/v0.23.5) into a scratch directory. The grammar tag supplies the missing parser header and queries. Unpack [pythonx86 3.12.10](https://www.nuget.org/packages/pythonx86/3.12.10) into `pydev` there. With Zig 0.13.0 on PATH run `python3 /path/to/scripts/build_win32_wheels.py /path/to/code-simply/wheels` from that directory.

## Java analysis

Both packages include unmodified Java libraries. [SHA256SUMS](java/SHA256SUMS) pins the JARs used for each separate classpath. The launcher invokes the two CLIs locally using the bundled XML profiles. The JDK is supplied by the host.

| Component | Source | Redistribution |
| --- | --- | --- |
| Checkstyle 9.3 | [Maven Central](https://repo.maven.apache.org/maven2/com/puppycrawl/tools/checkstyle/9.3/) and its CLI runtime dependencies | [LGPL 2.1 or later](java/licenses/Checkstyle-LGPL-2.1.txt), [corresponding source](java/licenses/checkstyle-9.3-sources.jar) |
| PMD 7.17.0 | [Binary distribution](https://github.com/pmd/pmd/releases/tag/pmd_releases%2F7.17.0), CLI, core, Java and runtime dependencies only | [PMD license](java/licenses/PMD.txt) |

The legacy Java profile uses eight XPath rules. The core profile selects five built-in PMD rules in [pmd-core.xml](java/pmd-core.xml). [Checkstyle](java/checkstyle.xml) owns the Java complexity limits. The standard package uses tools/eslint.json for JS, React and Vue with locally installed plugins. Keep Saxon-HE, XML Resolver and nice-xml-messages on the PMD classpath. The optional XML Resolver catalog data JAR is omitted. Recheck all 23 rules with `tests/test_pmd_rules.py` after changing dependencies.

This product includes software developed in part by support from the Defense Advanced Research Project Agency (DARPA)

See [third-party notices](java/licenses/NOTICES.txt) and the license and notice files embedded in the libraries.
