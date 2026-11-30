# Spec: bearer-mode-decision

Consumes: [intent.md](intent.md)
Status: **approved** (2026-11-29)

**How it works today.**

| Service | DPoP mode when | Bearer mode when |
|---|---|---|
| Authorization server (`components/oauth-as/app.py serve`, with `--exchange-policy`) | `--dpop-nonce-key` is given | it is left out |
| Model gateway (`components/gateway/gateway.py`) | `--dpop-nonce-key` and `--dpop-replay-dir` are given | both are left out |

The same holds one level down: `create_app()` in each file takes the DPoP values
as optional arguments and builds a Bearer-mode service when they are missing.
The gateway already refuses to trust an authorization server whose mode differs
from its own, and refuses the Bedrock backend without DPoP. The MCP gateway and
the broker have no Bearer mode. The authorization server started without
`--exchange-policy` has no token endpoint, so it has no mode at all.

**Behavior.**

*A new option, `--allow-bearer`, on both services.* Each must be told its mode:

| Started with | Authorization server (with `--exchange-policy`) | Model gateway |
|---|---|---|
| DPoP options only | DPoP mode, as today | DPoP mode, as today |
| `--allow-bearer` only | Bearer mode, as today's default | Bearer mode, as today's default |
| Neither | refuses to start | refuses to start |
| Both | refuses to start | refuses to start |

- The refusal for "neither" is one line on standard error that names both
  choices, for example: `Choose a mode: give --dpop-nonce-key for DPoP, or
  --allow-bearer to issue tokens that are not tied to a key`. The exit code is
  not zero and nothing listens on the port.
- On the authorization server, `--allow-bearer` without `--exchange-policy` is
  refused, the same way `--dpop-nonce-key` without it is refused today. Without
  `--exchange-policy` the server starts as it does today, with no mode.
- On the gateway, the Bedrock backend with `--allow-bearer` is refused, as the
  Bedrock backend without DPoP is today.
- The rule is enforced in `create_app()` as well as on the command line: an
  `allow_bearer` argument that defaults to off, and an error when neither or both
  modes are asked for. So code that builds a service, tests included, cannot get
  Bearer mode by leaving an argument out either.

Once a service is running, nothing about either mode changes: the same tokens,
the same checks, the same replies and log lines.

*Documentation.* The Bearer sections of the authorization server and gateway
READMEs show `--allow-bearer` in their commands and say what it is for.
`docs/concepts/tokens-and-modes.md` says the mode is chosen by name and that
neither service starts without a choice, updates the "Started with" row of its
table, and gains a small Mermaid diagram of the start-up choice.
`docs/concepts/authorization-server-walkthrough.md` is checked for the same
statement. The capability map and the roadmap are updated.

**Scope.** The start-up code in `components/oauth-as/app.py` and
`components/gateway/gateway.py`, their tests and test fixtures, the documents
above.

**Non-goals.**

- Removing Bearer mode, or changing anything it does once running.
- The probes. `lab_exchange.py probe` and `lab_invoke.py` without `--dpop` are
  clients; they follow whatever mode the services are in and stay as they are.
- A warning printed at start-up or on each request in Bearer mode. The option's
  name already says what was chosen.
- The MCP gateway, the broker, the Secure Enclave signer and the quickstart: all
  DPoP only already, none changes.
- The designs and records under `docs/component-NN/` and old task folders. They
  describe starting Bearer mode without an option; they are frozen history.

**Other requirements.**

- Compatibility: this breaks a command that used to work. Anyone starting the
  services in Bearer mode from an older copy of the READMEs gets the refusal and
  its message. The change log entry for 0.4.0 says so.
- Security: the default must fail closed. No environment variable or other
  second way to reach Bearer mode.

**Acceptance criteria.**

- [ ] Each service, built with no DPoP values and without `allow_bearer`, raises
      an error; built with both, raises an error. (Offline tests, both services.)
- [ ] Each command line, run with neither choice, exits with a non-zero code and
      a message naming `--dpop-nonce-key` and `--allow-bearer`; run with both,
      exits with a non-zero code. (Offline tests that run the real command.)
- [ ] The authorization server refuses `--allow-bearer` without
      `--exchange-policy`, and still starts with neither when `--exchange-policy`
      is absent. The gateway refuses the Bedrock backend with `--allow-bearer`.
      (Offline tests.)
- [ ] Every existing Bearer-mode and DPoP-mode test still passes, the Bearer ones
      now asking for the mode by name.
- [ ] Shown to be really tested: with the "neither" check removed from the
      authorization server, a test fails; the same for the gateway; with the
      "both" check removed from each, a test fails. Each tried on its own and
      restored, results in the task's record.
- [ ] All suites, the linter and the documentation check pass. Reported with
      which were offline and which were live, and which tests skipped.
- [ ] Live lab run from a fresh clone: both services refuse to start with neither
      choice; with `--allow-bearer`, `lab_exchange.py probe` prints
      `component_03_succeeded` and `lab_invoke.py` prints
      `component_04_succeeded`; with the DPoP options, `lab_invoke.py --dpop`
      prints `component_05_succeeded`. Recorded in the task folder.
- [ ] No current document tells a reader that leaving out the DPoP options gives
      Bearer mode.

**Open questions.** None.
