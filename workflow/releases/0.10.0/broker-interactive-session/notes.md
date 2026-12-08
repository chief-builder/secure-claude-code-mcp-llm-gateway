# Notes: broker-interactive-session

Next action: unit 5, the Linux check, then unit 6, a real session against the mock model.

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
