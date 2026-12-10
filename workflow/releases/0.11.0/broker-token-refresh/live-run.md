# Live lab run: broker-token-refresh

Run on 2026-12-10 on this Mac, at commit `acdedd1`, from a fresh clone under the
home folder with a throwaway lab folder (`LAB_HOME` pointed away from
`~/secure-claude-lab`). The set-up blocks were taken by their text from
`docs/quickstart.md` and `components/gateway/README-mcp.md`. Real Keycloak 26.7.5
from this branch's realm file, the authorization server, both gateways, the mock
model and the mock tool server, the installed Claude Code 2.1.337, and the Secure
Enclave helper built from `SecureSigner.swift`. The owner signed in and typed.
Everything was stopped and deleted afterwards.

## Session 1: an interactive session kept alive

`broker.py` with `--mcp-gateway-ca`, `--secure-signer` and `--interactive`.

| Time | What happened |
|---|---|
| 08:41:33 | Sign-in as `synthetic-employee`; both tokens exchanged and checked. The screen says "This session ends at 09:41:33 at the latest, one hour after the sign-in." |
| 08:44:33, 08:47:34, 08:50, 08:53:34 | Four renewals, each three minutes after the last, logged as `session_renewed`. The first live exchanges of real Keycloak ID tokens under the new `jti` and `sid` rules |
| about 08:51 | A prompt typed after the third renewal: answered by the model, with a tool call through the MCP gateway (`mcp_request_relayed`, `invocation_succeeded`) |
| about 08:54 | A prompt typed after the fourth renewal: answered, again with a tool call |
| 08:56:34 | After the owner signed out at Keycloak (below): one `session_renewal_refused`, not tried again |
| 08:58:34 | The tokens from 08:53:34 expired. The broker stopped Claude Code and printed "This session is over: it could not be renewed, because the request was refused. Start the broker again for a new session." Shell prompt back, terminal usable |

The session lasted 17 minutes, against five before this task. Every proof, at
Keycloak, at the authorization server and at both gateways, came from the one
Secure Enclave key.

## Session 2: a second broker from the same browser

Started at 08:55:17 in a second terminal while session 1 was open, with the same
command. The browser still held the Keycloak sign-in, so this broker's ID token
names the same sign-in as session 1's, with a new Secure Enclave key. The
exchange was accepted and Claude Code started. This is the case the verifier
found refused before the record became per key.

## A sign-in ended at Keycloak

At about 08:56 the owner opened Keycloak's logout address in the browser and
confirmed. Each session's next renewal was refused once (session 1 at 08:56:34,
session 2 at 08:58:17), neither tried again, and each ended when the tokens it
held expired (08:58:34 and 09:00:17), under five minutes after the sign-out, with
the "refused" line and exit to the shell.

The plan said the synthetic person would be disabled by an administrator. The
lab's Keycloak has no administrator account, so the sign-in was ended by signing
out instead. Both are a refusal of the refresh by Keycloak; the disabled case was
seen against a real Keycloak in the [probe](probe/README.md).

## What the logs hold

The authorization server logged 12 `exchange_succeeded` (two targets, for the
sign-in and four renewals of session 1 and the sign-in of session 2) and no
refusal other than six nonce challenges. No log of the run, the broker's two, the
authorization server's, the gateways' or the mock services', contains a token
(searched for the start of a JWT) or the word "refresh".

## Not shown live

- The one-hour end: no session was run for an hour. The offline tests and the
  model cover it.
- The "could not be reached" and "signing helper failed" endings.
- A session after the computer slept.
