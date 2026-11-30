# Plan: bearer-mode-decision

Consumes: [spec.md](spec.md)

**Design summary.** Each service gets one new argument and one new comparison.
No new module, no shared helper: the two checks are three lines each and sit in
the two files that already decide the mode.

*Model gateway* (`components/gateway/gateway.py`). `create_app()` gains
`allow_bearer=False`. Right after the existing check that the nonce key and the
replay directory come together:

```python
dpop = dpop_nonce_key is not None
if dpop == allow_bearer:
    raise ValueError("Choose DPoP or Bearer mode")
```

`dpop == allow_bearer` is true in exactly the two refused rows of the spec's
table: neither chosen, and both chosen. The existing Bedrock rule (`if not dpop:
raise`) is untouched and still refuses Bedrock with `--allow-bearer`.
`main()` gains `--allow-bearer` and makes the same comparison before building
the app, so the reader gets the message naming both choices through
`parser.error` (exit code 2) instead of today's general "configuration invalid"
line.

*Authorization server* (`components/oauth-as/app.py`). `create_app()` gains
`allow_bearer=False`. With an exchange policy, the same comparison:
`(dpop_nonce_key is not None) == allow_bearer` raises. Without an exchange
policy, `allow_bearer` raises, next to today's rule that the nonce key needs a
policy. `main()` gains `--allow-bearer` on `serve` and repeats both rules with
`parser.error`.

*Tests.* The fixtures that build Bearer-mode services ask for the mode by name:
the `lab` fixture in `components/gateway/tests/conftest.py`, and the `app`
helper in `components/oauth-as/tests/test_exchange.py`. Every other place that
builds a service already passes the DPoP values or has no exchange policy, and
does not change. New tests call `create_app()` directly for the refused
combinations, and call `main()` with a patched argument list for the command
line, checking the exit code and the message. That is how the MCP gateway's
command line is already tested; nothing is started and no process is spawned,
so the Linux check for process-starting code does not apply.

Alternative that lost: a `mode` argument taking `"dpop"` or `"bearer"`. Cleaner
on paper, but it changes every DPoP call site and the quickstart's commands,
for a mode that is already unmistakable when the DPoP values are present.

No structural choice, so no decision record.

Plan approval is needed: this changes how the DPoP requirement is switched on.
Approved by the owner on 2026-11-29.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Authorization server: `allow_bearer` in `create_app()` and `--allow-bearer` on `serve`, with tests for neither, both, and the flag without an exchange policy, at both levels; the `app` test helper asks for Bearer by name | `oauth-as`, `gateway` and `broker` suites and the linter pass | **done** |
| 2 | Model gateway: the same, with tests for neither, both, and Bedrock with the flag, at both levels; the `lab` fixture asks for Bearer by name | `gateway` and `broker` suites and the linter pass | **done** |
| 3 | Show the checks are tested, each on its own, then restored: the comparison weakened so "neither" is accepted, then so "both" is accepted, in each service (four tries) | A test fails each time; results in `outcome.md` | **done** |
| 4 | Documentation: the Bearer sections of the two READMEs, `tokens-and-modes.md` with a diagram of the start-up choice, the authorization server walkthrough if it says otherwise, the capability map | Documentation check passes; no current document says leaving out the DPoP options gives Bearer mode | **done** |
| 5 | All suites, the linter and the documentation check; then the `verifier` agent tries to refute the result | Every suite listed with its counts and skips | **done** |
| 6 | Live lab run in a fresh clone under the home folder: the refusals, Bearer mode with the flag (`component_03_succeeded`, `component_04_succeeded`), DPoP mode (`component_05_succeeded`). The owner signs in to Keycloak | Output recorded in `outcome.md` | **done** |
| 7 | Roadmap row to `shipped`, pull request opened, every check line read | Pull request green; merge waits for the owner's word | **done** |

**Risks.**

- A call site that builds a Bearer-mode service was missed. Signal: a suite
  fails in unit 1 or 2 with "Choose DPoP or Bearer mode"; fix the call site.
- The live run needs the owner at the browser three times (one sign-in per
  probe), and the sign-in often needs a second try.
- The change log gets its 0.4.0 entry when the release is cut, not in this
  task. The spec's compatibility note has to be carried into it then; the
  outcome record will say so.
