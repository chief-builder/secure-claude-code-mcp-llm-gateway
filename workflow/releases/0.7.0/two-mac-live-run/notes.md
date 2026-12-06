# Notes: two-mac-live-run

The public addresses of the owner's own networks are left out of this record
and described in words.

Next action: none; the run is over and written up in [outcome.md](outcome.md).
These are the notes taken as it happened.

## The run, 2026-12-06

- The owner's answers before the run: do it now; both Macs start on one network
  and the second moves to another later; the owner follows the README by hand on
  the second Mac, and asked to be walked through each step on both Macs.
- Both Macs start on a phone's hotspot (router `172.20.10.1`). A hotspot may keep
  its devices apart, so the local-network check in step 8 gets a control: a
  listener opened on purpose on port 8099 that the second Mac must reach.
- First Mac: fresh clone of the public commit `76bd458` at `~/scc-two-mac-run`;
  session keys and an administrator's key made with the README's step 1.
- The owner replaced the lab user's policy and re-activated its key.
- **Before the stack** (`owner-0-before.sh`): signed in as
  `user/secure-claude-lab-operator`, Region `us-east-1`, the stack does not
  exist, and all seven nothing-left commands printed nothing. The seventh,
  `iam list-instance-profiles`, was not refused: the replaced policy works.

## Decided on the owner's behalf

- The wrong-key probe runs on one Mac with two proof keys; a token is not carried
  between Macs (see the plan, step 6).

## Seen so far (times UTC)

- Second Mac's folder arrived by AirDrop; fingerprint `SHA256:7Wr0RCpi…EFH4`
  matched what the second Mac printed. Both Macs moved to one Wi-Fi; public
  address the same for both, the Wi-Fi's.
- `owner-1-create.sh`: image `ami-0703bfb5ad27af657`, summary line with
  `second Mac: the Wi-Fi's address`, `Stack created` at about 16:59. Set-up on the
  host ran 16:50:22 to 16:59:08.
- `owner-2-identity.sh`: host `52.72.168.152`, instance `i-049cc8fd6346d0dbb`;
  console fingerprint `SHA256:DLXYNik4C9tVNh+fQ6YdZkjvxnRvBSh/FAuQ8JIPTzo`, the
  same as the host answered. One firewall rule: port 22 from the Wi-Fi's address.
  With the stack up the two new nothing-left lines print
  `lt-008d0e18e539f1461` and `secure-claude-lab-InstanceProfile-ZyvVoCcO4ilQ`.
- First Mac: tunnel open, four certificate files fetched, four health checks pass.
- On the host as administrator (17:01): `ec2-instance-connect`, its `-selinux`
  package and `amazon-ssm-agent` not installed; `openssh-server` installed; no
  agent process; no `ec2-instance-connect` user, no `eic_*` programs; the SSH
  server answers `authorizedkeyscommand none` for `lab-tunnel`, `ec2-user` and
  `root`; the only mention in `/etc/ssh` is a commented line in `sshd_config`.
  `/usr/bin/python3` is Python 3.9.25. The tunnel user's key file has two lines
  with identical limits, fingerprints `rg1iH3ch…` (first Mac) and `7Wr0RCpi…`
  (second Mac). Seven listeners on `127.0.0.1`, the SSH server on every address.
  Power-off scheduled for 19:50:22.
- Second Mac (17:05:46): tunnel accepted with key `7Wr0RCpi…`; the owner reported
  the certificate files and the four health checks as the README says. The SSH
  server's log names key `rg1iH3ch…` for the first Mac's connection (17:01:17)
  and `7Wr0RCpi…` for the second's, both from the Wi-Fi's public address.
- **Two users at once.** First Mac's broker started 17:07:34 and waited at the
  sign-in page while the second Mac's was started; the owner signed in on the
  second as `synthetic-analyst`, then on the first as `synthetic-employee`.
  First Mac ended 17:09:29 with `MCP tools: mcp__lab__lab_echo` and
  `MOCK_TOOL_OK`, exit 0. Host logs: two nonce challenges and four
  `exchange_succeeded` at 17:09:26 to :27 (both brokers' exchanges in the same
  two seconds); MCP gateway `discovered`, `tools_listed`, `tool_called
  tool=lab_echo` under `synthetic-gateway-subject-01` at 17:09:28 and under
  `synthetic-gateway-subject-02` at 17:09:30; model gateway four
  `invocation_succeeded`, :28 to :31.
- **Users swapped.** After signing out at Keycloak's logout address on both Macs:
  second Mac as `synthetic-employee`, the owner reported one tool; host log
  17:12:53, `subject-01`. First Mac as `synthetic-analyst`, 17:13:59 to 17:14:20:
  `MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo`, `MOCK_TOOL_OK`, exit 0;
  host log 17:14:19, `subject-02`.
- **Wrong-key probe**, first Mac, 17:14:43, token subject
  `synthetic-gateway-subject-02`: with its own key 200; with another key 401
  `DPoP error="invalid_dpop_proof"`; with its own key again 200. The gateway's
  log: `invocation_succeeded`, `dpop_rejected`, `invocation_succeeded`. The
  first try, at 17:14:32, gave the same three answers and the probe called it a
  failure: the probe expected the name `invalid_token`, which was my mistake.
  The gateway names a key that does not match the token `invalid_dpop_proof`.
  The probe's expectation was corrected and it was run again. The other key was
  refused without first being asked for a nonce.
- **Reachability, first try (17:19:39), on the shared Wi-Fi.** On the first Mac,
  with a broker waiting at sign-in: `ssh` listening on `127.0.0.1` 8080 to 8083
  and 8090, the broker on `127.0.0.1:8766`, and the control on
  `172.16.224.108:8099`. From the second Mac (`172.16.226.82`): no connection to
  any of the six, **and none to the control**. From the first Mac the second
  could not even be found on the network (no ARP answer, `No route to host`):
  this Wi-Fi keeps its devices apart. So the Mac-to-Mac result proves nothing
  here; to be repeated with both Macs on the phone's hotspot. The control did
  its job.
- From the second Mac to the host's public address: port 22 open, ports 8080 to
  8083 and 8090 no connection. Its own `127.0.0.1:8082`, through its tunnel:
  open. This part stands.
- The waiting broker on the first Mac gave up after five minutes, exit 1, as it
  should with nobody signing in.
- **An address that is not allowed (17:23:43).** The second Mac on the phone's
  hotspot, with the hotspot's public address: no connection to the host's port 22.
  The first Mac's tunnel answered health checks at 17:23:33 and after. (Earlier
  the same hotspot gave the first Mac a different address: a phone network's address
  is not fixed.)
- **The second address changed (`owner-3-second-address.sh` with the hotspot's address).** The
  README's `update-stack` command with `OwnerAddress` kept and `SecondAddress`
  given: `Stack updated`; port 22 now allows the Wi-Fi's address and
  the hotspot's address; the instance is the same, `i-049cc8fd6346d0dbb`. So one
  stack has shown both cases: one rule for a shared address, two for different
  ones. The first Mac's tunnel stayed up through the update.
- Second Mac reconnected from the hotspot (17:27:47, key `7Wr0RCpi…`, from
  the hotspot's address); the owner reported its health check as `{"status":"ok"}`.
- First Mac moved to the hotspot as well: public address the hotspot's, local
  `172.20.10.5`. Its tunnel reopened (17:29:27, key `rg1iH3ch…`): it is now let
  in by the rule made for the second Mac. A rule is about an address, not a Mac.
- **Reachability, second try, both Macs on the hotspot.** First Mac, 17:29:51,
  with a broker waiting at sign-in (17:29:45 to 17:34:46): `ssh` on `127.0.0.1`
  8080 to 8083 and 8090, the broker on `127.0.0.1:8766`, the control on
  `172.20.10.5:8099`. From the second Mac (`172.20.10.6`), started 17:34:10: no
  connection to any of the six; **control OPEN**; host port 22 open, host ports
  8080 to 8083 and 8090 no connection; its own `127.0.0.1:8082` open. From the
  first Mac to the second's six ports (17:29:51): no connection; no control on
  that side, but the second Mac answered a ping. This Mac's own firewall is on,
  with stealth mode, and lets built-in programs listen (the control is `nc`); it
  may also be what refuses the broker's Python, so the listing of bound
  addresses is the stronger half of this evidence.
- Host's SSH log at the end: four accepted connections for `lab-tunnel`, two per
  key, two per address; no failed or refused sign-in recorded. Event counts for
  the whole session: authorization server 10 `exchange_succeeded`; model gateway
  12 `invocation_succeeded` and 2 `dpop_rejected`; MCP gateway 4 each of
  `discovered`, `tools_listed`, `tool_called`. That is four broker runs and two
  probe runs, and nothing else.
- Control listener, waiting broker and the first Mac's tunnel closed.

- 17:38: `owner-4-delete.sh`: `Stack deleted`, seven nothing-left commands empty.
  First Mac's session files and clone removed. The owner confirmed the second
  Mac's first run listed two tools, and chose to file the local lab's half of the
  second-device check.

## Added after the verifier's pass, from the conversation

- The second Mac's folder gave its address as the Wi-Fi's public address while the first
  Mac was on the hotspot (a different address, about 16:40). The owner then said the
  second Mac had moved to the hotspot too; both were moved to the Wi-Fi before
  the stack was made.
- The second Mac's probe outputs (17:19:39, 17:23:43, 17:34:10) were pasted by
  the owner in full. Its broker lines and health checks were reported in the
  owner's words. Whether the second Mac compared the host's fingerprint was not
  reported.
- The tunnel key file's options, both lines: `restrict`, `port-forwarding`,
  `command="/sbin/nologin"`, `permitlisten="127.0.0.1:1"`, and `permitopen` for
  `127.0.0.1` ports 8080, 8081, 8082, 8083 and 8090.
