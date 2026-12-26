# Changing the host scripts

For whoever changes a file in this folder. To run the lab on AWS, see [the guide](README.md).

The rules the host keeps are checked without AWS by a rehearsal. It runs
`host-setup.sh` and `use-bedrock.sh` in an Amazon Linux 2023 container, as root, up
to the point where a real host is needed, and then makes about 330 checks. It does this twice, once as one Mac and once
with a second Mac's keys, where it makes about 375. A third run sets up two
containers as [the two roles](README.md#the-two-roles-of-the-set-up-script), an
identity host and a gateway host, joins them with their tunnel and makes about
665 checks. It needs Docker and takes about a quarter of an hour, and two can run on one machine at once;
[the concept page](../../docs/concepts/host-rehearsal.md) explains how it works:

```sh
bash deploy/aws/rehearse.sh
```

It ends with `REHEARSAL PASSED`, and continuous integration runs it on every pull
request. It reads the files git tracks, as they are in your working folder, so add
a new file to git before rehearsing.

What it holds:

- **The generated files, whole.** Each service's unit, the rule script, the
  exchange policy and the Bedrock start command are compared with the copies in
  [`expected/`](expected). A changed command line, user or protection shows as a
  difference. To change one on purpose, change its expected copy in the same
  commit, so the change is seen in review.
- **Who can read and change what.** Every file in a service's folder is owned by
  that service's user and closed to others; no service user can open another's
  folder, write to the code, the units or the rule script, or use `sudo`.
- **Secrets stay put.** Each of the twelve secret files exists once on the whole
  machine, and none appears in the set-up log, plainly or encoded.
- **Listeners.** Five services, started from their units' commands, listen on
  `127.0.0.1` only, each as its own user.
- **The two unused services.** They are installed first, as the AWS image has
  them, with stand-ins running under the agent's names. After set-up both are
  gone, the stand-ins have been stopped, and the SSH server asks no program for keys.
- **A second Mac's keys.** With one Mac every generated file is exactly as before.
  With two, each tunnel key has the same limits on its own line and is probed in
  the same way, both client keys are registered, and a second Mac's keys that
  are incomplete, repeated or not public stop the script before anything is made.
- **The tunnel key, against a real SSH server.** With both limits, with the key's
  options alone and with the server's settings alone, the key forwards to an
  allowed port and is refused another port, the SSH server itself, a command, a
  terminal and a port back toward the Mac. A run with neither limit shows the same
  probes getting through, so a refusal means something. Every connection is closed
  between runs.
- **The rule that keeps the AWS role to the gateway's user.** The whole rule set is
  compared, also after being run twice and after a clean slate.
- **Refusals.** A client key file holding a private key, and bad input to the
  switch to Bedrock, stop the scripts before anything is made.
- **The two roles.** What an identity host and a gateway host each have and do
  not have; the identity host's message handed over as the stack hands it, and
  refused in any other form; the gateway address, the link key and the
  certificate authority each
  refused in a wrong form before anything is made; the key for the tunnel
  between the hosts probed like a laptop's key, with each limit alone and with
  neither; nothing secret of the identity host on the gateway host; and the
  gateways' answers to a made-up token with the tunnel up, down and up again.
  The real authorization server runs here, with a stand-in for Keycloak.

What it cannot show is what only a live host has: Keycloak starting, the
authorization server starting on one host (it does start in the third run),
`systemd` running the units and starting the tunnel again, the role's credentials really being
refused, the stack's signals and the message it carries, and Bedrock. Those parts of the script are
read as text for a few fixed lines, which is weaker. A change to them still needs
a live run.
