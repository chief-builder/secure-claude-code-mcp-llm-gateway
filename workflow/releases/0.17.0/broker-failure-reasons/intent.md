# Intent: broker-failure-reasons

Release: 0.17.0 · Roadmap line: `broker-failure-reasons` ·
Capability: Local credential broker

**Problem.** When the broker stops before or around a session, it prints
`session_failed` and no reason. A client key it refuses, Keycloak being down, a
gateway being down and certificates that have run out all look the same, so a
person has to try each in turn. `broker-failure-map` ran three of these and saw
the same two lines each time. The pages can only list guesses.

**Why now.** It is the last task of 0.17.0. The next release runs long sessions
with real models on a paid AWS host, where looking for a cause costs money.

**Success looks like.** The person reads one line that says what stopped the
broker and, where there is one, what to do. Nothing secret, and nothing a server
sent, can appear in it.

**Constraints.** No check of a key, a token or the local boundary changes: the
broker refuses exactly what it refused before, and says why.
