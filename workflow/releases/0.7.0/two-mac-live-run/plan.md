# Plan: two-mac-live-run

Status: **done** (2026-12-06; see [outcome.md](outcome.md)). No spec: the roadmap line says what must be
shown. The owner runs every `aws` command, so nothing is created or billed without
the owner typing it; that stands in for a separate approval. It serves "Hosted
identity services" in `workflow/PRODUCT.md`.

One AWS host, used by two Macs at the same time. The run proves on AWS what the
three earlier tasks of 0.7.0 could only rehearse: the second synthetic user, the
second Mac's keys and address, and the removal of two unused services from the
host.

## Who does what

- **The owner, in the AWS console as an administrator:** replaces the lab user's
  policy with the current `deploy/aws/operator-policy.json` (it gained
  `iam:ListInstanceProfiles`), re-activates the lab user's access key, and reads
  the bills.
- **The owner, at the first Mac's prompt:** runs short scripts that Claude writes
  into the session's folder under `~/secure-claude-lab`. Each is assembled from
  the blocks of `deploy/aws/README.md`, found by their text, plus the few extra
  checks below. Each writes what it printed to a log beside it.
- **The owner, at the second Mac:** follows the README's section "A second Mac" by
  hand, as a second person would, from a clone of the same public commit. This is
  the first time that section is followed by someone at another machine. A few
  extra probes come as one short script that Claude writes and the owner carries
  over with the host's address; its output is carried back.
- **Claude, on the first Mac:** everything without `aws` in it. The session's
  keys, the tunnel, the health checks, the broker, the probes, and reading the
  host as its administrator.

The host clones the public commit `main` points at. On the first Mac all work is
done from a fresh clone of it under the home folder, so the README that is
followed is the published one.

## The session, in order

One stack named `secure-claude-lab`, created with an administrator's key and with
the second Mac's three values. About an hour; the host turns itself off after
three.

**Before the stack.** Who the CLI is signed in as; that no stack exists; and the
seven nothing-left lines, which must print nothing. The last of them is the first
use of the new listing permission.

**1. The second Mac's values.** On the second Mac: step 1 and the "for the owner"
block. The folder is carried to the first Mac and the tunnel key's fingerprint
is compared on both.

**2. Create the host.** Steps 1 to 3 on the first Mac. Watched for:

- The stack is created with a second Mac given. That alone shows the image has
  `python3` where `host-setup.sh` looks for it, and that removing the two services
  works on the real image: set-up stops if either fails.
- If both Macs share one public address, the stack has one firewall rule for port
  22; if not, two. Whichever applies is read from AWS and recorded.

**3. Both Macs connect.** Step 4 on each: the tunnel, the four certificate files,
the four health checks. The second Mac compares the host's fingerprint first.

**4. Two users at once.** Both brokers are started and both sign-in pages are open
at the same time: `synthetic-employee` on the first Mac, `synthetic-analyst` on
the second. Expected:

- First Mac: `MCP tools: mcp__lab__lab_echo`, then `MOCK_TOOL_OK`.
- Second Mac: `MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo`, then
  `MOCK_TOOL_OK`.
- On the host, the MCP gateway's audit lines name `synthetic-gateway-subject-01`
  for one run and `synthetic-gateway-subject-02` for the other, and the times of
  the two runs overlap.
- The SSH server's log names two different keys for the two connections.

**5. A key belongs to a Mac, not to a person.** Each Mac signs out at Keycloak's
logout address and the users swap: the analyst signs in on the first Mac and gets
two tools, the employee on the second and gets one. The same keys, the other
user, and it works. That is the design, shown plainly.

**6. A token works only with the key it was issued to.** On the first Mac, a short
probe signs in, receives a model token bound to one proof key, and calls the
gateway twice: with that key (expected: answered), and with a second, freshly
made key (expected: 401, `DPoP error="invalid_token"`). The probe reuses the
functions of `components/gateway/lab_invoke.py` and is kept in this folder as
`wrong-key-probe.py`, so the record shows exactly what was sent. It is run on one
Mac: the gateway sees a key, not a machine, so carrying a token to the other Mac
would show nothing more.

**7. Inside the host, as its administrator.** What `host-unused-services` changed:

- Neither package is installed; no process runs under the agent's name.
- The SSH server asks no program for keys, for the tunnel user, the administrator
  and root.
- The tunnel user's key file holds two lines, each with every limit.
- The launch template carries the tag `project`: with the stack up, the two new
  nothing-left lines print the launch template and the instance profile. After
  deletion they print nothing.

**8. Reachability from a second device** (owed since 0.2.0). With the tunnels and
a broker up:

- From the second Mac to the first Mac's address on the local network, and the
  other way round: ports 8080 to 8083, 8090, 8766 and the broker's own port.
  Expected: refused, because every listener is on `127.0.0.1`. Needs both Macs on
  one local network.
- From either Mac to the host's public address on ports 8080 to 8083 and 8090.
  Expected: no answer.

**9. An address that is not allowed.** The second Mac moves to another network,
for example a phone's hotspot. Expected: port 22 gives no answer, and the first
Mac's tunnel is untouched. Then the owner changes `SecondAddress` to the new
address with the README's `update-stack` command, written as its paragraph on the
second Mac's address says. Expected: the second Mac's tunnel opens again and a
health check passes. If the two Macs started behind one router, this also turns
one firewall rule into two, so both cases the verifier of `second-mac-on-the-host`
asked about are seen in one stack.

**10. Delete.** The stack, the seven nothing-left lines, and the session's files
on both Macs.

**After.** The owner makes the access key inactive again and reads, in the
billing console, what the 0.5.0 and 0.6.0 runs cost and the November 2026 bill
for the 0.2.0 run. This run's charge appears a day later.

## If a step fails

- *A permission is refused:* the error names it. Stop, delete what exists, change
  `operator-policy.json` on this branch with its test, have the owner replace the
  policy in the console, and go on.
- *The host's set-up does not finish:* the stack rolls back. Create it again with
  `--disable-rollback` as the README's "If creation fails" says, and read the
  set-up log with the administrator's key, which this run has anyway. A fault in
  `host-setup.sh` is fixed on this branch, rehearsed, and merged before the next
  try, because the host clones a public commit.
- *A README step does not work as written on the second Mac:* note it, work round
  it, and correct the README on this branch.

Every such change is listed in the outcome.

## Not in this run

- Bedrock. Nothing about it changed in 0.7.0, and the switch cannot be undone on
  a host.
- `--secure-signer`. Nothing about the signer changed.
- The two checks the owner keeps for later (a debugger-recovered token, and
  signing during screen lock).

## Cost

One host for about an hour at about 5 cents an hour, and no Bedrock request: a
few cents.

## What is written afterwards

`outcome.md` with what was seen at each step; the README's and the root README's
"has not yet been run on AWS" notes replaced by what was found; the second-device
line taken off the root README's list of checks not completed; the roadmap row;
anything found and not fixed, filed. An independent verifier reads the branch
before the pull request.
