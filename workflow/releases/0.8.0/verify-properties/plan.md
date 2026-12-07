# Plan: verify-properties

Consumes: [spec.md](spec.md)

Plan approval is not needed: no application file changes, and the tests only
import the accepted security modules. Rounded down, and said so at the spec gate.

| # | Unit | Ends in | Status |
|---|------|---------|--------|
| 1 | Add `hypothesis`, pinned, and the shared settings in the root `conftest.py` | Every existing suite passes with the settings file loaded | done |
| 2 | Write the 31 rules in `workflow/verification/properties/rules.md` and commit them | The commit exists before any property test | done |
| 3 | The skill `.claude/skills/verify-properties/` and its mutant script | The script catches a trial mutant and restores the file | done |
| 4 | Property tests for `oauth-as`: proofs, nonces, time checks, the replay store, strict JSON | The `oauth-as` suite passes; findings are expected failures | done |
| 5 | Property tests for `gateway`: credentials, tokens, tool rules, Bedrock | The `gateway` suite passes; finding F-1 is an expected failure | done |
| 6 | Property tests for `broker`: the local boundary and the relay | The `broker` suite passes | done |
| 7 | The mutant list, and one run of the script over all of it | Every rule has a caught mutant or a reason; no application file changed | done |
| 8 | Whole check: all suites, lint, docs check, a `python:3.12-slim` container; a diagram under `docs/concepts/` | All pass | done |
| 9 | Independent verifier pass; `outcome.md`; roadmap rows for the findings; pull request | Both CI runs pass, every line read | in progress |

Units 4 to 6 touch different files and are written side by side.

One change from the spec: the mutant list is `mutants.toml`, not `mutants.md`. A
script reads it, and Python reads TOML without a new dependency. And the script
makes each mistake in a temporary copy, not in the working tree.
