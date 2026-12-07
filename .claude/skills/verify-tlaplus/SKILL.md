---
name: verify-tlaplus
description: Model checking for this project with TLA+ in Docker - write a rule that must hold in every order of events, describe the moving parts as a small model, and let a tool try every order. Use when adding or changing code whose correctness depends on timing (threads, tasks, several processes, a client that leaves), when asked to "verify with TLA+" or to run the models, or to re-check the models after a change to code they describe.
---

# Model checking with TLA+

The method is written in full once the first run is done. Until then: the rules
are in `workflow/verification/tlaplus/rules.md` and are committed before any model.
