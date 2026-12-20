Use verification.modules in metrics.json and inputs.modules in manifest.json. For each method compare observable outcomes and side effects with its contract and callers. For every untested, uncovered or surviving mutation, give a distinguishing input, expected result and side effects, or explain equivalence.

- STATIC — Trace nulls, boundaries, early exits, errors, call order and cleanup in source. Propose manual regression steps for risky paths. A missing suite alone never excuses skipping review. PASSED means the static check found no issue. Runtime behavior remains unverified.
- TEST or FULL — Also check actual assertions and weak boundaries. Verify kills against timeout and compile failures. Leave missing scores unavailable.
- UNKNOWN or failed checks — Explain missing evidence or discovery mismatches. Continue static checks and mark unresolved conclusions BLOCKED.

Keep uncertain high-risk changes as recommendations. A scan yields no mutation score. A build or completed review cannot prove tests passed.
