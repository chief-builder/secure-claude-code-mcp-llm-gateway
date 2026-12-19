# Outcome: real-model-long-session

Status: done. Both sessions were run on 2026-12-19: session A with Claude Haiku 4.5
for 53 minutes and session B with Claude Sonnet 4.6 for 28 minutes. Three findings
are on the backlog; no code was changed.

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

- For session B, a second host from the same commit, because the first had powered
  itself off after its three hours. The first read of its console did not yet have
  the fingerprint; a second read did, and it matched. The owner changed which
  models the host's role may call with a stack update, twice (see "Decided on the
  owner's behalf"). The gateway was switched to Claude Sonnet 4.6 through the `us.`
  inference profile, `us.anthropic.claude-sonnet-4-6`, and both probes passed,
  plain and streamed. The Mac's side was the same clone with new session keys in a
  second lab folder.
- The first stack was deleted by the owner, and the check for anything left over
  printed nothing. The second was still up when this record was written; it
  powers itself off at about 16:04 Eastern time and is the owner's to delete.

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

**Two requests of 45 waited for another**, 673 and 75 milliseconds. The first was
a model request that Claude Code sent while one of its own was in flight. The
second was an MCP request: the first of three tool calls in one reply, sent 75
milliseconds before the model's reply had finished arriving. Neither came near
its limit.

**No request failed after an interrupt.** The broker logged 5 callers leaving
during a request (the sheet asked for 6), 2 of them after the reply had started
and 3 within a third of a second of the request's arrival, before any reply. The
log cannot say whether those 3 were the owner's Esc or Claude Code's own doing.
The next request came 2.7 to 32 seconds later. None failed: 3 were answered in
full, one was itself interrupted, and one left before its reply began. The owner
saw no error after an interrupt.

**The session went on through a restart of the gateway** on the host at about
09:13 (see the finding below): the next request was asked for a new nonce and
answered.

## Session B: Claude Sonnet 4.6, 28 minutes

From [the broker's log](session-b-broker.log) and the three services' logs on the
second host.

| What | Seen |
|---|---|
| Length | 13:32:27 to 14:01:08 Eastern time, 28 minutes 41 seconds |
| Renewals | 9 `session_renewed`, one every 180 seconds, the first at 13:35:27 and the last at 13:59:28 |
| Model replies | 25 replies started; 19 `invocation_succeeded`, the first at 13:33:19 and the last at 14:01:03; 4 were interrupted by the owner and 2 ended in a time limit (finding 3) |
| Tool use | 7 `mcp_request_relayed`; on the host 5 `tool_called`, each naming `synthetic-gateway-subject-01` and `lab_echo`, three of them in one reply |
| Exchanges on the host | 25 `exchange_succeeded`: 20 for the session (2 at sign-in, 2 for each renewal) and 5 for the probes |
| The end | The owner left with Ctrl-C twice: exit code 0, and no broker or helper process left |
| Secrets and tracebacks | None in the broker's log or the three services' logs |

**A second model answered through the same route**, with nothing changed but the
two IDs given to `use-bedrock.sh`: text, streamed text, one tool call and three
tool calls in one reply.

**The longest reply took 58.9 seconds from its first piece to its last and
finished.** The whole request, from its turn at the broker to its end, took 59.8
seconds: 0.2 seconds short of the 60 one request may take. It was the essay asked to be as long as possible. A
renewal happened while it was being written (13:53:27) and the reply went on. The
log does not say whether the model ended it or the route's 10,000 output tokens
did. Of the 19 replies that finished, 5 took more than a second between their
first and last piece.

**Two requests of 34 waited for another**, 1,469 and 127 milliseconds. As in
session A, the first was a model request sent while another was in flight, and
the second was the first of three tool calls in one reply, sent before the
model's reply had finished arriving.

**No request failed after an interrupt.** The owner interrupted four replies, 1 to
3 seconds after each had started, and typed the next line at once. The next
request arrived 2.4 to 3.4 seconds after the interrupt and was answered, every
time.

**The session went on after a six-minute pause** with two renewals in it, and the
model still had the conversation.

**Two requests for a 1,500-word text failed with "API Error: 504"** (finding 3).
The owner then asked for 300 words, which was answered, and made the interrupts on
500-word requests as the sheet says.

## What the two sessions say about the two backlog faults

- **`broker-lock-per-gateway`** (an MCP request waits for a model reply): met
  twice, for 75 and 127 milliseconds. 4 of 79 requests waited: 2 model requests,
  the longer for 1.5 seconds, and 2 MCP requests. Each MCP request was a tool
  call that Claude Code started as soon as the model had asked for it, while the
  last pieces of that same reply were still arriving, so it waited for the end
  of a reply and not for a whole one. An MCP request has 35 seconds. A wait of
  seconds would need something neither session had: a tool list refreshed, or a
  second tool server asked, in the middle of a long reply. Recommendation: leave
  it on the backlog and do not build it for what these sessions showed.
- **`broker-busy-after-interrupt`** (a request just after an interrupt fails): not
  met after 9 requests that the caller left, across both models. The next request
  came 2.4 to 32 seconds later; a person does not type faster. A script could. Recommendation: leave it
  on the backlog as a fault a person does not meet.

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
   cause is not known. The same line was put on the second host before session B,
   and with Claude Sonnet 4.6 the refusal did not come in 5 tool calls. Filed on
   the backlog as `bedrock-refusal-says-which`: the refusal's log line should
   name the event and the adapter's state, so that the next one explains itself.
2. **Bedrock refused three models that the console lists.** Claude Sonnet 4.5
   with `ResourceNotFoundException`, on the first host; its words were not seen.
   Claude Sonnet 5 with `AccessDeniedException`, on the second host. The lab's
   log keeps the error's code and not its words, so a second temporary line on
   the host logged the words, letters only: the model "is not available for this
   account", with a pointer to AWS Sales. The owner then got the same words in
   the Bedrock console for Claude Sonnet 5 and Claude Sonnet 5.5, signed in as
   the account's own user. So the cause is the account and not the lab, and
   nothing in the lab can change it. Claude Sonnet 4.6 answered in the console
   and then through the lab. Two things follow, both filed under
   `bedrock-refusal-says-which`: the AWS page should say to try a model in the
   console before naming it to the stack, and the log could say more than the
   code when Bedrock refuses a model.
3. **A reply that sends nothing for 15 seconds is ended, and Claude Code shows
   "API Error: 504".** At 13:33:38 Bedrock accepted the request for 1,500 words
   and the reply began; 15.0 seconds later the gateway logged `bedrock
   event=sdk_error category=ReadTimeoutError` and `bedrock_failed`, and the
   broker `gateway_timeout`. Claude Code tried again by itself and that try
   ended the same way after 15 more seconds, without a reply starting. The owner
   sent the line again at 13:35:39 with the same two results. Two limits of 15
   seconds ended the first try together. The gateway's connection to Bedrock
   waits that long for the next piece (`read_timeout=15` in `workload_client`,
   `components/gateway/bedrock.py`), and the gateway then logged `bedrock_failed`,
   its event for 502. The broker's connection to the gateway waits just as long
   (`https_client` in `components/broker/broker.py`); it gave up at the same
   moment, and the 504 Claude Code showed was the broker's. Raising one of the two
   would not change what the person sees. The second tries differ on the host:
   Bedrock had not accepted them when the broker left, and the gateway logged
   `client_disconnected`. Why Claude Sonnet 4.6 sent nothing for that
   long is not known. Requests for 300 and 500 words were answered, and so was
   the longest essay, which streamed for 58.9 seconds. Claude Haiku 4.5 was given
   the same 1,500-word line in session A and answered it. One guess, not
   checked: the model put the text into a tool call, right after a line that
   asked it to echo with a tool, and Bedrock sends a tool call's input only when
   it is complete. Filed on the backlog as `bedrock-quiet-reply-ended`, and listed
   as a limitation.

## Decided on the owner's behalf

- **A temporary log line on the host's own copy of the adapter**, three times:
  the detail of a refused reply (both hosts), which resource a refusal names, and
  the refusal's words with every digit removed (second host). Each needed a
  restart of the host's gateway; one came in the middle of session A. No file in
  the repository was changed, and the hosts are deleted.
- **Session A was continued after the refused reply**, not started again, and ran
  for 53 minutes where 30 were planned.
- **The second model is Claude Sonnet 4.6**, not Claude Sonnet 4.5 as the spec
  says: the owner chose it after Bedrock refused the others.
- **The stack update that names the models** was written for this run from the
  AWS page's block for a changed address, with `ModelArns` as the one value that
  changes. The page does not have it as a step. The owner ran it once with the
  placeholder words by mistake, which allowed two names that match no model, and
  once with the real IDs. The lab's AWS user was allowed to make the change.
- **Five interrupts were logged in session A** where the sheet asks for six.

## Not shown

- A reply cut by the 60 seconds or by the 10,000 output tokens. One request came
  within 0.2 seconds of the first.
- An MCP request that waits for a whole model reply. Two waited for the end of
  one.
- In session A, a model reply before the first renewal, which the spec asks for:
  the owner typed the first line after it. Session B had one.
- Token counts and the cost. The logs have no counts; the owner's bill is the
  figure.
- A request sent within a second of an interrupt: a person does not type that fast.
- A session that reaches its one hour. The longest was 53 minutes.
- Why one reply was refused for its order, and why Claude Sonnet 4.6 went quiet.
- Any model that is not Claude, the GitHub tool server, a second user, the
  software key, and Windows: none was in the run.

## The verifier's findings

An independent verifier recounted the record from the two broker logs and the six
host logs, and read the changed pages against the code. It confirmed the lengths,
renewals, replies, tool calls, exchanges and the content of the committed logs
(times, event names and request IDs only). It found seven problems, all in what
the first draft of this record and the pages said, and all are answered here.

1. **An MCP request did wait, once in each session.** The draft said all four
   waits were model requests, having read the line after `busy=yes`, which is the
   previous request's end. Corrected here, in the roadmap, the broker's README
   and the concept page, and the recommendation now rests on how short the waits
   were, not on there being none.
2. **The 504 was the broker's limit, not the gateway's alone.** Corrected in
   finding 3, the limitations page and the backlog line.
3. **"1.1 seconds short of the limit" was measured from the first piece.** The
   whole request was 0.2 seconds short. Corrected.
4. **"Every one was answered" and "3 to 32 seconds" were too strong.** Corrected
   to what the logs show: none failed, and the gaps were 2.4 to 32 seconds.
5. **Session B's log was not yet added to the commit.** Added.
6. **Two older statements said one model had called a tool.** Corrected in
   `docs/limitations.md` and `workflow/PROJECT.md`.
7. **Three items of the spec were not reported:** no reply before session A's
   first renewal, this section, and the token counts and cost. Added.

The verifier could not check what only the owner saw: the words appearing, the two
error lines, the console's refusals, the fingerprints and the deletions.

## Checks

- Live, on 2026-12-19: everything above.
- Offline: `uv run python tools/check_docs.py` and `uv run ruff check`. No
  component's test suite was run, because no component's code changed.
