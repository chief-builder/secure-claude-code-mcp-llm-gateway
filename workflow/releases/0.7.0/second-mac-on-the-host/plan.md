# Plan: second-mac-on-the-host

Status: **proposed** (2026-12-03). Needs approval: it changes who holds which key.

The roadmap line says what is wanted: a second Mac can use the AWS host, with a
client key, a tunnel key and an allowed address of its own. This plan says how,
and puts the choices that are the owner's first. It serves "Hosted identity
services" in `workflow/PRODUCT.md`.

## How it is today

The template takes one allowed address, one tunnel key and one client key file.
The host script writes the one tunnel key for the user `lab-tunnel` and registers
the one client key with the authorization server. The authorization server itself
already accepts several client keys, told apart by their key ID; no component
code needs to change.

## The choices to approve

**1. Three optional parameters for a second Mac, not lists.** The template gains
`SecondAddress`, `SecondTunnelPublicKey` and `SecondClientPublicKey`, all empty by
default. Leave them empty and the stack is exactly today's. The alternative, lists
of any length, needs a CloudFormation feature the template avoids so far, and
every check on the host becomes "for each" where it is now one fixed thing. Two
is what the release is for. A third Mac would be a new decision.

**2. One tunnel user, two keys.** Both Macs sign in as `lab-tunnel`. Each key gets
the same limits on its own line, and the SSH server's settings for that user
cover both. The alternative, a user per Mac, doubles the settings to keep
identical and gives nothing in return: the limits are the same.

**3. A key belongs to a Mac, not to a person. This is stated, not changed.** The
client key says "this is an installation of the lab's exchange client". It does
not say who is signed in. So either Mac's client key can exchange either user's
sign-in, as long as that user signed in to Keycloak on that Mac. Likewise either
tunnel key reaches all five ports. What stays personal is the token: it carries
the user's own identity and works only with the DPoP key of the broker it was
issued to. The roadmap's live-run line hopes to show that one Mac's keys "do not
work for the other's user where the design says they should not"; the design does
not say so, and the documentation will say that plainly. Tying a client key to
one user would be a change to the authorization server, filed as a backlog line
if wanted, not done here.

**4. The second Mac's public values are given when the host is created.** The
host reads them once, at first start. Adding a second Mac to a running host would
mean replacing the host. Only the two addresses can be changed later, with the
`update-stack` command.

**5. How the values travel.** Three public values go from the second Mac to the
owner: the tunnel key's public half, the client key's public file and the Mac's
public address. Two go back: the host's address and its SSH fingerprint, which
the owner reads from AWS as now. None is secret. What matters is that they are
not swapped on the way: whoever's key is installed can use the lab as either
synthetic user, whose password is public. The README will say to carry them by a
means you trust (both Macs are the owner's here) and to compare the tunnel key's
fingerprint on both Macs before creating the stack. The second Mac compares the
host's fingerprint with what the host answers, as the first does.

## What changes

**`deploy/aws/template.yaml`.** The three parameters, each with the pattern of its
first-Mac twin and also allowing empty. A condition "has a second Mac", true when
`SecondAddress` is given. A second firewall rule for port 22 from that address,
under the condition. The two extra keys passed to the host script.

**`deploy/aws/host-setup.sh`.**

- It reads `TUNNEL_PUBLIC_KEY_2` and `CLIENT_PUBLIC_KEY_2`, both optional. Each is
  checked exactly as its twin is today, and all checks run before anything is
  made.
- It refuses: one of the two given without the other; the second tunnel key equal
  to the first; a second client key file that is not one public RSA key; and two
  client keys with the same key ID.
- The tunnel user's key file gets one line per key, each with the full set of
  limits. The order of operations is unchanged: settings, the check that the
  server applies them, reload, then the keys.
- The client key file registered with the authorization server holds both keys.

**`deploy/aws/README.md`.** A new section, "A second Mac", with what the second
person runs (the same key-making block; a block that prints the three values to
hand over; saving the host's address; the fingerprint comparison; the tunnel; the
certificate files; the broker, signed in as `synthetic-analyst`) and what the
owner adds (three values into the parameters block, which already reads optional
files). The `update-stack` command names the new parameters. The section on what
is and is not protected gains choice 3.

**The lab's AWS user needs no new permission.** A second firewall rule is the
same action on the same tagged group.

**Not changed:** any component, the local quickstart, the tunnel key's limits,
the first Mac's steps when there is no second Mac.

## How it is proven

- **Template test** (`tools/tests/test_deploy_template.py`): the new parameters'
  patterns accept and refuse what they should; the second rule exists only under
  the condition and opens port 22 to that one address; nothing else opens.
  Broken variants each caught, as the file does today.
- **Rehearsal**, run twice inside the existing script or with a second pass:
  once with one Mac, where every generated file must be byte for byte today's;
  once with two, where the key file has two lines with identical limits, both
  keys forward to an allowed port and are refused a command, another port and a
  port back against the real SSH server, the registered client file holds
  exactly the two keys, and the four refusals above stop the script before
  anything is made.
- **The authorization server's suite** gains a test that two registered client
  keys each exchange, and that an assertion signed by one key under the other's
  key ID is refused. No code changes there; the test holds what this task relies
  on, and is shown to fail when the lookup by key ID is broken.
- **Not provable here:** the second firewall rule on AWS, and a second machine
  really connecting. Both are `two-mac-live-run`. The README will carry a
  "not yet run on AWS" note for the second-Mac section until then.
- A verifier pass, and the checks tried, in the task's record.

## Units

1. The template and its test.
2. The host script and the rehearsal, one-Mac output unchanged.
3. The two-key test in the authorization server's suite.
4. The README section, the concept page's diagram of two Macs in
   `docs/concepts/servers-on-aws.md`, and the limits.
5. Verifier pass, record, pull request.

## Risks

- **A mistake in the key file opens the host to the second Mac beyond tunnels.**
  Held by the rehearsal's live SSH probes with the second key, and by the
  server's settings, which cover the user whatever the key lines say.
- **The one-Mac path changes by accident.** Held by the byte-for-byte comparison
  in the rehearsal's one-Mac pass.
- **The parameter for the client key is limited to 3,000 characters.** Each Mac's
  key travels in its own parameter, so the limit is not approached.
