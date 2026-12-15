# Outcome: aws-script-arguments

Status: in its pull request, opened on 2026-12-14.

A bug fix small enough that this page is its whole record: the problem, the
cause, the fix, the proof and the verifier's findings.

## The problem

Two scripts under `deploy/aws` take a word that changes what they do, and both
compared words by hand.

- `host-setup.sh` sets up the whole host, or with the word `prepare` only the
  steps a rehearsal can run. It compared its first word with `prepare` and
  nothing else, so `prepar` or `--prepare` ran the whole set-up, and any further
  word was ignored.
- `use-bedrock.sh` takes `prepare` and `tool-use` before the model. It knew them
  only in that order. Given as `tool-use prepare`, it took `prepare` for the
  model's name.

## Root cause

Neither script had a rule for a word it did not expect. `host-setup.sh` read its
mode as "the first word, or all", and only ever asked whether the mode was
`prepare`. `use-bedrock.sh` looked for each word once, at the front, and treated
everything after as models and Regions.

## The fix

- `host-setup.sh` accepts no word, or the one word `prepare`. Anything else,
  including a second word or an empty one, prints a usage line and stops before
  anything is done.
- `use-bedrock.sh`, after taking its two words from the front, prints its usage
  line and stops if `prepare`, `tool-use` or a word that starts with `-` is among
  what remains. Nothing is written before that.

## How it was proven

All on 2026-12-14, in the host rehearsal (`bash deploy/aws/rehearse.sh`), which
runs both scripts as root in an Amazon Linux 2023 container. No AWS.

- Eight checks were added to `deploy/aws/rehearse-checks.sh` before the fix,
  each asking that a call fails and prints its usage line and nothing else.
- Reproduced, with neither script fixed: the four `host-setup.sh` checks failed.
  Each unknown word ran the real set-up and created the service users, which
  the existing check "none of those created a user, a folder or an environment"
  also reported.
- Reproduced, with only `host-setup.sh` fixed: its four checks passed, the three
  `use-bedrock.sh` checks then written failed, and the words in the wrong order
  left a routes file, which the existing check "none of those left a routes file
  or changed the unit" reported.
- With both fixed: the rehearsal passed for one Mac and for two, 325 and 366
  checks and none failed.
- `shellcheck deploy/aws/*.sh` is clean. The tools tests (185 passed), lint and
  the docs check pass.
- Not run here: the six component suites. No component file changed; CI runs
  them on the pull request.
- Not run: a real AWS host. The template calls `host-setup.sh` with no word, as
  before, and the guide's two `use-bedrock.sh` blocks are the forms the
  rehearsal accepts.

## The verifier's findings

An independent verifier tried to refute the fix and could not: it ran the
rehearsal once, tried 19 odd words on `host-setup.sh`'s first lines in a copy
(only no word at all gave the whole set-up), and confirmed that the new checks
fail against the scripts as they were. It left three findings.

1. *`use-bedrock.sh` still took a misspelt or option-style word as the model*,
   when the model was then given once with one Region. A word that starts with
   `-` is now refused, with a check. A misspelt word (`tool-us`) is not: a
   model's name has no fixed form to tell it from a word. Accepted risk, filed
   on the backlog; it needs two mistakes at once and ends in a route Bedrock
   refuses.
2. *The helper `usage_only` would pass a command that did work silently and then
   printed its usage line.* The two "none of those" checks that follow the new
   ones cover it; a comment at the helper now says it depends on them.
3. *The guide's counts of rehearsal checks had drifted* ("about 310" and "about
   350"). Now "about 325" and "about 365".

Not checked by the verifier: a real host, the Python suites, and bash 5 outside
the one rehearsal.
