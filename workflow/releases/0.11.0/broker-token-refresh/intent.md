# Intent: broker-token-refresh

Release: 0.11.0 · Roadmap line: broker-token-refresh ·
Capability: Local credential broker ("A session that goes on past five minutes, for
at most an hour")

**Problem.** A person who starts the broker with `--interactive` can work in Claude
Code for five minutes. Then the access token runs out, the broker has nothing to
offer for the next one, and the session ends. The authorization server accepts a
sign-in once for each target, so the broker cannot ask again. Five minutes is
enough to show that the lab works and too short to work in it.

**Who it is for.** The engineer or security architect trying the lab, and the
owner, who wants the lab to show how a real session is kept going without giving
up short-lived, key-bound tokens.

**Why now.** It is the theme of release 0.11.0 and has been on the backlog since
0.1.0. The owner decided how on 2026-12-09
([decision 0005](../../../decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md)):
Keycloak issues a refresh token bound to the session's DPoP key, and before a token
runs out the broker uses it to get a fresh ID token and exchanges that as it
exchanged the first. `signer-keycloak-endpoint` made the binding possible, and its
probe and [this task's probe](probe/README.md) settled what Keycloak really does.

**Success looks like.** One sign-in keeps an interactive session going for up to
one hour. Each token still lasts five minutes and is still bound to the key. A
person disabled at Keycloak loses the session within five minutes. When the
session ends, the broker says why. Claude Code still receives no gateway token, no
refresh token and no key.

**Constraints.** This changes an accepted check in the authorization server (a
sign-in is accepted once per target) and adds a secret to the broker's memory, so
the plan needs the owner's approval, each changed check is shown to be tested by
breaking it on purpose, and the task closes with a live lab run. Renewal runs
beside the requests Claude Code sends, so its correctness depends on timing.
