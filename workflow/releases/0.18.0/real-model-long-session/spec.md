# Spec: real-model-long-session

Status: approved by the owner on 2026-12-19, with every recommended choice: session A
lasts 30 minutes, the second model is Claude Sonnet 4.5, and the counting script is used.

Roadmap line: `real-model-long-session`, release 0.18.0, capability "Gateway and
inference". Playbook: investigation, adapted. The question is answered by a live run,
not by reading, so the task has a branch, a record and a pull request, as
`broker-timing` had. Component code changes only if the run finds a fault.

## The question

What does a person meet in a long typed session with a real model on Amazon Bedrock?
So far a real model has answered fixed prompts and short typed sessions: the longest
lasted eight minutes with three renewals, on 2026-12-10, with one model (Claude
Haiku 4.5), and nobody looked at whether requests overlap, what an interrupted reply
does, or how a long reply ends.

Five things to find out:

1. Does a typed session go on through many renewals, with a real model answering
   before and after each?
2. Do replies arrive as a stream, piece by piece, and not all at once at the end?
3. Does a second model work with nothing changed but the route?
4. How often does a request arrive while the broker is busy with another, and how
   long does it wait? This decides whether `broker-lock-per-gateway` is worth doing.
5. How often does a prompt typed just after an interrupted reply fail? This decides
   how much `broker-busy-after-interrupt` matters.

## The run

One AWS host, made from this branch as [the AWS page](../../../../deploy/aws/README.md)
says, with the administrator's key, switched to Bedrock with tool use. On the Mac:
the broker with `--interactive`, `--text-only`, `--model lab-claude-text`, MCP mode
(the mock tool server only) and the Secure Enclave key. Two sessions, one after the
other, both as `synthetic-employee`:

| Session | Model | Length | Renewals expected |
|---|---|---|---|
| A | Claude Haiku 4.5 (`us.anthropic.claude-haiku-4-5-20251001-v1:0`) | 30 minutes | about 9 |
| B | Claude Sonnet 4.5 (`us.anthropic.claude-sonnet-4-5-20250929-v1:0`) | 12 minutes | about 3 |

A token lasts five minutes and the broker asks for the next with two minutes left, so
a renewal comes about every three minutes. Between the sessions the owner runs the
switch to Bedrock again with the second model; the host's role is given both models
when the stack is created.

### What is typed

A sheet with the prompts, in order, is written before the run and kept in the task
folder. In outline, for each session:

- Short questions with pauses of different lengths between them, one pause longer
  than three minutes, so that a renewal happens with nothing in flight.
- Two requests that use a tool, one of them asking for the tool three times in one
  reply.
- Two long replies: about 1,500 words, and one asked to be as long as the model will
  make it. The second is expected to be cut, by the 60 seconds one request may take
  or by the route's 10,000 output tokens. Both are listed limits; the run shows which
  comes first and what the person sees.
- Interrupts: Esc during a reply, then the next prompt typed at once. Six times in
  session A and four in session B, half early in the reply and half late.
- Whatever else the owner wants to type. Nothing private: it goes to a real model.

### How the two counts are made

The broker's log has no times and no line for a request's arrival, so it cannot say
whether a request waited. For this run the broker is started through a small script
kept in the task folder, as `broker-timing` kept its probes. It runs the unchanged
broker and adds two things: a time on every log line, and one line, with the wait in
milliseconds, whenever a request finds the broker's turn taken. Like every log line,
it holds an event name and a number, and no content. No file under `components/`
changes.

- Count 4 is the number of those lines against the number of requests, with the
  longest wait.
- Count 5 is, of the ten interrupts, how many next prompts failed. The broker's log
  shows a failed request, and the gateway's log on the host shows the adapter
  refusing it as busy.

## What counts as shown

- **A long session**: session A lasts at least 25 minutes with at least 6 lines
  `session_renewed`, a model reply before the first and after the last, and the same
  number of sign-in exchanges on the host as the renewals need. It ends when the owner
  leaves, with exit code 0 and no process left.
- **Streaming**: for the 1,500-word reply the timed log shows the reply's start and
  its end seconds apart, and the owner saw the words appear as they were written. The
  gateway's streamed probe (`lab_invoke.py --stop-sequence-check`) passes for each
  model.
- **More than one model**: both sessions get replies and a tool call, and the
  gateway's log on the host has Bedrock `response` lines after each switch. The tool
  probe (`--tool-check`) passes for each model.
- **The two counts**: reported as numbers, whatever they are. "None waited" and
  "every interrupt failed" are both results.
- **No secret and no content** in the broker's log or the host's three service logs,
  and no traceback.

Anything else that goes wrong is a finding. Each is fixed in this task if it is small
and its cause is plain, or filed on the backlog with what was seen. A fix to token
checks, DPoP, replay, keys or the broker's local boundary stops for plan approval
first, as always.

## Not in this run

- A session that reaches the one-hour limit. Tests cover it; seeing it live means
  the owner keeps the Mac awake and unlocked for an hour. See the first decision
  below.
- GitHub's tool server. It would put real GitHub tokens on the AWS host, which the
  agreed exception does not cover.
- The second user, a second Mac, a Windows laptop, and the software key.
- Models that are not Claude, and images or thinking, which the route does not carry.
- Any change to the lock or to the adapter. The run only counts.

## Cost

- The host: about 5 cents an hour, for about two hours.
- Bedrock: an estimate, not a quote. With prompt caching off, every request sends the
  whole conversation again. Allowing a million input tokens and 60,000 output tokens
  for each session: about 1.30 dollars for Haiku 4.5 and about 3.90 for Sonnet 4.5
  at the list prices I know (1 and 5 dollars, and 3 and 15 dollars, for a million
  input and output tokens).
- In all: **expect under 6 dollars**, most of it session B. The record will give the
  token counts if the logs have them, and the owner's bill is the real figure.

## What the owner does by hand

1. Before the day: check in the Bedrock console that the account may use both
   models, and activate the lab's AWS user's access key.
2. Run the scripts with the `aws` commands (create the stack, read the host's
   fingerprint, the two switches to Bedrock, the logs from the host, delete the stack
   and the left-over check). They are built from the page's blocks by their text and
   shown before they are run.
3. Sign in to Keycloak in the browser, once for each session and for each probe.
4. Type both sessions at the Mac, about 45 minutes, with the screen unlocked: the
   Secure Enclave helper stops when it locks.
5. Delete the stack, and make the access key inactive again.

About two hours of the owner's time in one sitting. Everything else is prepared
beforehand: a fresh clone under the home folder, a lab folder of its own
(`LAB_HOME`), the helper built from the same commit, the scripts and the sheet.
Nothing under `~/secure-claude-lab` is read: the broker's log is written into the
clone, and the host's log lines are fetched into it by a script the owner runs.

## What the task leaves behind

- `outcome.md` in this folder: what was run, the counts, what was shown and what was
  not, each finding and its answer.
- The AWS page's list of last runs, the broker's README, `docs/limitations.md` and
  `workflow/PRODUCT.md` brought in line with what was seen.
- The two backlog lines updated with the counts, and a recommendation for each.
- A short section with a diagram on
  [the interactive session's concept page](../../../../docs/concepts/interactive-session.md):
  how a waiting request is counted.
- An independent verifier's pass over the record and the script before the pull
  request, with its findings answered in the record.
- The roadmap row set to shipped in the pull request, which then waits for the
  owner's word.

## Decisions for the owner

1. **How long is session A?** Recommended: 30 minutes. The hour's end has tests and
   costs an hour at an unlocked Mac. The other choice is the whole hour, which would
   show live, for the first time, a session ended by the limit.
2. **Which second model?** Recommended: Claude Sonnet 4.5, the nearest step up that
   the account is likely to have. Any Claude model the account may use will do; a
   dearer one raises session B's cost in proportion.
3. **The counting script.** Recommended: use it. Without it the run can say that
   nothing failed, but not whether a request ever waited, which is what the backlog
   line asks.
4. **When.** The run needs one sitting of about two hours.
