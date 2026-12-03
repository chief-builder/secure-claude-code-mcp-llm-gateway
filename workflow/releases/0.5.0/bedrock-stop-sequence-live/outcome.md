# Outcome: bedrock-stop-sequence-live

Consumes: [spec.md](spec.md)
Date: 2026-12-03 (dates and times in this record are UTC; it was the evening of
2 December where the owner sat)

## The answer

Live Bedrock names the matched stop sequence in an ordinary reply and not in a
streamed one. The adapter handles the first correctly. For the second there is
nothing for it to pass on.

| Reply | What Bedrock returned | What the gateway returned |
|---|---|---|
| Ordinary (`Converse`) | `stopReason: stop_sequence` and the extra field `{"stop_sequence": "5"}` | stop reason `stop_sequence`, `stop_sequence: "5"` |
| Streamed (`ConverseStream`) | A final `messageStop` event holding only `{"stopReason": "stop_sequence"}`. The extra field was asked for and is absent | stop reason `stop_sequence`, `stop_sequence: null` |

In both, the text stopped before the `5`. So Bedrock stops where asked either way;
what is missing in a stream is the name of the sequence.

The offline tests could not show this. Their stand-in for a streamed reply was
written from the documentation and includes the field.

## What was built

- **`--stop-sequence-check` in `components/gateway/lab_invoke.py`.** After sign-in
  and token exchange it asks the model alias `lab-claude-text` to count to ten and
  stop at `5`, plainly and as a stream, prints what each reply said about stopping
  (never the reply's text), and ends with `stop_sequence_check_succeeded` or
  `stop_sequence_check_failed` and exit code 0 or 1.
- **`deploy/aws/use-bedrock.sh`.** Run on the AWS host by its administrator. It
  writes the gateway's routes file as the gateway's user, checked by the gateway's
  own loader, changes that one service to start with `--backend bedrock`, restarts
  it and waits for its health check.
- **Documentation.** A section in `deploy/aws/README.md` with both commands and the
  output to expect; the probe option in the gateway's README; the root README's
  limitation rewritten to say what was seen.

## Differences from the spec

- **The check fails against live Bedrock, and that is the finding.** The spec
  allowed for this: the adapter was not changed, the limitation was rewritten and a
  fix is filed. The READMEs show the failing output as what to expect today.
- **The probe and the switch script changed after the live run,** on the verifier's
  findings: the probe prints each reply's line as it arrives and names its own
  failure when a request does not complete, and the script checks the account
  number and Region names and says so when it cannot read the host's identity. The
  live run used the versions at commit `6372f91`. The changes are covered by tests
  and a second container rehearsal, not by a second live run.
- **Two Bedrock calls beyond the probe's.** To record exactly what Bedrock returns,
  Claude called it directly on the host, as the gateway's user, once each way with
  the probe's request, and printed the shape of the answers without the model's
  text. The spec's "handful of requests" covers them; they were not the probe.

## What was run

Offline, on the final code: `gateway` 221 passed (138 for the LLM gateway and its
probe, 83 for the MCP gateway); `tools` 65, `oauth-as` 98, `mock-mcp` 28 and
`mock-llm` 27 passed; `broker` 127 passed and 15 skipped (hardware); `oauth-lab` 34
passed and 11 skipped (need Keycloak); lint, `shellcheck` on both host scripts and
the documentation check clean.

**Rehearsal.** `use-bedrock.sh` was run in a local `amazonlinux:2023` container
after `host-setup.sh prepare`, with a made-up account number: two malformed inputs
were refused and left no file; the documented case wrote a routes file owned by
the gateway's user, mode 600; and the gateway started with the new command and
answered its health check.

### Live run

On 2026-12-03 in `us-east-1`, on a host created from the template at commit
`6372f91`. The owner ran the AWS commands as the lab's user; Claude ran the SSH
side. The stack was created at the first attempt.

1. *Identity.* The first console read held no fingerprint line. Claude asked the
   host for its key without trusting it, the owner read the fingerprint from AWS
   again, and the two matched: `SHA256:PRwWIR…AYgM`.
2. *The switch.* With the tunnels open and the four health checks passed, the
   documented command ended with `use-bedrock: the gateway is up with the Bedrock
   backend`, and the gateway's health check passed again.
3. *The probe,* the owner signing in to Keycloak on the first attempt:

   ```text
   plain: stop_reason=stop_sequence stop_sequence=5 text_ends_before_it=True
   streamed: stop_reason=stop_sequence stop_sequence=None text_ends_before_it=True
   stop_sequence_check_failed
   ```

   Exit code 1. The first two lines go to standard output and the verdict to
   standard error; this is the order a terminal shows. The run was captured through
   a pipe, where the verdict came first. The gateway's log on the host showed two Bedrock responses on the
   route `lab-claude-text` and two `invocation_succeeded` lines.
4. *What Bedrock itself returns,* by a direct call on the host as the gateway's
   user, with botocore 1.44.6:

   ```text
   messageStart {"role": "assistant"}
   contentBlockDelta, contentBlockDelta, contentBlockStop
   messageStop {"stopReason": "stop_sequence"}
   metadata {"usage": {"inputTokens": 30, "outputTokens": 14, "totalTokens": 44}, ...}

   converse: stopReason: stop_sequence | additionalModelResponseFields: {"stop_sequence": "5"}
   ```

5. *The restart,* from the backlog line filed by `aws-single-host`. After one
   `systemctl reboot`:

   | Check | Result |
   |---|---|
   | Firewall rules for the metadata address | The three rules back, in order, and the one for containers |
   | A request for the role's credentials | Refused for `lab-as`, `lab-mcp`, `lab-model`, `lab-tools` and `ec2-user`; answered for `lab-gateway` |
   | Power-off | Scheduled again, three hours after the restart |
   | The boot-time unit | Active, finished in the same second the services started |
   | Services | Four active; the authorization server failed, as documented, because Keycloak does not come back |
   | The gateway | Still set to the Bedrock backend |

   This is the first live proof of the boot-time unit, which was added after the
   previous task's live run.
6. *Removal.* `DELETE_COMPLETE`, and the nothing-left commands printed nothing.
   The owner deactivated the lab user's access key afterwards.

**Bedrock calls made:** four, each about 30 input and 14 output tokens, to Claude
Haiku 4.5 through the `us.` inference profile.

**Spending.** Not read from AWS: the billing data lags by a day. Estimated at about
2 cents for the host, which ran for about twenty minutes, and a small fraction
of a cent for the four calls. The criterion asks for what AWS shows by then; on the
day, AWS showed nothing yet.

**Not checked.** A request with more than one stop sequence. A second model. The
hardware signer with this host. Whether a newer SDK or model returns the field in
a stream.

## One mistake in the process

Claude gave the owner a command long enough to wrap when pasted. It split in two,
and the first half, a `describe-stacks` without its stack name, was refused by
AWS. Nothing was changed. The two commands were put in a short script instead.

## Checks shown to be tested

Nineteen changes were each made on their own to the final probe, its tests run,
and the file restored. All nineteen were caught. That took three rounds: of the
first twelve, one was not caught until two test cases were added; the verifier
then found six more that passed, tests were added, and the whole list was run
again.

They are: the stop reason or the sequence not checked; empty text or text past the
digit accepted; only the plain reply or only the stream deciding; an unfinished
stream counting; the second request not streamed; no stop sequence sent; the
option allowed without DPoP; a failure exiting with code 0; and, from the
verifier, a failing reply's text printed, the printed flag computed loosely, the
option not reaching the check, the verdict discarded, no proof sent, more tokens
asked for than the route allows, and a failed request reported as a failure of
component 5.

`use-bedrock.sh` is held by no test. It was checked by two container rehearsals
and, in its first version, by the live run.

## Verification

An independent verifier agent, with no AWS access, could not make the check pass
wrongly, and confirmed that the adapter returns `stop_sequence: null`, present and
not left out, for a stream shaped like live Bedrock's. It found the following.

1. *Nothing held "never prints the reply's text" on the failing path,* which is
   the path live Bedrock takes today. Tested now.
2. *The documented output was in an order a terminal does not show.* Corrected in
   the README and above.
3. *The README understated what the switch does to the MCP run.* It said the run
   no longer calls a tool; in fact the gateway refuses the request, and there is
   no way back to the mock on the same host. Corrected.
4. *A line in the gateway's README still said offline tests only.* Corrected.
5. *A refused request was reported as a failure of component 5,* and the first
   reply's facts were lost if the second request failed. Fixed in the probe.
6. *Six changes no test caught.* Tests added; see above.
7. *Small holes in the switch script:* a silent exit when the identity lookup
   fails, and no check on the account number or Region names. Fixed and rehearsed.
8. *One observation was worded as a general fact.* The READMEs and the backlog
   line now say which model and when.
9. *The record's timing and two sentences were loose.* Corrected above.
