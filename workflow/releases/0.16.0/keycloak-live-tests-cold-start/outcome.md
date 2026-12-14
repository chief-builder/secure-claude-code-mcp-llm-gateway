# Outcome: keycloak-live-tests-cold-start

Status: closed as not reproduced on 2026-12-14, by the owner's choice. No code changed.

## The report

In the 0.13.0 release checks, the first run of the sign-in suite after Keycloak
had started failed twice, in different tests. The second failure was a request
that passed the five-second limit of the client the live tests use (`tls_client`
in `components/oauth-lab/oidc.py`). The first failure's output was not kept. Five
runs on a warm Keycloak passed. The task was to warm Keycloak up before the tests
or give the first request more time.

## What was tried

All on 2026-12-14, on the owner's Mac, with Keycloak 26.7.5 started by
`components/oauth-lab/compose.yaml` and throwaway certificates. Each try brought
Keycloak up with nothing kept from before, waited for it exactly as the
quickstart does, ran the tests the moment it answered, and brought it down.
Docker had 4 CPUs and 8 GB.

| Fresh starts | Keycloak's CPU limit | Tests run at once | Result | Slowest test |
|---|---|---|---|---|
| 3 | none | the 23 live tests | 23 passed, in 1.7 to 1.9 seconds | 0.27 s |
| 4 | none | the whole suite | 166 passed, in 4.1 to 4.4 seconds | 0.26 s among the live tests |
| 1 | 1 CPU | the 23 live tests | 23 passed in 3.3 seconds | 0.47 s |
| 1 | 0.5 CPU | the 23 live tests | 23 passed in 20.5 seconds | 2.70 s |
| 1 | 0.35 CPU | the 23 live tests | 23 passed in 26.4 seconds | 3.59 s |

Ten fresh starts, no failure. A test makes several requests, so no single
request came near five seconds. With 0.25 of a CPU Keycloak did not finish
starting in the six minutes the try waited.

The CPU limit stood in for a busy Mac: it was set on Keycloak's container, so
nothing loaded the Mac itself.

## What it shows

- A fresh Keycloak is slower than a warm one: at 0.35 of a CPU the same 23
  tests took 26.4 seconds fresh and 14.7 seconds run again straight after.
- That alone does not fail a test. The roadmap line and the pitfall in
  `workflow/PROJECT.md` both said it did; the pitfall now says what was
  measured.
- What differed in 0.13.0 is not known. Both failures came during release
  checks, when the Mac was running other suites. Something that held Keycloak or
  Docker up for some seconds would explain a single request past its limit, and
  a fresh Keycloak, being slower, leaves less room for it. That is a guess.

## Why no fix

The bug-fix playbook asks for a reproduction before a fix. A warm-up before the
live tests, or a longer limit, would be cheap, and nothing here shows that
either would have prevented the two failures. The owner chose to close the task.

## What would reopen it

A failing run with its whole output kept: which test, which request, and how
long the run had been going. The pitfall in `workflow/PROJECT.md` asks for
that.

## Not done

No independent verifier pass: no code and no documented procedure changed. The
throwaway certificates made for the tries were removed.
