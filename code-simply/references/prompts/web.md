Check JavaScript runtime globals, coercion, intentional assignment, empty handlers, branch reachability and redundant expressions against callers. If ESLint was skipped, manually inspect these and bindings. Respect the project's JSX transform and framework version.

For React, trace hook order (including the special use API), stale dependencies, stable sibling keys, direct props or state writes, cleanup, derived state, redundant effects and duplicate requests. Distinguish development remounts, deliberate retries and immutable copies.

For Vue, inspect direct prop writes, pure synchronous computed getters with valid returns, stable unique v-for keys after filtering or reordering (including index keys), lost reactivity, watcher feedback, repeated work and unmount cleanup. Check Vue 3.5 reactive props destructuring and intentional snapshots before reporting.
