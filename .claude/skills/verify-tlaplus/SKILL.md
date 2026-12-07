---
name: verify-tlaplus
description: Model checking for this project with TLA+ in Docker - write a rule that must hold in every order of events, describe the moving parts as a small model, and let a tool try every order. Use when adding or changing code whose correctness depends on timing (threads, tasks, several processes, a client that leaves), when asked to "verify with TLA+" or to run the models, or to re-check the models after a change to code they describe.
---

# Model checking with TLA+

Some defects need two things to happen in an unlucky order. Tests rarely hit
that order. A model checker does: you describe the moving parts as a small
model, and the tool (TLC) tries every order of events in it.

A model is a description of the code, written by a person. It can be wrong. So
nothing a model shows counts until a test on the real code shows the same.

## Where things are

- Rules, in plain words: `workflow/verification/tlaplus/rules.md`
- Models and their configurations: `workflow/verification/tlaplus/models/`
- Tests on the real code: `components/gateway/tests/test_gateway_orders.py`
- Deliberate changes those tests must notice: `workflow/verification/tlaplus/mutants.toml`

## Run everything

Docker must be running. Nothing is installed on the machine: the first run
builds an image from a pinned Java image and one pinned download, the TLA+
tools, checked against a SHA-256 in `scripts/Dockerfile`.

```bash
uv run python .claude/skills/verify-tlaplus/scripts/check.py
```

It prints one line per configuration and ends with a count. It takes about a
minute. Add part of a name to run only those (`check.py Replay`), and `--show`
to see the checker's own output, which includes the step-by-step trace when a
rule breaks.

The checker is not part of continuous integration. Rerun it when you change code
a model describes: each model's header names the functions.

## What a configuration's name says

| Name | The script expects |
| --- | --- |
| `Model.cfg` | Every rule in it holds. This is the code as it is |
| `Model.holds-<what>.cfg` | The same, under another setting |
| `Model.weak-<what>.cfg` | A protection is switched off, and a rule breaks |
| `Model.reach-<what>.cfg` | It claims a situation never happens, and the claim breaks |
| `Model.finding-<id>.cfg` | A rule that breaks on the model of today's code |

The last three are why a pass means something. A rule that no weakened model
breaks checks nothing. A model that cannot reach a purge, a full queue or a
client leaving mid-response passes every rule about them.

## Add a rule

1. **Write the rule in plain words** in `rules.md`, and commit it before the
   model. A rule written after the model tends to say what the model does.
2. **Read the code and everything it leans on.** For the leaving client the
   deciding facts were in the web server, not in this repository: it drops a
   write to a client that has left without an error, and it tells the watcher
   "disconnected" when a response is complete.
3. **Write the smallest model that could break the rule.** One `.tla` file. Its
   header names the functions it describes and lists what it leaves out. Every
   protection the code has is a constant that can be switched off.
4. **Write the configurations.** The main one, one `weak-` per protection, and
   one `reach-` per situation the rule is about. A variant is a copy of the main
   configuration with one line changed.
5. **Run it.** If a `reach-` configuration holds, the sizes are wrong or the
   model is: fix that first. The first replay model never purged a key in a call
   that was accepted, and passed everything.
6. **A rule that breaks on the model of today's code is a candidate.** Read the
   trace with `--show`, then write a test on the real code that follows it.
   - The test shows the same: it is a finding. Mark the test
     `xfail(strict=True, raises=AssertionError)`, name the configuration
     `finding-<id>`, and give it a roadmap row. Do not fix it in the same task.
   - The test does not: the model is wrong. Correct it and say so in the outcome.
7. **Show a test on the real code can fail.** Add the mistake, or the fix an
   expected failure waits for, to `mutants.toml` and run it with the mutant
   script of the `verify-properties` skill:

```bash
uv run python .claude/skills/verify-properties/scripts/mutants.py workflow/verification/tlaplus/mutants.toml
```

## What a pass says

In the model, at the sizes in the configuration, no order of events breaks the
rule. It does not say larger sizes are safe, and it does not say the model
matches the code. Say both whenever you report a pass.

A model is also coarser than the code. In the model of the leaving client, one
extra wait after the last write is enough to log a complete response as a
disconnect. On the real code one turn of the event loop is not enough and a
real wait is. The model errs on the side of reporting.

## Writing TLA+ for the checker

- Do not mix numbers and text in one set or sequence: the checker cannot compare
  them and stops with "unable to fingerprint".
- A bound in a set constructor cannot use another bound of the same constructor.
  Filter a product instead: `{c \in S \X S : c[1] # c[2]}`.
- Bookkeeping multiplies the states. Remember only what the configuration asks
  for (the replay model's `Track`), and clear a process's notes when it is done.
- A model that is meant to stop needs a step that does nothing once everything
  has ended, or the checker reports the end as a deadlock. Then a real deadlock,
  such as a worker waiting forever, still shows as one.
