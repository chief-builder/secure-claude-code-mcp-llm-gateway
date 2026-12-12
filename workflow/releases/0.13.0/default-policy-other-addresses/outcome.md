# Outcome: default-policy-other-addresses

Status: merged on 2026-12-12 (pull request 104).

A bug fix small enough that this page is its whole record: the problem, the
cause, the fix and the proof.

## The problem

The authorization server can be started without `--exchange-policy`. It then
issues no tokens and uses a built-in policy, `components/oauth-as/policy.json`.
Started that way with `--addresses FILE` naming another Keycloak address, it
stopped during start-up with "2B local key, CA, or policy configuration
invalid". That message names three things and not the one at fault, and nothing
was wrong with the keys or the certificate.

## Root cause

The built-in policy file is committed and names today's Keycloak address. At
start `load_local` in `components/oauth-as/foundation.py` requires the file to
equal the policy the program builds for itself, and since 0.12.0 that one is
built from the addresses in use. With another Keycloak address the two can
never be equal. The refusal is right; `create_app` then replaces its reason with
the general message, as it does for every start-up failure.

## The fix

The command line now refuses this combination before anything is read, with
its own message: `--exchange-policy is required with this Keycloak address: the
built-in policy names https://127.0.0.1:8080/realms/claude-security-lab`. It
ends with exit code 2, as the other refusals of the command line do.

The roadmap line offered a second cure: build the built-in policy from the
addresses. Not taken. The comparison with a committed file is a check on
accepted code, and with no policy the server issues nothing, so there is little
to gain from starting it on other addresses.

What does not change: how a policy is read or checked, and the general message
for every other start-up failure.

## How it was proven

All on 2026-12-11, offline.

- The cause, with the suites' second address set: the committed file no longer
  equals the policy the program builds.
- A new test starts the command line four ways with the web server replaced by
  a stand-in: today's Keycloak with no policy starts; another Keycloak with no
  policy is refused with a message that names `--exchange-policy` and today's
  address; another Keycloak with a policy starts, in each token mode. The
  refused case failed before the fix, when the command went on to start the
  server.
- The real command with the second address set and no policy printed the new
  message and ended with exit code 2.
- Suites on this Mac: mock-llm 27, mock-mcp 33, oauth-lab 143 (23 live skipped),
  oauth-as 267, gateway 660, broker 285 (22 hardware skipped), tools 185; lint and
  docs check pass. Only the authorization server suite was run again after the
  verifier pass, which added one test and two sentences to a README.
- The property tests' whole list of deliberate mistakes was rerun, because it
  names `app.py`: 253 of 253 caught, and again after the verifier pass. No entry was added: the new refusal is a clearer
  message for a start the server already refused, not a security check. The
  model checking list names none of the files changed.
- Not run: the three checks with the installed Claude Code and the Linux
  container run; nothing they cover changed. No live run: no accepted protocol
  behaviour changed.

## Widened once

The gateway and the MCP gateway have no built-in policy file. Their route and
tool policies are always given on the command line.

## Verifier pass, 2026-12-11

Verdict: holds. It reproduced the old behaviour with the real command, which
this record had not: `main`'s server with disposable keys and another Keycloak
address stopped with the general message and exit code 3, and this branch's
stopped with the new message and exit code 2. With today's Keycloak and the
other five addresses changed, both went on and behaved the same. It found the
built-in policy depends on the Keycloak address alone, and that a differently
spelled address is refused before the check is reached. With the check removed
one test failed, and with its condition inverted three. It left no process
running.

| Finding | Answer |
|---|---|
| No test read the committed policy file, so the file and the address the message gives could drift apart unnoticed | Fixed: a test compares the two |
| Both command-line tests replace the address constant, so none runs the command line against the real one | Accepted: a wrong constant would still be caught through the replaced name, and the verifier ran the real command |
| The README did not say that serving metadata only needs today's Keycloak address | Fixed: two sentences in `components/oauth-as/README.md` |
