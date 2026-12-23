# Spec: host-setup-by-role

Consumes: [intent.md](intent.md)
Status: **approved** by the owner on 2026-12-23, with the three recommended answers

## Behavior

### The script takes a role

`deploy/aws/host-setup.sh` is run with a role word, and optionally `prepare` after
it (the steps a container can run, as today):

| Command | What it sets up |
|---|---|
| `host-setup.sh identity` | Keycloak, the authorization server with the token signing key, each laptop's public client key, the exchange policy, and the tunnel between the hosts (below) |
| `host-setup.sh gateway` | The model gateway, the MCP gateway, the two mocks behind them, the tool policy, and the rule that keeps the AWS role to the model gateway's user |
| `host-setup.sh` (no role) | Everything on one host, exactly as today |

Any other word, a word twice, or the words in the wrong order prints the usage
line and makes nothing.

What each role leaves out matters as much as what it has:

- An **identity host** has no gateway, no mock, and none of their users, keys or
  shared secrets. It has no AWS role to guard, so nobody on it but root may reach
  the address where AWS hands out a host's start-up data and credentials
  (`169.254.169.254`).
- A **gateway host** has no Keycloak, no Docker, no authorization server and no
  signing key.
- Both power themselves off after three hours, serve their own public files on
  loopback port 8090, and accept each laptop's tunnel key — for the ports of their
  own services only: 8080, 8081 and 8090 on the identity host; 8082, 8083 and 8090
  on the gateway host.

### How the two hosts come to trust each other

Nobody signs in to either host, so everything is passed in when a host is made.
Only public pieces pass, and only from the identity host to the gateway host.

1. **The identity host is made first.** It is given the private network address
   the gateway host will have (`GATEWAY_ADDRESS`). A new user, `lab-link`, makes
   its own SSH key pair; the private half never leaves that user's folder. The
   host puts two public pieces in its public folder: that SSH public key
   (`link-key.pub`) and the authorization server's certificate authority
   (`as-ca.pem`, as today).
2. **The gateway host is made second** and is given those two pieces
   (`LINK_PUBLIC_KEY`, `AS_CA`). Each is checked for its form before anything is
   made: one plain SSH public key, held to the same form as a tunnel key; one
   certificate and no private key. The host accepts the link key for one purpose:
   asking its SSH server to listen on loopback port 8081. That key gets no
   command, no terminal and no forward to any port of the gateway host. As with a
   laptop's tunnel key, the limits are set twice, on the key and in the SSH
   server's settings.
3. **The identity host dials out.** A service there, running as `lab-link`,
   connects to the gateway host and asks for that one listener, which leads back
   to the authorization server's own loopback port 8081. It keeps trying until the
   gateway host exists and reconnects when the connection drops.
4. **The gateways fetch keys as they always have**, from
   `https://127.0.0.1:8081`, checked against `as-ca.pem`. The tunnel only carries
   the bytes. Something else that took port 8081 on the gateway host could make
   the fetch fail, but could not make the gateways believe its keys.
5. The gateway host's set-up is not finished until one fetch through the tunnel
   has worked. The identity host's set-up finishes without the tunnel, because the
   gateway host does not exist yet.

So the gateway host holds nothing that opens the identity host, and the identity
host holds one private key whose only use is to offer its own port 8081 to the
gateway host.

**The gateway host's own SSH identity is accepted on first contact and held to
after that.** The identity host is made first, so it cannot be told the gateway
host's SSH host key in advance. A machine that answered at the gateway's address
before the real one would be offered a path to the authorization server's port
8081 — the port a laptop's tunnel key already reaches, which gives tokens only to
a registered client key together with a Keycloak sign-in. It would receive no key
and no token. This is written down as a limit, with its place in
`docs/limitations.md` settled when the two hosts first run on AWS
(`two-host-live-run`).

### The rehearsal runs both roles together

`bash deploy/aws/rehearse.sh` keeps its two one-host runs unchanged and adds a
third: two containers on a private Docker network, one set up as each role, with
the public pieces carried from the first to the second the way the stack will
carry them. In that run:

- The real authorization server starts from its unit's command. It needs Keycloak
  at start, and Keycloak cannot run inside the container, so a stand-in answers
  Keycloak's two start-up questions (its description and its public keys) under
  the certificate the set-up made for Keycloak. "The authorization server
  starting" comes off the rehearsal's list of things a container cannot show.
- The tunnel is started from its unit's command, and each gateway is shown
  fetching the public keys through it: a request with a made-up token is refused
  as a bad token while the tunnel is up, and with "trust unavailable" (status 503)
  while it is down.
- The link key is tried the way the laptop's tunnel key is tried today: what it
  can do, what it cannot, and the same probes with each limit removed in turn, so
  that a refusal is known to come from the limit.

The rehearsal takes about four minutes today; expect about seven.

## Scope

- `deploy/aws/host-setup.sh`, `rehearse.sh`, `rehearse-checks.sh`, and expected
  files for each role next to the existing ones under `deploy/aws/expected/`.
- `deploy/aws/use-bedrock.sh`: refuses on a host that has no gateway, making
  nothing.
- `deploy/aws/README.md`: the file table and the rules the rehearsal holds, for
  the two roles and the link key.
- `docs/concepts/servers-on-aws.md`: a diagram of the hand-over above, marked as
  rehearsed and not yet run on AWS.
- An entry in the list of deliberate mistakes, or a control in the rehearsal, for
  each new check.

## Non-goals

- The CloudFormation template, the operator policy, the security groups and the
  laptop's pages for Mac and Windows: `two-host-stack`. That task also tries on
  AWS whether a stack can carry the two public pieces, and decides whether the
  one-host form is removed.
- Rewriting the limitation "one host holds everything" and redrawing the main
  diagram: `two-host-live-run`.
- Any change to component code, to a listener's address, or to the addresses file.
- Real packages and IPv6 addresses (decision 0007, point 4).
- A rehearsal check that a stranger's listener on port 8081 is not believed: the
  gateway's own tests already hold the certificate check. Accepted risk.
- Refusing an input that belongs to the other role (a client key given to a
  gateway host). It is ignored.

## Other requirements

- No private key, shared secret or token passes between the hosts, into a
  parameter, or into a log. The rehearsal's search for secrets in the set-up log
  and for copies elsewhere on the machine runs on both containers.
- `shellcheck deploy/aws/*.sh` stays clean.

## Acceptance criteria

- [ ] The two existing one-host rehearsal runs pass with no existing file under
      `deploy/aws/expected/` changed.
- [ ] A wrong role word, a repeated word and `prepare identity` each print only
      the usage line and make nothing.
- [ ] After `identity prepare`: no gateway or mock user, folder or unit exists;
      the public folder holds exactly `as-ca.pem`, `keycloak-ca.pem` and
      `link-key.pub`; the link's private key exists once, readable by `lab-link`
      alone.
- [ ] After `gateway prepare`: no authorization-server user, signing key,
      Keycloak folder or Docker package exists; the public folder holds exactly
      `gateway-ca.pem` and `mcp-ca.pem`; the given `as-ca.pem` is where the
      gateways' units name it.
- [ ] A link key that is not one plain SSH public key, and an `AS_CA` that is not
      one certificate or that holds a private key, are each refused before
      anything is made.
- [ ] Each role's generated units, SSH settings and key options are identical to
      their expected files.
- [ ] Through a running SSH server: the link key opens the listener on
      `127.0.0.1:8081` and nothing else — no other listener, no forward to a
      gateway-host port, no command, no terminal; a stranger's key gets nowhere;
      with each limit removed alone the refusals still hold, and with both
      removed the same probes succeed.
- [ ] A laptop's tunnel key reaches only its host's listed ports, on each host.
- [ ] With the tunnel up, each gateway answers a made-up token as a bad token;
      with the tunnel down, with status 503 and `trust_unavailable`; with the
      tunnel started again, as a bad token again.
- [ ] No secret of either container is in its set-up log or copied elsewhere,
      and nothing of the identity container's secrets is on the gateway container.
- [ ] The rehearsal passes on this Mac and in CI's `host-rehearsal` job; the
      docs check and `shellcheck` pass.
- [ ] An independent verifier pass is answered in the task's record.

Not shown by this task, and said so in the rehearsal's closing lines: systemd
restarting the tunnel, Keycloak itself, and anything on AWS.

## Open questions

For the owner, each with a recommendation:

1. **The gateway host's SSH identity: accept on first contact?** Recommended:
   yes, as written above. The alternative turns the tunnel round (the gateway
   host dials the identity host and can be told its SSH identity), but then the
   gateway host holds a private key that opens a port on the identity host, which
   decision 0007 set out to avoid.
2. **Keep the one-host form in this task?** Recommended: yes. The template on
   `main` calls it until `two-host-stack` replaces it, and `main` must stay
   usable. Whether it goes then is that task's question.
3. **A stand-in for Keycloak in the rehearsal?** Recommended: yes. Without it
   the authorization server cannot start in a container, and the key fetch
   through the tunnel could only be shown against a second stand-in.
