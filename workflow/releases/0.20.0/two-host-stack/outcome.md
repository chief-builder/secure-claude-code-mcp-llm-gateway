# Outcome: two-host-stack

Status: built; waiting for the owner's word to merge.

[Intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [the trial on AWS](trial/README.md)

## What was built

- `deploy/aws/template.yaml` makes two hosts in one stack: the identity host
  first, then the gateway host. Each has its own security group and launch
  settings. Only the gateway host has the AWS role. The gateway host gets a
  private address chosen before the stack is made, and the identity host is
  told it.
- The identity host's two public pieces reach the gateway host through the
  stack. When its set-up ends, the identity host sends one message, or a
  failure, to a wait condition. The stack makes the gateway host only after a
  success and writes the message, as base64, into its start-up data.
- `deploy/aws/host-setup.sh gateway` takes that message in one input,
  `IDENTITY_PIECES`, in place of the two inputs it had. It holds the message to
  its form before it makes anything, then checks each piece as before.
- The rehearsal builds the message with the same line the template has and
  hands it over in the stack's form. A test fails if the two lines differ.
- The guides name two hosts: `deploy/aws/README.md` (a subnet and an address in
  the parameters, two SSH identities to check, two tunnels, the gateway host's
  public files at the laptop's port 8091), `second-mac.md`,
  `README-windows.md` and `bedrock.md`.
- Explaining: the section "The two roles of the set-up script", a diagram of
  the stack's order in `docs/concepts/servers-on-aws.md`, "wait condition" in
  the glossary, and the list of last runs with the trial in it.

No component code changed. `deploy/aws/operator-policy.json` was not edited.

## The key design choice

The message crosses from one machine into a script that root runs on another.
So it is never written into that script as text. The template gives the gateway
host the base64 of the whole message, and base64 has no character that can end
a quotation. The set-up script decodes it and accepts one name with two pieces
of plain text, nothing else. The trial showed that a stack can carry the pieces
this way and that sending needs no AWS role.

## Decided on the owner's behalf

- **A worktree.** The work was done in a git worktree of its own, so the shared
  folder stayed on `main` for other sessions.
- **The trial was written before the spec was approved**, so that the owner
  could run it in the same sitting. It made nothing of the lab.
- **Port 8091 on the laptop** for the gateway host's public files. Both hosts
  serve theirs on their own port 8090, and a laptop cannot open 8090 twice.
- **One input in place of two.** `host-setup.sh gateway` no longer takes
  `LINK_PUBLIC_KEY` and `AS_CA`. Nothing but the rehearsal used them.
- **An administrator's key, when given, is on both hosts.** One parameter, as
  before.
- **Finding a host after a failed creation** is by its name tag, because a
  failed stack may not show its outputs.
- **A note on one entry of `docs/limitations.md`.** The spec left that page's
  text to `two-host-live-run`. The entry "On AWS, one host holds everything"
  would have been untrue of the guide beside it, so it now says which runs and
  releases it describes. Its body is unchanged.
- **Three more refusals than the plan listed**: base64 with a line break in it,
  a third piece that is empty, and a tab after the key. Each was found by
  weakening a check and seeing nothing fail.
- **The Windows placeholder became two**, `IDENTITY-HOST-ADDRESS` and
  `GATEWAY-HOST-ADDRESS`, in the form the page already used.

## Checks run

All offline, on this Mac, on 2026-12-26, unless a line says otherwise.

- `bash deploy/aws/rehearse.sh`, twice, the second time with the scripts as
  they are committed: `REHEARSAL PASSED`, 1,389 checks, none failed.
- `shellcheck deploy/aws/*.sh`: clean.
- The `tools` suite: 288 passed. It holds the template's rules, each with a
  deliberate break that must fail, the operator policy's tests against the new
  template, and the guide's parameter block, which it runs.
- `uv run ruff check`: clean. `uv run python tools/check_docs.py`: 0 problems.
- By hand in an interactive shell: the guide's line that works out the gateway
  host's address, and its parameter block, with made-up public files. It wrote
  all twelve parameters.
- Live, by the owner, on 2026-12-26: [the trial](trial/README.md#result), two
  bare hosts. All four answers were yes.
- CI: read in the pull request, every line; its result is not in this file,
  which was committed before CI ran.

Not run:

- The two-host template on AWS. That is `two-host-live-run`.
- Every block of the guides that calls `aws` or needs a host: creating, the two
  identities, the tunnels, the fetches from ports 8090 and 8091, the switch to
  Bedrock, deleting.
- The PowerShell blocks of `README-windows.md`. Nothing here runs Windows.
- The six component suites: no component file changed.

Only AWS can judge two things the trial did not have: a host that takes its
subnet, address and security group itself and the rest from a launch template,
and a failure sent to a wait condition with `cfn-signal --exit-code`. Both
follow AWS's pages.

## Each new check, weakened on purpose

Each new check of the message's form in `host-setup.sh` was weakened in a copy.
The rehearsal's checks of the message's form were then run against the copy in
a container. The file itself was never changed.

| Weakened | Rehearsal checks that then failed |
|---|---|
| Nothing (control) | None |
| Any names accepted beside `pieces` | "a second name beside the pieces" |
| A name may come twice | "the pieces twice" |
| No limit of 8,000 characters | "a message of more than 8,000 characters" |
| A piece may be empty | "nothing before the bar", "nothing after the bar" |
| Any characters, not only plain text | "a line break inside the pieces", "a tab after the key" |
| More than one bar | "a third piece", "a third piece that is empty" |
| Base64 read loosely | "base64 with a line break in it" |
| The refusal removed | All sixteen |

The identity host's two new lines in the template, which fail the start-up when
a public file is missing, each have a deliberate break in the template's tests.
They run only on AWS.

The first try found four weakenings that nothing caught: for three, a later
check refused the same input for another reason, and for the loose base64 no
input tried it. The rehearsal's checks now ask for this
refusal's own words, and three inputs were added.

The template's rules each have a deliberate break in
`tools/tests/test_deploy_template.py`, which `test_each_rule_is_really_checked`
runs.

## The verifier's findings

An independent verifier read the change and tried to break it. It could not
break the handling of the message or the template's rules: 38 hostile messages
were refused, nine of them against the real script in a container, with nothing
made. It found six smaller things.

| # | Finding | Answer |
|---|---|---|
| 1 | The front page, `docs/README.md` and `docs/demo.md` still said one host and 5 cents an hour | Fixed: two hosts, about 10 cents, and the front page says two hosts have not run on AWS |
| 2 | The template's tests did not hold which disk is encrypted, its size, the processor-credit setting, or the tags the guide and the check for leftovers rely on | Fixed: each is compared whole, with five new deliberate breaks for each host. The gap was older than this task |
| 3 | The identity host could report success with a piece missing; the stack would then fail later, at the gateway host, and point the reader at the wrong log | Fixed: the start-up script fails if either public file is missing or empty, before it sends anything. Not changed: the success message is sent once, with no second try. A lost message costs a 20-minute wait and a failed stack, nothing worse |
| 4 | 17 of the deliberate breaks of the start-up scripts were caught only by the scripts' pinned checksum, which whoever edits a script updates too | Mostly fixed: the lines that make a failed set-up a failed stack are now required by name. Five breaks are still caught by the checksum alone (a removed tunnel key, a swapped key, a cancelled power-off, two ways of tracing). Accepted: the checksum is there for exactly that |
| 5 | The record was not finished, and three pasted blocks were not listed | This file. The second Mac's two `read` blocks and the lines that save the addresses were run in zsh by the verifier with a made-up `LAB_HOME`, not by the author |
| 6 | The spec and one sentence of the guide said the trial showed more than it did | Fixed: both name the three things tried, and the guide names what was not |

What the verifier could not check, and nobody can without AWS: the two points
under "Not run" above; `update-stack` on this stack, which relies on the wait
condition's values staying the same so that neither host is replaced; the first
default subnet being in a zone that offers the host's size; and whether the
unchanged operator policy allows every call the new template leads to. The
policy's tests show it was not loosened, not that it is enough. From reading
it, no refusal is expected. All of these belong to `two-host-live-run`, whose
first sitting is planned as the one that may fail.

The verifier left no process behind: nothing of its own was running afterwards.

## What AWS's pages say, kept from the notes

Read on 2026-12-25. The trial then showed the first, third and fourth.

- A wait condition's `Data` is JSON text with one name, the signal's ID:
  `{"pieces":"..."}`.
- No size limit is given for a signal's data. A host's start-up data is limited
  to 16 KB before base64; the two pieces are under 2 KB.
- `cfn-signal --id NAME --data TEXT 'URL'` needs no credentials, and
  `--exit-code N` sends a failure for a number other than 0.
- `Fn::Sub` allows `Fn::Base64` and `Fn::GetAtt` in its list of values.
- A host given `PrivateIpAddress` cannot also be given a network interface of
  its own. In a default subnet it still gets a public address.

## What remains

- `two-host-live-run`: the two hosts on AWS for the first time, with the lab on
  them, and the limitations page and main diagram rewritten after it.
