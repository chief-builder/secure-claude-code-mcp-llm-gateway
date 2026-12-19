# Outcome: real-model-long-session

Status: in progress. Session A (Claude Haiku 4.5) was run on 2026-12-19. Session B
(a second model) has not been run: Bedrock refused the model first chosen. The
pages, the backlog and the roadmap are not yet updated.

The question, from the [spec](spec.md): what does a person meet in a long typed
session with a real model on Amazon Bedrock?

## What was run

- An AWS host made by the owner from this branch at `328cabf`, as the lab's AWS
  user, from scripts built from [the AWS page](../../../../deploy/aws/README.md)'s
  blocks by their text. The host reported that commit. The SSH fingerprint in the
  host's console output matched the one the host answered with.
- The gateway switched to Bedrock with tool use, Claude Haiku 4.5 through the `us.`
  inference profile. Both probes passed, plain and streamed
  (`stop_sequence_check_succeeded`, `tool_check_succeeded`).
- On the Mac, a fresh clone at the same commit, a lab folder of its own, Claude Code
  2.1.337, and the broker started through [the counting script](run_broker_counted.py)
  with `--interactive`, `--text-only`, `--model lab-claude-text`, MCP mode and the
  Secure Enclave helper built from the same commit. The owner signed in as
  `synthetic-employee` and typed from [the sheet](sheet.md).

## Session A: Claude Haiku 4.5, 53 minutes

From [the broker's log](session-a-broker.log), which has event names, request IDs and
times only, and the three services' logs on the host.

| What | Seen |
|---|---|
| Length | 09:08:00 to 10:01:42 Eastern time, 53 minutes 42 seconds |
| Renewals | 17 `session_renewed`, one every 180 or 181 seconds, the first at 09:11:01 and the last at 09:59:02 |
| Model replies | 30 `invocation_succeeded`, the first at 09:11:17, sixteen seconds after the first renewal, and the last at 10:01:32, after the last one. None came before the first renewal: the owner typed the first line three minutes after signing in |
| Tool use | 9 `mcp_request_relayed`; on the host 7 `tool_called`, each naming `synthetic-gateway-subject-01` and `lab_echo` |
| Exchanges on the host | 39 `exchange_succeeded`: 36 for the session (2 at sign-in, 2 for each renewal) and 3 for the probes |
| The end | The owner left with Ctrl-C twice: exit code 0, and no broker or helper process left |
| Secrets and tracebacks | None in the broker's log or the three services' logs |

**Replies arrived as a stream.** Of 33 replies that started, 13 took more than a
second between their first and last piece and 3 more than ten seconds; the longest
took 26.7 seconds. The owner saw the words appear as they were written.

**The longest reply finished.** The essay asked to be as long as possible ended by
itself. No reply met the 60 seconds one request may take, or the route's 10,000
output tokens: Claude Haiku 4.5 writes too fast for either in this session.

**Two requests of 45 waited for another**, 673 and 75 milliseconds. Both were model
requests that Claude Code sent while one of its own was in flight. No MCP request
waited, and none came near its 35 seconds.

**No request failed after an interrupt.** The broker logged 5 callers leaving
during a reply (the sheet asked for 6), 2 of them after the reply had started. The
next request came 3 to 32 seconds later, which is how long typing a line takes, and
every one was answered. The owner saw no error after an interrupt.

**The session went on through a restart of the gateway** on the host at about
09:13 (see the finding below): the next request was asked for a new nonce and
answered.

## Findings

1. **One reply from Bedrock was refused by the adapter, and Claude Code showed
   "API Error: 502".** At 09:11:19, on the request that carried the first tool
   result back to the model, the gateway logged `bedrock event=reply_refused
   reason=event_order` and the broker `invalid_gateway_response`, 0.6 seconds after
   the request was sent. The owner sent the line again and it was answered. It did
   not happen in the other 6 tool calls or 38 Bedrock replies. The log says the
   events were in an order `stream_events` in `components/gateway/bedrock.py` does
   not accept, and not which event. To learn that, a temporary log line was added
   to the adapter in the host's own copy (member names and the adapter's own state,
   no value) and the gateway restarted; the refusal did not come again, so its
   cause is not known. Not yet answered.
2. **Bedrock refused Claude Sonnet 4.5.** After the switch, the first probe ended
   with `stop_sequence_check_failed` and the host logged `bedrock event=sdk_error
   category=ClientError code=ResourceNotFoundException`. The owner's console lists
   the model. Not yet answered: the profile's ID may differ, or the model may be
   closed to an account that has not used it.

## Not shown

- A second model. Session B has not been run.
- A reply cut by a limit, and an MCP request that waits for a model's reply.
- A request sent within a second of an interrupt: a person does not type that fast.
