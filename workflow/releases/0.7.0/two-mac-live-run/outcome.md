# Outcome: two-mac-live-run

Consumes: [plan.md](plan.md)
Date: 2026-12-06 (times in this record are UTC)

## The answer

Two Macs used one AWS host at the same time, each with its own tunnel key and
client key, and each user's tokens carried that user's own identity. What the
three earlier tasks of 0.7.0 could only rehearse works on AWS: the second
synthetic user, the second Mac's keys and address, and the removal of the two
unused services. No fault was found in the lab. Three smaller things were found,
listed below.

Everything was in `us-east-1`, from the public commit `76bd458`, with the lab's
AWS user. The owner ran every `aws` command, from scripts assembled from the
README's blocks by their text, and did every step on the second Mac by hand from
the published README. Claude ran the first Mac's side. One stack was made,
`secure-claude-lab`; its host, `i-049cc8fd6346d0dbb`, lived from 16:50 to about
17:38.

## What was seen

### The host, created with a second Mac

| Check | Result |
|---|---|
| Before the stack: the seven nothing-left commands | All empty. The seventh, `iam list-instance-profiles`, was not refused, so the replaced policy works |
| The second Mac's folder, carried by AirDrop | Three public files; the tunnel key's fingerprint was the one the second Mac printed |
| The stack, with both Macs behind one router (`71.224.141.43`) | Created at the first attempt. One firewall rule for port 22 |
| The host's fingerprint | The same on its console and over the network, from both Macs |
| `python3` on the image, which the script needs when a second Mac is given | `/usr/bin/python3`, Python 3.9.25 |
| The tunnel user's key file | Two lines, one per Mac, with identical limits |
| With the stack up, the two new nothing-left lines | Printed the launch template and the instance profile |

### The two unused services, on the real image

Read on the host as its administrator: `ec2-instance-connect`, its `-selinux`
package and `amazon-ssm-agent` are not installed; the SSH server's own package
is; no process runs under the agent's names; Instance Connect's user and
programs are gone. The SSH server answers `authorizedkeyscommand none` for the
tunnel user, the administrator and root. The only mention of that setting under
`/etc/ssh` is a line that is commented out.

### Two users at once

Both brokers were waiting at their sign-in pages together. The owner signed in
as `synthetic-analyst` on the second Mac and as `synthetic-employee` on the
first.

- First Mac: `MCP tools: mcp__lab__lab_echo`, then `MOCK_TOOL_OK`, exit code 0.
- Second Mac, as the owner read it out: two tools, `mcp__lab__lab_add` and
  `mcp__lab__lab_echo`.
- The authorization server logged both brokers' four exchanges within two
  seconds, 17:09:26 to 17:09:27.
- The MCP gateway's audit lines name `synthetic-gateway-subject-01` at 17:09:28
  and `synthetic-gateway-subject-02` at 17:09:30, each with `discovered`,
  `tools_listed` and `tool_called tool=lab_echo`. The two runs were two seconds
  apart, not interleaved line by line.
- The SSH server's log names a different key for each Mac's connection, both
  from the same address.

### A key belongs to a Mac, not to a person

Both Macs signed out at Keycloak's logout address and the users swapped. The
second Mac, as `synthetic-employee`, listed one tool (read out by the owner; the
host logged the run under `subject-01`). The first Mac, as `synthetic-analyst`,
printed `MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo` and `MOCK_TOOL_OK`
(logged under `subject-02`). The same keys, the other user, and it works, as
designed.

### A token works only with the key it was issued to

[`wrong-key-probe.py`](wrong-key-probe.py), on the first Mac, with a model token
whose subject was `synthetic-gateway-subject-02`:

```text
with the key it was issued to: 200 None
with another key: 401 DPoP error="invalid_dpop_proof"
with the key it was issued to, again: 200 None
wrong_key_probe_succeeded
```

The gateway's log held `invocation_succeeded`, `dpop_rejected`,
`invocation_succeeded`. It was run on one Mac with two proof keys: the gateway
sees a key, not a machine.

### Reachability from a second device

On the first Mac, with the tunnel open and a broker waiting at sign-in, six lab
ports were listening, all on `127.0.0.1`: 8080 to 8083 and 8090 (the tunnel) and
8766 (the broker). A do-nothing listener was opened on purpose on port 8099 of
the Mac's network address as a control.

| From | To | Result |
|---|---|---|
| Second Mac, on the phone's hotspot | First Mac's six lab ports | No connection on all six |
| Second Mac | The control, port 8099 | Open |
| First Mac | Second Mac's same six ports | No connection; that Mac answered a ping |
| Second Mac | The host's public address, port 22 | Open |
| Second Mac | The host's public address, ports 8080 to 8083 and 8090 | No connection (seen on both networks) |

Two limits on this evidence. The first Mac's own firewall is on and may itself
refuse a connection to the broker's port, so for that port the listing of bound
addresses is the stronger half. And the check owed since 0.2.0 was written for
the local lab's own services on one Mac, which were not running today; that
half is filed.

### An address that is not allowed, and the change of address

- The second Mac moved to a phone's hotspot, public address `70.129.229.138`.
  Port 22 on the host gave no connection. The first Mac's tunnel went on
  answering.
- The owner ran the README's `update-stack` command with only `SecondAddress`
  changed. Port 22 then allowed `71.224.141.43/32` and `70.129.229.138/32`, and
  the instance was the same one. The second Mac's tunnel opened again and its
  health check passed. So one stack showed both cases the verifier of
  `second-mac-on-the-host` asked about: one rule for a shared address, two for
  different ones.
- The first Mac then joined the hotspot too and its tunnel reopened, let in by
  the rule made for the second Mac. A rule is about an address, not about a Mac.

### The whole session, from the host's logs

Authorization server: 10 `exchange_succeeded`. Model gateway: 12
`invocation_succeeded` and 2 `dpop_rejected`. MCP gateway: 4 each of
`discovered`, `tools_listed` and `tool_called`. That is four broker runs and two
probe runs and nothing else. SSH: four accepted tunnel connections, two per key,
and no failed sign-in.

### Deletion

`Stack deleted`, and all seven nothing-left commands printed nothing, the two new
ones among them. The session's files and the test clone are removed from the
first Mac; the owner removes the second Mac's.

## Smaller findings

1. **The Wi-Fi kept its devices apart.** On the first try of the reachability
   check the control was not reachable either, and the first Mac could not find
   the second on the network at all. Without the control, six closed-looking
   ports would have been recorded as a pass. The check was repeated on the
   hotspot. Now a pitfall in `workflow/PROJECT.md`.
2. **The second Mac's address was read on one network and the Mac then moved to
   another.** Caught before the stack was made. The same hotspot also gave two
   different public addresses an hour apart. The README's second-Mac section now
   says to read the address on the network the session will use.
3. **The probe's first run called a correct refusal a failure.** It expected the
   name `invalid_token`; the gateway names a proof key that does not match the
   token `invalid_dpop_proof`. The mistake was in the probe, written for this
   run, and was corrected; both runs got the same three answers. A line on the
   backlog asks that the gateway's README say which name means what.

## What was not done

- **The bills.** What AWS charged for the 0.5.0 and 0.6.0 runs and this one, and
  the November 2026 bill for the 0.2.0 run, are the owner's to read in the
  billing console. Filed on the backlog. Expected for this run: a few cents.
- **The local lab's half of the second-device check**, by the owner's choice
  today. Filed on the backlog; the root README's list of checks not completed
  says which half is done.
- **A call to `lab_add`.** The mock model asks only for `lab_echo`. The second
  user's extra tool was seen listed, not called; the call is covered offline.
- **Bedrock and `--secure-signer`.** Neither changed in 0.7.0.
- Nothing on the second Mac was seen by Claude. Its results are the owner's
  pastes of the probe output and the owner's reading of the broker's lines; the
  host's logs agree with them wherever they can.

## Decided on the owner's behalf

- The wrong-key probe ran on one Mac; a token was not carried between Macs.
- The Mac-to-Mac check was repeated on the hotspot when the Wi-Fi turned out to
  keep devices apart, and the first Mac was moved there for it.

## What was run offline

On the final branch: `tools` suite, lint and the documentation check; see the
pull request for the counts. No file under `components/` and no host script
changed in this task, so the component suites and the rehearsal were not rerun.

## The verifier's pass

Recorded below once it has run.

## Afterwards

The stack is deleted and the seven checks are empty. The owner makes the lab
user's access key inactive again and removes the session's files from the
second Mac.
