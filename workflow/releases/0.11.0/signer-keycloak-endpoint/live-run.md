# Live run: signer-keycloak-endpoint

Run on 2026-12-09 on the owner's Mac, in the local lab, from a fresh clone of the
task branch at commit `391c979` under the home folder. The lab's keys and
certificates were made by the quickstart's own set-up block in a throwaway folder
(`LAB_HOME` pointed away from `~/secure-claude-lab`). Keycloak 26.7.5 was started
by the quickstart's step 3, so it imported the realm file of this branch. The mock
model stood in for the model. Afterwards the services were stopped, Keycloak was
removed, and the lab folder, the clone and the built helper were deleted.

All of this is live, not offline. Nothing ran on AWS; the release's closing run
covers that.

## What was run and what happened

The owner signed in as `synthetic-employee` in the browser for the first run. The
later runs opened a browser tab each and Keycloak completed them from the browser's
existing session, as the owner confirmed.

| # | Command | Services' mode | Result |
|---|---|---|---|
| 1 | The quickstart's broker command (software key) | DPoP | `software_signer_selected`, `login_succeeded`, `exchange_verified`, `invocation_succeeded`, then `MOCK_OK — Local inference working`; exit 0 |
| 2 | The same with `--secure-signer`, the helper built in the clone as its README says | DPoP | `hardware_signer_selected`, `login_succeeded`, `exchange_verified`, `invocation_succeeded`, then `MOCK_OK — Local inference working`; exit 0 |
| 3 | `lab_invoke.py` without `--dpop` | Bearer | `component_04_succeeded`; exit 0. The gateway logged two `invocation_succeeded` |
| 4 | `lab_exchange.py probe` | Bearer | `component_03_succeeded`; exit 0 |
| 5 | `login.py` | — | `component_02a_login_succeeded`; exit 0 |

In runs 1 and 2 the authorization server logged a nonce challenge and
`exchange_succeeded`, and the gateway a nonce challenge and
`invocation_succeeded`, as the quickstart says to expect. Before the runs, the
quickstart's three health checks answered.

What these runs show: with the realm requiring a proof, every sign-in path of the
lab still signs in. In run 2 the proof Keycloak accepted came from the Secure
Enclave helper, which the offline and hardware tests cannot show together: the
hardware tests check the helper's proof with the lab's own verifier, not with
Keycloak.

What they do not show: that Keycloak refuses a sign-in without a proof, and that
its tokens name the key. Those are shown by the live Keycloak tests of unit 2 (17
passed against the same image), and, for the refusal, by the probe.

## Other checks of the whole, the same day

- All seven suites, offline: `mock-llm` 27 passed; `mock-mcp` 28 passed;
  `oauth-lab` 43 passed and 17 skipped (the live Keycloak tests); `oauth-as` 251
  passed; `gateway` 580 passed; `broker` 175 passed and 20 skipped (the hardware
  tests); `tools` 185 passed.
- The 17 live Keycloak tests: passed, in unit 2. The 20 hardware tests: passed, in
  unit 4, with a helper built from this branch.
- `uv run ruff check`, `uv run python tools/check_docs.py` and
  `shellcheck deploy/aws/*.sh`: passed.
- The three offline checks with the installed Claude Code
  (`manual_claude_check.py` with no option, `--mcp`, `--bedrock-mcp`): passed.
- `bash deploy/aws/rehearse.sh`, the AWS host's set-up in a container: `REHEARSAL PASSED`,
  675 checks. It sets the host up and checks it; it does not sign in at Keycloak, so
  it says nothing about the new realm setting on AWS.
- Not done: a run of the suite on Linux with Python 3.12. No code that starts
  processes changed.
- Not done: the new diagram was not rendered; it was written after the page's
  existing diagrams and is to be looked at on GitHub once the branch is pushed.
