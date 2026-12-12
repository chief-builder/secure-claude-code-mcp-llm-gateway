# Outcome: manual-check-with-addresses

Status: in review

A bug fix small enough that this page is its whole record: the problem, the
cause, the fix and the proof.

## The problem

`components/gateway/manual_claude_check.py` is the offline check with the
installed Claude Code. It has three modes: the text-only profile with no option,
MCP mode with `--mcp`, and MCP mode with the Bedrock adapter with
`--bedrock-mcp`. Given `--mcp --addresses FILE`, it ran the text-only check and
reported success. A release relies on these three checks, and they are not in
CI, so a check could be recorded as passed without having run.

## Root cause

The script chose its mode by comparing its whole list of arguments with
`["--mcp"]` and with `["--bedrock-mcp"]`, and ran the text-only check for
anything else. So any further argument, an addresses file or a typing mistake,
chose the text-only check without a word.

The addresses file itself was already read. The script imports the gateway and
the broker, and those take their addresses from `lab_addresses`, which reads
`--addresses FILE` from the command line as it is loaded. Only the choice of
mode was wrong.

## The fix

The script reads its arguments with a parser, as the lab's other programs do:
`--mcp` or `--bedrock-mcp` (not both), and `--addresses FILE`, declared with the
shared `lab_addresses.option`. Anything else stops it with a usage message and
exit code 2. Shortened option names are off, as everywhere else.

## How it was proven

All on 2026-12-11, offline, with Claude Code 2.1.337.

- Reproduced: before the fix, `--mcp --addresses FILE` with the suites' second
  address set printed "Offline Claude Code adapter check passed", the text-only
  check's line, and ended with exit code 0.
- After the fix the script was run eight ways. With no option, `--mcp` and
  `--bedrock-mcp`, each with today's addresses and with the second set, it
  printed the line of the mode asked for and ended with exit code 0. `--mcp
  extra` and `--mcp --addr FILE` stopped with exit code 2.
- New tests in `components/gateway/tests/test_manual_claude_check.py`: the mode
  for seven argument lists, and six lists that must stop the script. They run in
  CI, which has no Claude Code, because they test only the choice of mode.
- The existing test that every program taking the option refuses a shortened one
  now counts ten programs, this script among them. A new entry in the list of
  deliberate mistakes, M-ADDR-2p, allows shortened names in the script and must
  be caught by that test.
- Suites on this Mac: mock-llm 27, mock-mcp 33, oauth-lab 143 (23 live skipped),
  oauth-as 262, gateway 653, broker 285 (22 hardware skipped), tools 185; lint and
  docs check pass.
- The property tests' whole list of deliberate mistakes was rerun, because it
  names a test file this task changed: 253 of 253 caught, the new entry among them. The model checking list was not
  rerun; it names none of the files changed.
- Not run: the Linux container run. The script starts Claude Code, but how it
  does so did not change.

## Widened once

No other program in `components`, `tools` or `deploy` compares its whole
argument list; the rest use a parser or fixed positions.

## Not verified

That the checks pass against a lab that really listens on the second set of
addresses. These checks run everything in one process and open only the
broker's own local port, so the addresses matter to them only as the names in
tokens and proofs.
