# Spec: bedrock-rejected-reason

Consumes: [intent.md](intent.md)
Status: **approved** (by the owner on 2026-12-10)

**Behavior.** When the Bedrock adapter refuses a reply from Bedrock, it writes one
log line of its own before the gateway's line for the request:

`bedrock event=reply_refused reason=<word> gateway_request_id=<id>`

- `<word>` is one of a fixed list in `bedrock.py`. Each word names one group of
  checks:

  | Word | The check that refused |
  |---|---|
  | `event_shape` | a stream event is not an object with exactly one member holding an object |
  | `stream_error` | Bedrock sent an error event in the stream, other than throttling |
  | `throttled` | Bedrock sent a throttling event in the stream |
  | `event_order` | an event of an unknown kind, or one that may not come at this point, or with the wrong block number |
  | `role` | the reply is not from the assistant |
  | `content` | a block or a piece of text does not have the expected members |
  | `tool_call` | a tool call has an unexpected member or type, an ID of the wrong form, or names a tool that was not offered |
  | `tool_input` | a tool call's input is not one JSON object, or a piece of it has the wrong shape |
  | `stop_reason` | the stop reason is unknown, or disagrees with whether a tool was called |
  | `usage` | the token counts are missing or not whole numbers from zero up |
  | `too_large` | the reply, one event of it, or a tool call's kept input is over the size limit |
  | `incomplete` | the stream ended before its stop and its usage arrived |

- The line is written for a refusal before the first byte is sent to the caller
  (the gateway then logs `bedrock_rejected`) and for one in the middle of a stream
  (the gateway then logs `bedrock_failed`). Today neither has a reason.
- `gateway_request_id` is the gateway's ID for the request, the same one in the
  gateway's own line, so the two lines can be matched. If the ID does not have the
  gateway's form, the line is written without it.
- A request turned away because the adapter is already serving one writes
  `bedrock event=busy gateway_request_id=<id>`.
- An error from the AWS library keeps its existing line, `bedrock event=sdk_error`
  with a category and a code. No second line is written for it.
- A reply refused after the caller has left writes no line: nobody is waiting, and
  the gateway logs `client_disconnected`.
- What the caller receives is unchanged: the same status, the same body, and no
  reason in either.

**Scope.** `components/gateway/bedrock.py` and its tests; the "Limits" paragraph
and the table in `docs/concepts/when-a-request-fails.md`; the gateway's README
where it lists log lines.

**Non-goals.**

- A reason for a request the adapter refuses before sending it
  (`bedrock_request_rejected`, a 400). The caller wrote that request and can see
  it; the gap that cost time was in Bedrock's reply.
- A reason inside the gateway's own line. `gateway.py` holds the checks both
  gateways share and its lines have one form, an event and a request ID. The
  adapter already explains itself in a line of its own just before
  (`sdk_error`, `worker_not_started`); this follows that.
- A finer word than the group. The word says which function to read, not which
  comparison failed.
- A reply from the library that lacks a member the adapter reads without checking
  (an ordinary reply with no `output`, for instance). It already gets the
  `sdk_error` line with the category `UnexpectedError`.
- Any change to a check, to a status code, or to the mock backend.

**Other requirements.** The reason is a constant from the code. Nothing from
Bedrock's reply, the request or the tool names reaches the line.

**Acceptance criteria.**

- [x] For each word in the table, a test feeds the adapter a stand-in reply that
      breaks that check and finds the line with that word and the gateway's
      request ID. The list of words in the test is compared with the list in the
      code, so a word without a test fails.
- [x] A test with a refusal before the first byte and one with a refusal in the
      middle of a stream both find the line, next to `bedrock_rejected` and
      `bedrock_failed`.
- [x] A test puts a marker string in the refused reply's text, tool name, tool
      input and call ID, and finds it nowhere in the log.
- [x] A second request while one is being served logs `bedrock event=busy`.
- [x] An AWS library error logs `sdk_error` and no `reply_refused` line.
- [x] The caller's status and body for each case are what they were before; the
      existing tests pass unchanged.
- [x] `docs/concepts/when-a-request-fails.md` names the new lines and no longer
      says a refused reply has no reason in the log.
- [x] All suites, the linter and the docs check pass; the `gateway` suite also on
      Linux with Python 3.12, because the adapter runs a thread.
- [x] An independent verifier pass, with its findings answered in the task's record.

**Open questions.** None for the owner beyond the two choices this spec makes: the
reason goes in the adapter's own line, not the gateway's; request refusals are left
out.

**Changed during the build.** Two things the verifier's pass added, both inside the
approved behavior:

- The AWS library raises an error event in a stream instead of handing it over, so
  `stream_error` and `throttled` would never have been logged against real
  Bedrock. The adapter now gives the raised error the same two words. The status
  stays what it was, 502.
- An ordinary reply whose tool input holds a number that cannot be written, or is
  nested too deep, was logged as `sdk_error`. It is now `reply_refused
  reason=tool_input`. The status stays 502.
