# Plan: two-host-stack

Consumes: [spec.md](spec.md) · [the trial's result](trial/README.md#result)
Status: draft — needs the owner's approval before any build, because it settles
how trust passes between the hosts

## Design summary

**No new key.** Every key is made where `host-setup-by-role` put it and read by
the same user. This task changes only how the identity host's two public pieces
reach the gateway host: through the stack, in the way the trial showed to work.

**What the stack makes, in order.**

| # | Resource | Notes |
|---|---|---|
| 1 | Two security groups | Identity: SSH from the laptops' addresses. Gateway: the same, and SSH from the identity group |
| 2 | The role and its instance profile | As today. Attached to the gateway host only |
| 3 | A wait condition and its handle | Where the identity host's message arrives. Waits 20 minutes |
| 4 | The identity host | Start-up data: the laptops' public keys, the gateway host's future address, the handle's web address. Runs `host-setup.sh identity` |
| 5 | The gateway host | Made when the wait condition has a success. Start-up data: the laptops' tunnel keys and the message as base64. Runs `host-setup.sh gateway`. Signals the stack itself, as today's one host does |

Two new parameters, both public: `SubnetId` (a default subnet) and
`GatewayAddress` (one private address in it), worked out by a command in the
guide as in the trial. Both hosts are made in that subnet. The optional
administrator's key goes on both hosts, as on the one host today.

**The message.** One line of text, as in the trial:
the file `link-key.pub`, then `|`, then the base64 of `as-ca.pem`. About 1,600
characters. The identity host's start-up script builds it from the host's
public folder when `host-setup.sh identity` has succeeded and sends it with
`cfn-signal`; when the set-up failed it sends a failure with no data, and the
stack removes everything.

**What the gateway host does with it.** `host-setup.sh gateway` takes one
input, `IDENTITY_PIECES`, in place of today's `LINK_PUBLIC_KEY` and `AS_CA`: the
base64 of what the stack keeps, `{"pieces":"…|…"}`. Before anything is made it
is held to its exact form: valid base64; JSON with the one name `pieces`; a
text value of at most 8,000 characters with exactly one `|` and something on
each side. The two parts then go through the checks the script already has: one
plain SSH public key, one certificate that signs itself. One input form only,
so the rehearsal hands the pieces over the way the stack does and nothing else
is accepted.

**Where the limits are held.**

| Limit | Held by |
|---|---|
| The message cannot run as a command on the gateway host | The template: it enters the start-up script only as `Fn::Base64` of the wait condition's data; an offline test pins this, and both start-up scripts whole by checksum |
| The message is the expected form | `host-setup.sh`, before anything is made; rehearsal checks with damaged forms |
| The gateway host is made only from a successful identity host | The template: its start-up data needs the wait condition's data; an offline test |
| Only the gateway host has the role | The template; an offline test |
| Each host's port 22 is open only to whom it should be | The template; offline tests for each rule and each group |
| No private key in a parameter, start-up data or output | The parameters' patterns and the pinned scripts, as today |

**Alternatives that lost.** Keeping `LINK_PUBLIC_KEY` and `AS_CA` as inputs and
unpacking the message in the template's start-up script: the unpacking would
run as root on a live host only, where the rehearsal cannot see it. Two wait
conditions, one for each piece: twice the moving parts for the same result. A
store in the account and a network of the lab's own: the spec's questions 1
and 2.

## Units

Each ends in a check and a commit. The rehearsal needs Docker (`colima start`,
and `colima stop` afterwards if it was started for this).

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | The trial. Written, run by the owner, result recorded | All four answers yes, in [trial/README.md](trial/README.md#result) | **done** |
| 2 | `host-setup.sh gateway` takes `IDENTITY_PIECES` and holds it to its form. The rehearsal's two-host run builds the message from the identity container's public folder with the same line the template will use, and hands it over as base64 | The two-host run passes with the existing checks; new checks: not base64, not JSON, another name, a second name, no `\|`, two `\|`, an empty side, over 8,000 characters are each refused before anything is made; the two one-host runs pass with no expected file changed; `shellcheck` clean | pending |
| 3 | The template makes two hosts, as in the table above. `tools/tests/test_deploy_template.py` is rewritten for two hosts: its list of rules, and its list of deliberate breaks with at least one break for each rule in "Where the limits are held". `test_operator_policy.py` runs against the new template; the policy file is not edited | The `tools` suite passes; every deliberate break is caught; a test shows the template's message line and the rehearsal's are the same text | pending |
| 4 | The guide for a Mac, `deploy/aws/README.md`: the parameter block (subnet and address), creating, checking two hosts' SSH identities, two tunnels, the gateway host's public files at local port 8091, looking at a host, deleting, a failed creation, and the commands that change an address or the models, which must name every parameter. `bedrock.md` and `maintaining.md` name the gateway host | The tests that read the guide's blocks pass for one laptop and two; the blocks that need no AWS are pasted into an interactive shell; a list of the blocks that need AWS, not run | pending |
| 5 | The other laptops: `README-windows.md` and `second-mac.md`, two addresses and two tunnels. The `HOST-ADDRESS` placeholder keeps its form | Docs check; the Mac blocks that need no AWS pasted; the Windows blocks read against the Mac's, and listed as not tried on Windows | pending |
| 6 | Explaining: the section "The two roles of the set-up script" rewritten for a stack that makes both; `docs/concepts/servers-on-aws.md` with a diagram of the stack's order and what passes, marked "not yet run on AWS"; "wait condition" in the glossary; the list of last runs gets the trial and says the two-host steps are not yet run; `workflow/PRODUCT.md` | Docs check; the diagram renders | pending |
| 7 | Show the new checks can fail. For each new check in `host-setup.sh`, weaken it, see a rehearsal check fail, restore the file. The template's rules are covered by unit 3's breaks | A table in the task's record: what was weakened, which check failed. Any that nothing catches gets a check | pending |
| 8 | Whole: the full rehearsal on this Mac, `shellcheck`, the `tools` suite, lint, docs check; push and read every CI line, `host-rehearsal` among them; an independent verifier pass, findings answered in the record | All green; the verifier's findings answered | pending |
| 9 | Ship: outcome record, notes distilled, roadmap row to shipped, pull request | The owner's word to merge | pending |

## Risks

- **The real template differs from the trial in ways only AWS can judge.** The
  trial's hosts had no launch template, no role and no administrator's key.
  A host that takes its subnet, address and security group itself and the rest
  from a launch template is described by AWS's pages and was not tried. To keep
  the difference small, the gateway host's subnet, address and security group
  are set where the trial set them. The first real create is in
  `two-host-live-run`; if AWS refuses, the error names the property, and that
  task's first sitting is planned as the one that may fail.
- **The guide on `main` is not run on AWS until `two-host-live-run`.** Agreed in
  the spec's third answer. The list of last runs says so.
- **The one-host form changes by accident.** The existing expected files are
  the guard; they are not edited.
- **The rehearsal's message line and the template's drift apart.** A test holds
  them to the same text (unit 3).
- **The start-up data grows past its limit.** It is 16 KB before base64; the
  gateway host's is about 3 KB with the message.

## Not in this plan

Running the two-host stack on AWS, the limitation's text, the main diagram, the
Windows placeholder, and removing the one-host form. See the spec's non-goals.
