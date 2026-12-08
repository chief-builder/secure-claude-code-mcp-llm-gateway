# Outcome: broker-interactive-session

Release: 0.10.0 (not yet planned) · Roadmap line: `broker-interactive-session`
Spec and plan approved by the owner on 2026-12-07.

Status: done. Built, checked offline and against the mock model, merged
([pull request 76](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/pull/76)),
and rehearsed live on the AWS host with a real model on 2026-12-08.

## What was built

- **`--interactive` on the broker.** After the usual sign-in and checks the
  broker starts Claude Code on its own terminal with no prompt, in `default`
  permission mode, with the first-run questions answered in the broker's
  throwaway configuration folder. The session ends when the person leaves or
  when the token expires; then the broker stops Claude Code, puts the terminal
  back, says so and exits 0.
- **A Bedrock route may allow up to 10,000 output tokens** instead of 128, in
  the gateway's route check, the AWS route script and the broker's Bedrock
  profile.
- **Documents:** the broker's, gateway's, AWS and root READMEs, a concept page
  with two diagrams ([An interactive session](../../../../docs/concepts/interactive-session.md)),
  and a script for the recording ([A demo to record](../../../../docs/demo.md)).

Decisions made on the owner's behalf are in [notes.md](notes.md), with what
each unit showed.

## How it was shown

| Check | Result |
|---|---|
| Seven test suites on this Mac | mock-llm 27, mock-mcp 28, oauth-lab 34 (13 live Keycloak tests skipped), oauth-as 251, gateway 578, broker 175 (15 hardware tests skipped), tools 185 |
| Lint, docs check, `shellcheck` | clean |
| Property mutants | 210 of 210 caught |
| AWS host rehearsal in Docker | passed |
| Broker and gateway suites on Linux, Python 3.12 | passed (see notes for the commit) |
| Real Claude Code 2.1.337, real broker and gateways, mock model, one sign-in by the owner | typed message answered, lab tool called, left with Ctrl-C, ended by itself at 300 seconds, clean screen |
| Live on AWS with Claude Haiku 4.5, the owner typing | passed, see below |

Checks shown able to fail, by breaking the code and seeing a test fail: the
route bound in both directions, and 26 behaviours of the new option (17 listed
in the notes, 3 for the held log, and 6 added after the verifier's pass: Claude
Code's error output, the kill and the terminal's restoring on a second stop,
each half of the terminal check, and not signalling a process that has left).

## The verifier's findings and the answers

An independent verifier tried to refute the work. It confirmed seven things.

1. **The person can run a shell command (`!`) and attach a file (`@`) at Claude
   Code's prompt, and both go to the model. The documents said nobody could.**
   Reproduced. A rule denying the file tool stops the attachment; nothing
   tried stops `!` (the `--restricted` option, a list of disallowed tools, a
   deny rule), and Claude Code's documentation names no switch for either.
   *Answer: documented, not prevented.* The model still cannot read files or
   run commands. The person can, as in any terminal, and what they bring in is
   sent to the model through the gateway. The shell such a command runs in
   holds the session secret and no token or key. The four false statements are
   corrected, the spec's non-goal is amended, and the demo script says what
   not to type. **This is the owner's to overrule:** a deny rule for the file
   tool could be added, which would stop `@` and leave `!`.
2. **A reply near 10,000 tokens is cut at 60 seconds, a limit the documents did
   not connect with the raised limit.** True: the gateway and the broker each
   allow one request 60 seconds. *Answer: documented.* The three limits a long
   reply can meet are now named together. Whether a real model reaches 60
   seconds is for the live rehearsal to show.
3. **A second stop during clean-up left the terminal unusable and Claude Code
   running.** *Fixed.* The kill and the terminal's restoring are now reached
   however the wait ends; a test stops the broker twice against a Claude Code
   that ignores the first request.
4. **Stopping by process number leaves the real program behind when `--claude`
   is a wrapper that does not `exec`; and a number could be signalled after its
   process had gone.** *The second is fixed:* an interactive child is signalled
   only while it runs, with a test. *The first is accepted and documented:* the
   installed Claude Code is one program and starts no others in a session. The
   alternative, a process group of its own that is made the terminal's
   foreground group, is more code on the broker's local side than the case is
   worth.
5. **Either half of the "needs a terminal" check could be removed unnoticed.**
   *Fixed:* three test cases, one for each half and one for both.
6. **Claude Code's error output went into the broker's log file in the
   documented command.** *Fixed:* in an interactive session it goes to the
   screen, with a test. The log file holds the broker's lines only.
7. **Small untruths:** "five minutes" where the token can be shorter; "after
   the sign-in"; "never lost" for held log lines; a failed sign-in is silent
   when the log goes to a file. *Fixed in the wording:* the end line no longer
   names a length, and the README says what is exact, what is lost when the
   broker is killed, and where to look when the broker returns at once.

What the verifier tried and could not break: the fixed-prompt mode is the same
as on `main` except the one variable and the limit; held log lines are written
once and after the terminal is back; a failure before Claude Code starts; a
single stop, the expiry and a normal exit with the real Claude Code; what
Claude Code is given; the route bound; the documents' commands and links.

## The live rehearsal on AWS (2026-12-08)

The owner created the host from `main` at `32b670c` with their own AWS user,
and the host was switched to Amazon Bedrock with tool use (Claude Haiku 4.5,
through the `us.` inference profile). The gateway's tool check passed in both
reply forms. Then the owner held two sessions in their own terminal, following
[A demo to record](../../../../docs/demo.md), with the broker's log in a second
window.

| | What was typed | What happened |
|---|---|---|
| `synthetic-employee` | A question asking for about 150 words on DPoP | A streamed answer of several paragraphs, complete, well past the old limit of 128 tokens |
| | "Use a tool to echo the text HELLO_FROM_THE_DEMO…" | Claude Code called `lab_echo`; the model reported the text |
| | "Add 2 and 3 with a tool." | The model said the only tool it has is `lab_echo`, and gave the sum itself |
| `synthetic-analyst` | "Add 2 and 3 with a tool" | Claude Code called `lab_add`; the model answered 5 |
| | Nothing more, until the token expired | The broker ended the session itself |

What the logs show:

- The broker's log for the second session: 20 lines, every one an event name
  with request IDs or the web server's own start-up lines. It ends with
  `session_ended`. Nothing typed is in it.
- The MCP gateway's log on the host: `tool_called` for
  `synthetic-gateway-subject-01` with `lab_echo`, twice, and for
  `synthetic-gateway-subject-02` with `lab_add`, once. The first user's second
  call is one the screen did not show: asked to add, the model tried the only
  tool it had before answering.
- After the second session the broker's temporary folder was gone and no
  broker was running.

The screen showed Claude Code only, with its two expected warnings at the
start. No first-run question appeared. No reply was cut off, so neither the
1 MB limit nor the 60 seconds was reached; the longest reply took 4 seconds.

Not covered: the Secure Enclave signer with `--interactive`, a reply long
enough to meet a limit, and a second Mac.
