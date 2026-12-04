# Spec: second-synthetic-user

Status: **proposed** (2026-12-03)

Intent and spec in one page: the problem is small and already stated on the roadmap.

## The problem

The lab has one user, `synthetic-employee`. Every token the lab has ever issued
names that one person, so nothing shown so far proves that the services tell two
people apart: that each person's tokens carry their own identity, and that the MCP
gateway gives each person their own tools. Release 0.7.0 puts two people on one
AWS host, and this is its first step, done where it is cheapest to prove: the
local lab.

It serves the capability "Sign-in and token issuance" in `workflow/PRODUCT.md`.

## What already works

The code needs no change. The authorization server's exchange policy is a list of
users, each mapped to the identity the gateways see, and it already refuses a
policy where two users map to the same one. The MCP gateway's tool policy is a
list of tools per mapped identity. Only the lab's set-up writes one user into
each.

## Behavior

**A second user in the realm.** `components/oauth-lab/realm.json` gains
`synthetic-analyst`, with the same password as the first user,
`synthetic-local-only`, a made-up name and an `example.invalid` address, and a
fixed ID, as the first user has.

**Both users in every policy the set-up writes.**

| | `synthetic-employee` | `synthetic-analyst` |
|---|---|---|
| Identity the gateways see | `synthetic-gateway-subject-01` (unchanged) | `synthetic-gateway-subject-02` |
| May have model tokens | yes | yes |
| May have MCP tokens | yes | yes |
| Tools at the MCP gateway | `lab_echo` | `lab_echo` and `lab_add` (the owner's choice, 2026-12-03) |

This is written by three places, which all change the same way: the quickstart's
set-up block, the MCP gateway README's set-up block, and
`deploy/aws/host-setup.sh` (with the rehearsal's expected copy of the policy).

**What a person sees.** Signed in as `synthetic-analyst`, the broker's MCP run
prints `MCP tools: mcp__lab__lab_echo, mcp__lab__lab_add` where the first user's
prints `mcp__lab__lab_echo` alone. Both end in `MOCK_TOOL_OK`, because the mock
model asks for `lab_echo`. The MCP gateway's audit lines name
`synthetic-gateway-subject-02` for the second user's calls.

**Two people on one Mac share a browser.** Keycloak remembers who signed in, so a
second broker started in the same browser is signed in as the first user without
asking. The documentation says to use a private window, or sign out, to be the
other user. On two Macs this does not arise.

**What does not change.** Any component's code. The first user, its ID, its mapped
identity and its tools. An existing lab folder keeps working for the first user;
its policy files do not know the second, who is refused there until a new lab is
created.

## Scope

- `components/oauth-lab/realm.json`; the two set-up blocks in `docs/quickstart.md`
  and `components/gateway/README-mcp.md`; `deploy/aws/host-setup.sh` and
  `deploy/aws/expected/exchange-policy.json`.
- Tests: the live Keycloak suite signs in as each user and checks each ID token's
  subject; the exchange suite shows two users each mapped to their own identity
  and never to the other's; the MCP gateway suite shows each identity getting its
  own tool list and the first refused `lab_add`.
- Documentation: where the READMEs name the one user, and a diagram under
  `docs/concepts/` of two users reaching one set of services.

## Non-goals

- A second Mac, a second client key or a second tunnel key. That is the next
  task, `second-mac-on-the-host`.
- Printing a token's subject from any lab tool, or logging it in the model
  gateway. The model gateway's log carries event names and request IDs only, by
  the project's rule; that the model token carries the right subject is shown by
  tests, not by a log line.
- Roles, groups or any way to manage users. The two users are fixed in files.
- A different password per user. Both are synthetic and local.

## How it is proven

- Offline: the tests above, each shown to fail when the thing it holds is broken
  (the second user's mapping removed, the two tool lists swapped, the two users
  mapped to one identity).
- The host rehearsal, since the host script changes.
- A live local lab from a fresh clone: two brokers, one per user, running at the
  same time against the same six services. The owner signs in twice, once as each
  user. Expected: the two `MCP tools:` lines differ as above, both end in
  `MOCK_TOOL_OK`, and the MCP gateway's log holds calls under both identities.
- Not here: the AWS host with two users. That is `two-mac-live-run`.

## Acceptance criteria

- [ ] A lab created with the documented blocks lets both users sign in, and each
      gets model and MCP tokens under their own identity.
- [ ] The second user's tool list is `lab_echo` and `lab_add`; the first user's is
      `lab_echo`, and a call to `lab_add` by the first user is refused.
- [ ] Neither user can obtain a token carrying the other's identity: shown by
      tests on the exchange.
- [ ] The first user's ID, mapped identity and tools are unchanged, and a lab
      folder made before this change still works for the first user.
- [ ] The host rehearsal passes with the changed host script.
- [ ] The live local run with both users at once, recorded in the task's record.
- [ ] The checks tried on the new tests are listed in the record.
- [ ] An independent verifier pass, with its findings answered in the record.
- [ ] The documentation names both users and says how to be the second one, and
      the docs check passes.
