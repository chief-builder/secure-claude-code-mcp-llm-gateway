# Outcome: second-synthetic-user

Consumes: [spec.md](spec.md)
Date: 2026-12-03

## What was built

The lab has a second synthetic user, `synthetic-analyst`. No component's code
changed: the authorization server and the MCP gateway already handled several
users, and only the lab's set-up wrote one.

- `components/oauth-lab/realm.json` holds the second user, with a fixed ID.
- The quickstart's set-up block, the MCP gateway README's set-up block and
  `deploy/aws/host-setup.sh` write both users: each mapped to a gateway identity
  of their own, both allowed MCP tokens, the first user with `lab_echo` and the
  second with `lab_echo` and `lab_add`.
- A new page, `docs/concepts/two-users.md`, with a diagram of what tells the two
  apart. The READMEs that named the one user name both.

## Differences from the spec

- **The two brokers ran one after the other, not at the same time.** Every broker
  listens for Keycloak's answer on the same local port, so only one sign-in can
  be waiting on one Mac, and a broker's run ends seconds after it. Both runs used
  the same six running services without a restart between them. Two users
  signed in at the same moment is left to `two-mac-live-run`.
- **"Use a private window" was wrong.** The broker opens the default browser
  itself, where an existing session answers at once. What works is signing out at
  Keycloak's logout address first. The new page says that.
- **The second user's tool line reads `mcp__lab__lab_add, mcp__lab__lab_echo`,**
  in that order, not the order the spec wrote.

## What was run

Offline, on the final branch: sign-in 34 passed and 13 skipped (need Keycloak);
authorization server 110 passed; gateway 260 passed; broker 135 passed and 15
skipped (need the hardware signer); tools 156 passed; lint and the documentation
check clean. The mock model and mock tool server did not change and were not
rerun.

**New tests.**

- The exchange: two users each receive a model token and an MCP token under
  their own mapped identity, and a third person is refused.
- The MCP gateway: each identity lists its own tools, the second calls `lab_add`,
  the first is refused it, and the audit line names the second user.
- The live Keycloak suite: each user signs in and the ID token carries that
  user's own ID.
- `tools/tests/test_lab_users.py`: the realm, the quickstart's block, the MCP
  README's block, the host script and the rehearsal's expected policy agree on
  the two users, and the documented tool policy is loaded by the gateway's own
  loader.

**Checks tried on the new tests.** Each was made and the named test failed:

1. The exchange made to give every user the first user's identity.
2. The MCP gateway made to give every user every listed tool.
3. The MCP gateway made to give every user the first user's tools.
4. Fourteen broken copies of the five files, inside `test_lab_users.py` itself:
   the second user renamed to the first, given the first's ID or a real-looking
   address; mapped to the first's identity or left out, in the quickstart, the
   host script and the expected policy; the two tool lists swapped, the second
   user's list removed or shortened.

**Rehearsal.** `bash deploy/aws/rehearse.sh` with the changed host script:
`REHEARSAL PASSED`, including the two changed checks of the policies.

### Live local run

From a fresh clone of the branch at `f1a3202`, the set-up blocks pasted into an
interactive shell, the six services started with the documented commands.

- With Keycloak running, the sign-in suite ran all its tests: 47 passed, none
  skipped, the two new ones among them.
- The lab's policy files held both users as the table in the spec says.
- **First run, signed in as `synthetic-employee`:** `MCP tools:
  mcp__lab__lab_echo`, then `MOCK_TOOL_OK`.
- The owner signed out at Keycloak's logout address.
- **Second run, signed in as `synthetic-analyst`:** `MCP tools:
  mcp__lab__lab_add, mcp__lab__lab_echo`, then `MOCK_TOOL_OK`.
- The MCP gateway's log held `discovered`, `tools_listed` and `tool_called` once
  under `synthetic-gateway-subject-01` and once under
  `synthetic-gateway-subject-02`. The authorization server logged four successful
  exchanges and the model gateway four successful calls; the model gateway's log
  named no user.

Not run live: a call to `lab_add` by either user (the mock model asks only for
`lab_echo`; covered offline), and the AWS host with two users.

## The verifier's pass

An independent verifier agent ran the documented blocks' code through the real
loaders, tried five ways of mixing the two users up in the code (all caught), and
checked the new page sentence by sentence. It found no way for one user to get
the other's identity or tools. Its findings:

1. *No test held the authorization server's refusal of a policy that maps two
   users to one identity,* which the new page states. A test now does, for that
   and three other bad mappings; removing the check makes it fail.
2. *The two test clients, `lab_invoke.py --mcp` and `lab_exchange.py probe`,
   expect the first user and fail for the second,* with nothing saying why when
   the browser is still signed in. Both READMEs and the new page now say so.
   The clients were not changed.
3. *`test_lab_users.py` read the blocks' arguments but not what their code does
   with them.* It now runs the quickstart's and the MCP README's own code and
   checks the policy they write; two more broken copies were added, fourteen in
   all. The host script's code is held by the rehearsal, which continuous
   integration runs.
4. *Three stale sentences:* the quickstart's step list, the count of skipped
   live tests in `workflow/PROJECT.md` (13, not 11), and an example in the
   authorization server's README. Corrected.

Afterwards the services and Keycloak were stopped, and the lab's files and the
clone removed.
