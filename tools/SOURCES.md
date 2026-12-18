# Bundled source

The launcher imports the Python packages directly. Each directory includes the project's original 0BSD license.

| Package | Local source revision | Changes in this distribution |
| --- | --- | --- |
| [crapper](crapper/LICENSE) | `fdd0c01387e4211c74b23c2cdd11c06d90883838` | Load the parser from the pinned language pack. |
| [dryer](dryer/LICENSE) | `ad371d460854b937039410d2c3889a4da94a753a` | Use the pinned language pack and the JavaScript grammar for JS and JSX. Treat Swift's anonymous `nil` token as a literal. |
| [mutator](mutator/LICENSE) | `264dc965fa79b60942018143e7e323b517635a69` | Distinguish Swift prefix negation from force unwraps. Set the Windows directory link flag, copy files when Windows denies link creation, and stop timed out Windows processes. |

The offline distribution contains unmodified Python wheels. Each wheel carries its own package metadata and license information.
