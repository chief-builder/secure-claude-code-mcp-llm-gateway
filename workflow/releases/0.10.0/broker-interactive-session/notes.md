# Notes: broker-interactive-session

Next action: none. The task is done; the owner records the demo when they choose.

## Unit 1: the output limit

- The bound is checked both ways: with it raised to 10,001 a test fails, and
  with it lowered to 9,999 the new test
  `test_route_may_allow_up_to_ten_thousand_output_tokens` fails. Before that
  test existed, lowering the bound was not noticed.
- The test routes in `lab_fixtures.py` keep 128. A route may allow less than
  the most, and the request tests use that.
- Measured: one piece of a streamed reply holding a four-letter word is 119
  bytes as the adapter writes it, so 8,811 such pieces fit in the 1 MiB limit
  on a reply. A reply near 10,000 tokens that arrives one token at a time is
  cut off; one that arrives several tokens at a time is not.

## Unit 2: the terminal trial

Real Claude Code 2.1.337 was started by a stand-in for the broker that shares
its terminal session with it, on a pseudo-terminal, against a stand-in model.
The design in the plan held, so the fallback was not needed:

- A typed message was answered, and a change of window size was redrawn at the
  new width.
- Ctrl-C twice within half a second ends Claude Code with code 0. The broker
  itself gets no interrupt: Claude Code reads the key as a key.
- Stopped from outside, and stopped at a time limit: Claude Code ended, the
  terminal's settings were back, and no process was left.
- On every end Claude Code prints "Resume this session with: claude --resume"
  and an identifier. The session it names is in the folder the broker deletes,
  so the line leads nowhere. It will be on screen in the recording; the
  documents say so.

## Units 3 and 4: the option and the five-minute end

- `launch` takes the terminal as an open file rather than a yes or no, so a
  test can hand it a pseudo-terminal.
- Each new behaviour was broken on purpose and a test noticed, 17 in all: no
  seeded configuration; "auto" permission mode; no permission mode; a session
  of its own for Claude Code; terminal not put back; a minute past the token's
  end; no minute for a fixed prompt; plugin list allowed; stopping by group; no
  audit event; no end line; the end line on every end; no terminal required;
  the fixed prompt kept; the seeded file readable by others; the terminal
  handed over without the option; the terminal never handed over.

## Unit 5: Linux

In a `python:3.12-slim` container, from a clone under the home folder: broker
suite 167 passed and 15 skipped, gateway suite 577 passed and 1 skipped (at
commit `b8fd559`, before the log fix and its four tests).

## Unit 6: real Claude Code, the real broker, the mock model (2026-12-07)

A fresh lab from the quickstart's blocks and the MCP document's, in a clone
under the home folder: Keycloak, the authorization server, both gateways, the
mock model and the mock tool server. The owner signed in once as
`synthetic-employee`. The broker was started with `--mcp-gateway-ca` and
`--interactive` on a pseudo-terminal and Claude Code 2.1.337 was typed to by a
script. Three runs:

1. Left with Ctrl-C twice. No first-run screen; a typed message was answered;
   the mock model asked for `lab_echo`, Claude Code called it through the broker
   and the MCP gateway, and the reply held the result; broker exit code 0; the
   terminal's settings were back; no process left.
   **Found:** the broker's own log lines were written over Claude Code's screen.
2. Left alone until the end. The end line appeared 300 seconds after the
   session started, with a `session_ended` event; exit code 0; terminal back;
   no process left.
3. As run 1, after the fix below: nothing but Claude Code on the screen during
   the session, and every log line written after it left.

The lab, the clone and Keycloak's container were removed afterwards.

Not covered here: a real model, the Bedrock profile, and a person's own hands
on a real terminal window. Those are unit 10.

## Decided on the owner's behalf

- **Log lines are held while Claude Code has the screen** (`held_log`). The
  spec did not foresee the broker's log landing on the screen. If the log goes
  to the terminal, the lines are kept and written when the session ends; sent
  to a file, they are written as they happen. Nothing is dropped, and nothing
  new is logged. The documents and the demo send the log to a file, which also
  gives the recording a second window to show.
- **The roadmap line stays "in progress" in this pull request.** The live
  rehearsal on AWS needs the merged code on the host, so it comes after; a
  small second pull request records it and closes the line.
- **The spec's eighth criterion names the wrong user.** It is the first user,
  `synthetic-employee`, who has no adding tool; the second has both. The demo
  script has it the right way round.
- **Stale test counts** in three READMEs are filed in the debt register, not
  fixed here. The broker's count, which this task changes, is corrected.

## Unit 8: the verifier

Seven findings, answered in [outcome.md](outcome.md). Two changed code (the
clean-up on a second stop, Claude Code's error output), two added tests only,
and three are documented. The one the owner may want to overrule is the first:
`!` and `@` at Claude Code's prompt.

The Linux check was run again on the final code (`4299d42`): broker suite 175
passed and 15 skipped. Its first run there failed one new test, for a reason in
the test: a killed child nobody had waited for still counted as running. The
test now waits for the child. Two pitfalls were added to `workflow/PROJECT.md`.
