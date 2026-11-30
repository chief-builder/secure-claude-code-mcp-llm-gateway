# Outcome: bearer-mode-decision

Consumes: [spec.md](spec.md), [plan.md](plan.md)
Date: 2026-11-29

## What was built

- **Both services must be told their mode.** The authorization server
  (`components/oauth-as/app.py`, when it has an exchange policy) and the model
  gateway (`components/gateway/gateway.py`) start in DPoP mode when given the
  DPoP options, in Bearer mode when given the new `--allow-bearer`, and refuse to
  start when given neither or both. The refusal names both choices and exits with
  code 2.
- **The same rule one level down.** `create_app()` in each file takes
  `allow_bearer`, off by default, and raises an error for neither, both, or a
  value that is not exactly true or false.
- **Nothing else about either mode changed.** Tokens, checks, replies and log
  lines are as before.
- **Documentation.** The Bearer sections of the two READMEs, the capability map,
  and `docs/concepts/tokens-and-modes.md`, which gained a diagram of the start-up
  choice.

## Differences from the spec and plan

Two additions, both made after verification (see Verification):

- `create_app()` refuses a value for `allow_bearer` that is not a real true or
  false. Without this, passing "nothing" (`None`) built a Bearer-mode service.
- The shortened spellings Python's option parser accepts by default (`--allow`,
  `--al`, and on the authorization server `--a`) are switched off for both
  commands, so Bearer mode needs the whole word.

## Decided on the owner's behalf

- Switching off shortened options applies to every option of `gateway.py` and of
  `app.py serve`, not only the new one: `--dpop-nonce` in place of
  `--dpop-nonce-key`, for example, is no longer accepted. No document uses a
  shortened option.
- Three refusals at the gateway keep the general message they had before this
  task, "Gateway CA or disposable mock credential configuration invalid", with
  exit code 1: one DPoP option without the other, and the Bedrock backend with
  `--allow-bearer`. The spec asks for the message naming both choices only when
  no mode is given. They are refused and now tested; the wording was left alone.
- The live run used its own lab folder
  (`LAB_HOME=$HOME/secure-claude-lab/bearer-mode-run`, the documented override),
  so the setup block could not overwrite an existing `lab.env`.

## To carry into the release

The change log gets its 0.4.0 entry when the release is cut. It must say, under
"For someone running the lab": a command that starts the authorization server or
the gateway without DPoP options now fails until `--allow-bearer` is added, and
shortened option names are no longer accepted by those two commands.

## What was run

On the final code (commit `818d06f`), on this Mac, all offline:

| Check | Result |
|---|---|
| `oauth-as` suite | 98 passed |
| `gateway` suite | 176 passed |
| `broker` suite | 82 passed, 13 skipped (the hardware signer tests) |
| `oauth-lab` suite | 34 passed, 11 skipped (need a running Keycloak) |
| `mock-llm`, `mock-mcp`, `tools` suites | 27, 28 and 28 passed |
| Lint and documentation check | no problems |

Not run on Linux: the change starts no process. The new command-line tests call
`main()` in the test process with the server start replaced.

Live, on one Mac, from a fresh clone of the branch under the home folder, with
Keycloak, the mock model and a new set of lab keys, the services started with
the commands as the READMEs and the quickstart print them:

1. *Refusals.* The authorization server and the gateway, each started with
   neither mode and with both, printed the message naming both choices and exited
   with code 2. Nothing was listening on ports 8081 or 8082 afterwards.
2. *Bearer mode,* both services started with `--allow-bearer`. The authorization
   server's metadata did not advertise DPoP. `lab_exchange.py probe` printed
   `component_03_succeeded`; `lab_invoke.py` without `--dpop` printed
   `component_04_succeeded`. The gateway logged two `invocation_succeeded` lines.
3. *DPoP mode,* both services started with the quickstart's commands.
   `lab_invoke.py --dpop` printed `component_05_succeeded`. Each service logged
   one nonce challenge; the gateway logged two `invocation_succeeded` lines.

The owner signed in to Keycloak as the synthetic user for each of the three
probes, on the first attempt each time.

The three probes ran at commit `255b28e`. The two additions above came after.
On the final code, step 1 was repeated live, `--allow` was refused at the
authorization server as an unknown option, and both services were started again
in each mode and answered their health checks; the three probes were not
repeated.

## Checks shown to be tested

Each change was made on its own, the suite run, and the file restored. All 15
were caught, on the final code.

| Change | Test that failed |
|---|---|
| Authorization server `create_app()`: neither mode accepted | `test_a_token_mode_must_be_chosen_by_name` |
| The same: both modes accepted | the same |
| The same: `allow_bearer` accepted without an exchange policy | the same |
| The same: any value accepted for `allow_bearer` (verifier) | the same |
| Authorization server command line: neither accepted | `test_the_command_line_refuses_to_start_without_one_mode` |
| The same: both accepted | the same |
| The same: `--allow-bearer` accepted without `--exchange-policy` | the same |
| The same: shortened options accepted (verifier) | the same |
| Gateway `create_app()`: neither accepted | `test_a_token_mode_must_be_chosen_by_name` |
| The same: both accepted | the same |
| The same: any value accepted for `allow_bearer` (verifier) | the same |
| Gateway command line: neither accepted | `test_the_command_line_refuses_to_start_without_one_mode` |
| The same: both accepted | the same |
| The same: shortened options accepted (verifier) | the same |
| Gateway: Bedrock backend allowed in Bearer mode | `test_bedrock_backend_is_refused_in_bearer_mode` |

## Verification

An independent verifier agent ran the real commands with every combination of
the mode options, looked for environment variables and other entry points that
could select a mode, repeated ten of the weakenings above in its own copy, and
compared the documents with the code. The command lines held. It found:

1. *A value that is neither true nor false slipped through `create_app()`.*
   `allow_bearer=None` built a Bearer-mode service in both files. Not reachable
   from the command line, but exactly the "by leaving something out" case the
   task exists to close. Fixed, with tests.
2. *Shortened options selected Bearer mode,* for example `--al`. Fixed, with
   tests.
3. *The roadmap still said omission gives Bearer mode.* Its line for this task
   now describes what was built.
4. *This record did not exist yet* when the plan marked the weakening tries done.
   It does now, with the tries repeated on the final code.
5. *Some gateway refusals do not name the choices, and the plan's command-line
   test for Bedrock with the flag was missing.* The test was added, along with
   one for half a DPoP mode. The wording was left as it was; see "Decided on the
   owner's behalf".

Not verified by anyone: that the new Mermaid diagram renders on GitHub.
