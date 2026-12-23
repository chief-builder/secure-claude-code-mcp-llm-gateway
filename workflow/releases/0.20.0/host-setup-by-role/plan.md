# Plan: host-setup-by-role

Consumes: [spec.md](spec.md)
Status: **approved** by the owner on 2026-12-23

## Design summary

**One script, three forms.** `host-setup.sh` keeps its functions and gains a
`ROLE` (`all`, `identity` or `gateway`). Each list the script walks today becomes
a list chosen by role: the service users, the tunnel's ports, the certificates,
the units, the services started. Nothing is copied into a second script, so the
one-host form and the two roles cannot drift apart. With no role word every list
has today's value, and the files it writes are byte for byte today's.

| | one host (today) | identity | gateway |
|---|---|---|---|
| Service users | as gateway mcp model tools | as | gateway mcp model tools |
| Laptop tunnel ports | 8080 8081 8082 8083 8090 | 8080 8081 8090 | 8082 8083 8090 |
| Public folder | four CA files | `as-ca.pem`, `keycloak-ca.pem`, `link-key.pub` | `gateway-ca.pem`, `mcp-ca.pem` |
| Given when made | client and tunnel public keys | the same, and `GATEWAY_ADDRESS` | tunnel public keys, `LINK_PUBLIC_KEY`, `AS_CA` |
| Metadata address | root and the model gateway's user | root only | root and the model gateway's user |
| Docker, Keycloak | yes | yes | no |

**The keys and who holds them.** New in this task:

| Key | Made by | Lives | Leaves the host? |
|---|---|---|---|
| Link SSH key, private half | `lab-link` on the identity host, with `ssh-keygen`, as that user | `/opt/lab/link/.ssh/link`, mode 600, folder 700 | never |
| Link SSH key, public half | the same command | copied to the identity host's public folder | yes: to the gateway host, as `LINK_PUBLIC_KEY` |
| The gateway host's SSH host key, public half | the gateway host's SSH server, as on any host | recorded by `lab-link` on the identity host at first contact (`/opt/lab/link/.ssh/known_hosts`) | it is public |

No existing key changes where it is made, who reads it, or how. On a gateway
host, `AS_CA` (base64 of the certificate file) is written by root to
`/opt/lab/public/as-ca.pem`, the path the gateways' units already name, so the
units do not change.

**The link, on the gateway host.** A user `lab-link` with no shell. Its
`authorized_keys` line and a `Match User lab-link` block in the SSH server's
settings each say, alone: listen on `127.0.0.1:8081` and nowhere else, open no
port, no command, no terminal. Key options:
`restrict,port-forwarding,command="/sbin/nologin",permitlisten="127.0.0.1:8081",permitopen="127.0.0.1:1"`;
server settings: `AllowTcpForwarding remote`, `PermitListen 127.0.0.1:8081`,
`PermitOpen none`, `GatewayPorts no`, and the same refusals as the tunnel user's
block. As for the tunnel user, set-up asks the server what it would really apply
(`sshd -T`) and stops if a line is missing, before the key is written.

Tried on 2026-12-23 against a real SSH server in an Amazon Linux 2023 container,
with each limit alone and with neither: with either limit, a listener on
`127.0.0.1:8081` opens, and a listener on another port, on every address, or
asked for by name (`localhost`), and any forward out, are refused; with neither,
all of them open. So each limit holds by itself, and the probes can tell.

**The link, on the identity host.** A unit `lab-link.service`, user `lab-link`:

```
ssh -N -i /opt/lab/link/.ssh/link -R 127.0.0.1:8081:127.0.0.1:8081
    -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3
    -o BatchMode=yes -o IdentitiesOnly=yes
    -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=/opt/lab/link/.ssh/known_hosts
    lab-link@GATEWAY_ADDRESS
```

with `Restart=always` and a ten-second pause, so it keeps dialling until the
gateway host exists and after any drop. `accept-new` records the gateway host's
key at first contact and refuses a different one afterwards (the spec's first
answer). `GATEWAY_ADDRESS` is held to the form of a private IPv4 address before
anything is made, because it is written into a unit file.

**The rehearsal's third run.** `rehearse.sh` makes a Docker network with a fixed
range and starts two containers with fixed addresses. It prepares the identity
container, reads the two public pieces from its public folder, and prepares the
gateway container with them: the hand-over the stack will do. The checks for
each role are in `rehearse-checks.sh`, chosen by a variable as the number of
Macs is today; checks that apply to both roles stay one piece of code. The
checks that need both containers (the tunnel up, down and up again; the link
key's limits) are driven from `rehearse.sh` with `docker exec`. Both containers
and the network are removed by a `trap` on exit, also when a check fails.

A stand-in for Keycloak (a few lines of Python in the checks, run as the user
that owns Keycloak's certificate) serves Keycloak's description and one
throwaway public key on `127.0.0.1:8080`, so the real authorization server
starts from its unit's command.

**Alternatives that lost.** Two scripts, one for each role: every rule the
rehearsal holds would exist twice. Turning the tunnel round: the owner's first
answer. A shared file store or the stack's own storage for the public pieces:
that is `two-host-stack`'s trial; this task only fixes what the pieces are and
where each host puts and expects them.

## Units

Each ends in a check and a commit. The rehearsal needs Docker (`colima start`,
and `colima stop` afterwards).

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | The role word. `host-setup.sh` reads `[identity\|gateway] [prepare]`; every list is chosen by `ROLE`; the two roles do not yet differ from one host except in which services they make. `use-bedrock.sh` refuses where there is no gateway | The two one-host rehearsal runs pass with no file under `expected/` changed; new checks: wrong word, repeated word and `prepare identity` print only the usage line and make nothing; `shellcheck` clean | **done** |
| 2 | The identity role, alone in a container: its users, ports, public folder, metadata rule, the `lab-link` user and its key, the `lab-link` unit, `GATEWAY_ADDRESS` checked. Expected files under `expected/identity/` | A third rehearsal run, identity only: the spec's criteria for `identity prepare`; the secret search covers the link's private key; a wrong `GATEWAY_ADDRESS` is refused before anything is made; the stand-in Keycloak lets the real authorization server start and answer on 8081 | **done** |
| 3 | The gateway role, alone in a container: its users, ports, public folder, `AS_CA` and `LINK_PUBLIC_KEY` checked and installed, the `lab-link` user's key options and server settings. Expected files under `expected/gateway/` | Gateway run: the spec's criteria for `gateway prepare`; each malformed `LINK_PUBLIC_KEY` and `AS_CA` refused before anything is made; the link key's limits against a running SSH server, with each limit alone and the control with neither | **done** |
| 4 | The two together. `rehearse.sh` runs both containers on one network and carries the pieces; the tunnel is started from the unit's command | Each gateway answers a made-up token as a bad token with the tunnel up, 503 `trust_unavailable` with it down, a bad token again when it is back; nothing of the identity container's secrets is on the gateway container; a changed SSH host key on the gateway container is refused by the link | **done** |
| 5 | Show the new checks can fail. For each new check in `host-setup.sh` (the two input forms, the address form, the `sshd -T` stop for the link user, each key option and server setting), weaken it, see a rehearsal check fail, restore the file | A table in the task's record: what was weakened, which check failed. Any that nothing catches gets a check | **done** |
| 6 | Pages: `deploy/aws/README.md` (file table, the rules the rehearsal holds), the diagram in `docs/concepts/servers-on-aws.md` marked "rehearsed, not yet run on AWS", the rehearsal's closing lines, the rehearsal's length in `workflow/PROJECT.md` | `uv run python tools/check_docs.py`; the diagram renders | **done** |
| 7 | Whole: full rehearsal on this Mac, `shellcheck`, the `tools` suite (it reads the host script), lint; push the branch and read CI's `host-rehearsal` line; independent verifier pass, findings answered in the record | All green, every CI line read; verifier's findings answered | **done** |
| 8 | Ship: outcome record, roadmap row to shipped, product file's capability line, pull request | The owner's word to merge | **done** |

## Risks

- **The one-host form changes by accident.** Signal: any difference in the
  existing expected files in unit 1. They are the guard; they are not edited.
- **A made-up token does not get as far as the key fetch.** The gateway reads a
  token's header and asks for its key before it looks at the proof
  (`trust.key` in `components/gateway/gateway.py`), so a token with a well-formed
  header should. If not, the fetch is shown by the gateway's own user fetching
  the key set with the gateway's certificate check, and the record says so.
- **Two containers cannot reach each other in CI the way they do on this Mac.**
  Signal: unit 4 green here and red there. Fallback: both roles' SSH ends in one
  network namespace; the record would say what that no longer shows.
- **The rehearsal becomes too slow for CI.** Each run installs the lab's Python
  environment, about a minute. Signal: the job over ten minutes. Fallback: the
  one-host run with two Macs and the pair run in parallel jobs.
- **`accept-new` is missing from the image's SSH client.** It was used in the
  trial of 2026-12-23 on the same image, so this is unlikely.

## Not in this plan

Anything on AWS; the template; the laptop's pages; the limitation's text. See
the spec's non-goals.
