# Plan: verify-tlaplus

Consumes: [spec.md](spec.md) · Written 2026-12-06

No application file changes, so this plan needs no separate approval.

| Unit | What | Check | Status |
| --- | --- | --- | --- |
| 1 | The rules in plain words, committed before any model | `rules.md` is in a commit of its own | done |
| 2 | A Docker image with the checker, pinned, and the run script | A two-line model passes, and a weakened one fails, through the script | pending |
| 3 | Model of the replay store, its weakened variants and reachability checks | The script reports each as expected | pending |
| 4 | Model of the Bedrock worker thread and lock | The same; TF-1 shows in the model or not | pending |
| 5 | Model of a client leaving mid-response | The same; TI-1 shows in the model or not | pending |
| 6 | Model of the broker's MCP relay | The same | pending |
| 7 | A test on the real code for every candidate finding | Each fails on today's code and is marked as expected to fail | pending |
| 8 | The skill and the concept page with a diagram | The documentation check passes | pending |
| 9 | All suites, on this Mac and in `python:3.12-slim` | Counts in the outcome | pending |
| 10 | Independent verifier pass; `outcome.md`; roadmap rows; pull request | Both CI runs pass, every line read | pending |

How a model is laid out:

- One `.tla` file per model. Each protection the code has is a constant that can
  be switched off, so a weakened variant is a configuration, not a second file.
- Configurations are named by what the script expects: `<Model>.cfg` must pass;
  `<Model>.weak-<what>.cfg` and `<Model>.reach-<what>.cfg` must end in a broken
  rule; `<Model>.finding-<id>.cfg` is a rule that fails on the model of today's
  code.
