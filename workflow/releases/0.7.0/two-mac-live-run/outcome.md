# Outcome: two-mac-live-run

Consumes: [plan.md](plan.md)
Date: 2026-12-06 (times in this record are UTC)

## The answer

Two Macs used one AWS host at the same time, each with its own tunnel key and
client key, and each user was served under their own identity. What the
three earlier tasks of 0.7.0 could only rehearse works on AWS: the second
synthetic user, the second Mac's keys and address, and the removal of the two
unused services. No fault was found in the lab. Three smaller things were found,
listed below.

Everything was in `us-east-1`, from the public commit `76bd458`, with the lab's
AWS user. The owner ran every `aws` command, from scripts assembled from the
README's blocks by their text, and did every step on the second Mac by hand from
the published README. Claude ran the first Mac's side. One stack was made,
`secure-claude-lab`; its host, `i-049cc8fd6346d0dbb`, lived from 16:50 to about
17:38. The public addresses of the owner's own networks are left out of this
record and described in words.

## What was seen

### The host, created with a second Mac

| Check | Result |
|---|---|
| Before the stack: the seven nothing-left commands | All empty. The seventh, `iam list-instance-profiles`, was not refused, so the replaced policy works |
| The second Mac's folder, carried by AirDrop | Three public files; the tunnel key's fingerprint was the one the second Mac printed |
| The stack, with both Macs behind one router (the Wi-Fi's public address) | Created at the first attempt. One firewall rule for port 22 |
| The host's fingerprint | The same on its console and over the network, from the first Mac. The owner was given the value to compare on the second Mac and went on to connect; the comparison there was not reported back |
| `python3` on the image, which the script needs when a second Mac is given | `/usr/bin/python3`, Python 3.9.25 |
| The tunnel user's key file | Two lines, one per Mac, each with the same options: `restrict`, `port-forwarding`, `nologin` as the command, no useful listening address, and the five allowed ports |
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
- Second Mac: not seen by Claude. Asked half an hour later, the owner confirmed
  that its tools line had listed two tools. The host's log shows the run under
  the second user's identity but does not say how many tools were listed.
- The authorization server logged both brokers' four exchanges within two
  seconds, 17:09:26 to 17:09:27.
- The MCP gateway's audit lines name `synthetic-gateway-subject-01` at 17:09:28
  and `synthetic-gateway-subject-02` at 17:09:30, each with `discovered`,
  `tools_listed` and `tool_called tool=lab_echo`. The two runs were two seconds
  apart, not interleaved line by line.
- The SSH server's log names a different key for each Mac's connection, both
  from the same address.

**Which tokens were seen to carry which identity.** The MCP gateway names the
identity in its audit lines, so each MCP token's subject was seen, for both
users on both Macs. The model gateway and the authorization server log no
identity. The one model token whose subject was read is the probe's, below.
That every model token carried its user's identity is inferred: the broker asks
for both tokens with one sign-in, and the offline tests hold it.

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
8766 (where the broker waits for Keycloak's answer). A do-nothing listener was opened on purpose on port 8099 of
the Mac's network address as a control.

| From | To | Result |
|---|---|---|
| Second Mac, on the phone's hotspot | First Mac's six lab ports | No connection on all six |
| Second Mac | The control, port 8099 | Open |
| First Mac | Second Mac's same six port numbers | No connection. No control on that side, so this shows only that nothing answered |
| Second Mac | The host's public address, port 22 | Open |
| Second Mac | The host's public address, ports 8080 to 8083 and 8090 | No connection (seen on both networks) |

The limits of this evidence:

- **The five tunnel ports are the solid part.** `ssh` held them throughout, they
  were listed as bound to `127.0.0.1`, and the control shows the second Mac
  could have reached them otherwise.
- **Port 8766 is weak.** It was listed at 17:29:51 and the broker waited until
  17:34:46. The second Mac's probes started at 17:34:10 and reached that port
  sixth, about twenty seconds in, so with little time to spare. The first Mac's
  own firewall is on and may also refuse a connection to the broker's Python.
  The listing of its bound address is what counts.
- **The broker's own listener was not checked.** The port Claude Code talks to
  is opened only after sign-in, for the seconds a run lasts, on `127.0.0.1` and
  a port chosen at that moment. The plan named it; no probe could be timed to
  it. Its binding is held by the code and the offline tests, not by this run.
- **The other direction has no control.** What was listening on the second Mac,
  and its firewall, were not recorded.
- The check owed since 0.2.0 was written for the local lab's own services on
  one Mac, which were not running today; that half is filed.

### An address that is not allowed, and the change of address

- The second Mac moved to a phone's hotspot, which has a public address of its own.
  Port 22 on the host gave no connection. The first Mac's tunnel went on
  answering.
- The owner ran the README's `update-stack` command with only `SecondAddress`
  changed. Port 22 then allowed the Wi-Fi's address and the hotspot's address, and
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
   another.** Its folder gave the Wi-Fi's address, and the owner then
   put it on the hotspot. Caught before the stack was made, when the owner said
   so; both Macs went to the Wi-Fi. The same hotspot also gave two different
   public addresses within the session. The README's second-Mac section now
   says to read the address on the network the session will use.
3. **The probe's first run called a correct refusal a failure.** It expected the
   name `invalid_token`; the gateway names a proof key that does not match the
   token `invalid_dpop_proof`. The mistake was in the probe, written for this
   run, and was corrected; both runs got the same three answers. A line on the
   backlog asks that the gateway's README say which name means what.

## A fault in the rehearsal, found by this pull request's checks

Not part of the live run. On this branch's pull request the host rehearsal
failed on one of the two runs of each of two pushes, with the same two lines:
`listeners are exactly five, all on 127.0.0.1` and `port 8767 is held by
lab-tools`; once as one Mac and once as two. The branch had changed no script.

- *Cause:* before counting listeners, `deploy/aws/rehearse-checks.sh` waited for
  four of the five services to answer and not for the mock tool server on port
  8767, so on a slow machine that one was still starting.
- *Fix:* the wait now includes the tool server's health address. One line; the
  host's own scripts are untouched.
- *Shown:* `bash deploy/aws/rehearse.sh` passes both ways round on this Mac.
  With the tool server delayed by six seconds on purpose it also passes; the
  delay was then taken out. The old wait with the same delay was not run here:
  its failure is the two runs in continuous integration.
- The verifier's pass below was before this change and did not see this line.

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
- Nothing on the second Mac was seen by Claude. Its results are the probe
  output, which the owner pasted, and the owner's word for the broker's lines
  and the health checks; the host's logs agree with them wherever they can.
- **Not confirmed when this was written:** that the lab user's access key is
  inactive again, and that the second Mac's session files are removed. Both
  are the owner's, asked for at the end of the session. An active key for the
  user that can create the stack is the one that matters.

## Decided on the owner's behalf

- The wrong-key probe ran on one Mac; a token was not carried between Macs.
- The Mac-to-Mac check was repeated on the hotspot when the Wi-Fi turned out to
  keep devices apart, and the first Mac was moved there for it.

## What was run offline

On the final branch: `tools` 185 passed; lint, `shellcheck` on the AWS scripts
and the documentation check clean; `bash deploy/aws/rehearse.sh` ended with
`REHEARSAL PASSED` as one Mac and as two. No file under `components/` changed,
so the component suites were not rerun.

## The verifier's pass

An independent verifier agent, with no AWS or network access, read the branch
against the notes taken during the run and against the code. Its verdict was
"holds with corrections". It found the main results supported: the template and
the host script do make a created stack mean what is claimed, the event counts
do add up to four broker runs and two probe runs, and the probe's refusal can
only have been for the key, not for a nonce or a replay. Its findings, all
corrected above:

1. *The broker's own listener was never part of the reachability check,* and the
   record and the root README read as if it was. Port 8766 is where the broker
   waits for Keycloak's answer; the port Claude Code talks to opens only after
   sign-in. Both now say so.
2. *The check from the first Mac toward the second had no control,* and a ping
   is not one. The row now says it shows only that nothing answered.
3. *Port 8766 was probed in the last half minute of the waiting broker's life.*
   Now stated, with the listing of its bound address named as what counts.
4. *"From both Macs" for the host's fingerprint said more than was seen.* The
   second Mac's comparison was not reported back; the row says so.
5. *The second Mac's first tools line was written as if read out at the time.*
   It was confirmed by the owner half an hour later; reworded.
6. *"Each user's tokens carried that user's own identity" was seen for MCP
   tokens and one model token only.* A paragraph now says what was seen and
   what is inferred.
7. *Making the access key inactive again was mentioned only in passing.* It is
   now listed as not confirmed.
8. *Smaller:* the README's note at the top had lost the 2026-12-04 run of the
   owner's own change of address; the backlog line said the refusal's name was
   documented nowhere, and the walkthrough page shows it; the key file's limits
   are now listed, not called identical; the story of the address read on the
   wrong network is added to the notes from the conversation.

Left as they are, and said plainly above: the two runs were two seconds apart
at the MCP gateway, not interleaved; and the wrong-key probe used two fresh
keys in one process, not two brokers' keys.

## Afterwards

The stack is deleted and the seven checks are empty. Before the merge the owner
confirmed that the lab user's access key is inactive again and that the second
Mac's session files are removed.
