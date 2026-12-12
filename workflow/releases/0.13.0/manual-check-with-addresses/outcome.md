# Outcome: manual-check-with-addresses

Status: merged on 2026-12-11 (pull request 103).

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
exit code 2. Shortened option names are off, as everywhere else. `-h` prints the
usage and ends with exit code 0 without running a check or printing "passed".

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
  for seven argument lists, six lists that must stop the script, and, with the
  two checks replaced by stand-ins, which check the script runs for six lists.
  They run in CI, which has no Claude Code. With the old comparison put back,
  the two cases that carry an addresses file fail.
- After that last change the script was run again: its three modes, `--mcp`
  with the second address set, and `--mcp extra`, with the same results.
- The existing test that every program taking the option refuses a shortened one
  now counts ten programs, this script among them. A new entry in the list of
  deliberate mistakes, M-ADDR-2p, allows shortened names in the script and must
  be caught by that test.
- Suites on this Mac: mock-llm 27, mock-mcp 33, oauth-lab 143 (23 live skipped),
  oauth-as 262, gateway 660, broker 285 (22 hardware skipped), tools 185; lint and
  docs check pass. The gateway and sign-in suites were run again after the
  verifier pass; the others ran before it, and it changed only the script and
  its test.
- The property tests' whole list of deliberate mistakes was rerun, because it
  names a test file this task changed: 253 of 253 caught, the new entry among them, and 253 of 253 again after the verifier pass. The model checking list was not
  rerun; it names none of the files changed.
- Not run: the Linux container run. The script starts Claude Code, but how it
  does so did not change.

## Widened once

No other Python program in `components` or `tools` chooses what to do by
comparing its arguments by hand; the rest use a parser. Two shell scripts under
`deploy/aws` do, and a mistyped word there silently chooses the other
behaviour; that is filed in the backlog as `aws-script-arguments`.

## Not verified

That the checks pass against a lab that really listens on the second set of
addresses. In these checks the server side runs in one process, reached without
a network, and the only port opened is the broker's local one for Claude Code.
The addresses matter only as the names in tokens and proofs; the verifier read
them there. Whether Claude Code itself opens a short connection elsewhere was
not captured.

## Verifier pass, 2026-12-11

Verdict: holds, with caveats. It found no argument list that runs a different
check than asked and ends with exit code 0, in 38 lists and on Python 3.12 as
well. With the second address set it read the issuer, the audiences and the
proofs' addresses in all three modes, all from the file. It left no process
running.

| Finding | Answer |
|---|---|
| The tests called only the function that reads the arguments. The broken line was in the start-up block, which no test ran; the old comparison could come back with every test passing | Fixed: the start-up is a function, `main`, and a test runs it with stand-ins for the two checks. It fails with the old comparison |
| `deploy/aws/host-setup.sh` compares its first word only with `prepare`, so `prepar` runs the whole set-up; `use-bedrock.sh` knows `prepare` and `tool-use` only in that order | Filed in the backlog as `aws-script-arguments`. The owner runs these by hand from the README's blocks; a change there needs the host rehearsal |
| `-h` ends with exit code 0 without running a check | Left: it prints the usage and no "passed" line. Said above |
| "One process" was not exact, and "only the broker's port" was seen in a few samples, not captured | Reworded above |
| The READMEs that show the three commands do not mention `--addresses` | Left: the script's own help does, and the three commands are what a release runs |
