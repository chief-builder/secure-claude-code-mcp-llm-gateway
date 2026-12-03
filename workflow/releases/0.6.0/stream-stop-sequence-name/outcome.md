# Outcome: stream-stop-sequence-name

Recorded 2026-12-03. A bug fix; no spec or plan.

## The defect and its cause

A streamed reply from the Bedrock backend that stopped at a stop sequence came back
with `stop_sequence: null`. The adapter passed on the name Bedrock supplies, and the
live run of 2026-12-03
([record](../../0.5.0/bedrock-stop-sequence-live/outcome.md)) showed that Bedrock's
streaming API supplies none: its last event holds only the stop reason. The offline
tests could not show it, because their stand-in for a stream included the name.

## The fix

`matched_stop` in `components/gateway/bedrock.py`: when the stop reason is
`stop_sequence`, Bedrock gives no name, and the request gave exactly one stop
sequence, the reply names that one. With several, or the same one twice, it stays
`null`: the adapter never guesses. A name Bedrock does give is still passed on only
if the caller asked for it.

The rule is applied wherever the name is missing, so it also covers an ordinary
reply that leaves it out. Live Bedrock has not been seen to do that.

## Proof

- The rewritten test failed before the fix (2 cases) and passes after it.
- A new test runs the whole adapter against replies shaped as live Bedrock's were.
- Run: gateway suite 235 passed; broker suite 127 passed, 15 skipped (the hardware
  signer tests, which need `SECURE_SIGNER_TEST_BINARY`); lint; the docs check.
  Other suites were not rerun: nothing they import changed.
- **Not run against live Bedrock.** That is part of `aws-hardening-live-run`, where
  `lab_invoke.py --stop-sequence-check` should now end in
  `stop_sequence_check_succeeded`. The verifier ran that probe offline against the
  real adapter with live-shaped replies, and it passed.

## The tests were shown to notice

Each change to the fix made at least one test fail: the rule switched off; applied
for one or more sequences; the stream given no list of requested sequences; an
unrequested name returned. The verifier added six of its own that failed, and three
that passed, answered below.

## The verifier's findings, answered

1. **The docs check would fail in CI:** the roadmap linked to this folder, which
   was empty and so not in the commit. *Fixed* by this file. A pitfall line is added.
2. **The rule also applies to an ordinary reply, and no test said so.** *Kept and
   pinned* with a test; the gateway's README now says "when Bedrock leaves the name
   out".
3. **"Several" was tested only with two.** *Fixed:* three and four are tested.
4. **The same sequence twice returns `null`** though only one could have matched.
   *Kept:* it is safe and not worth a rule. Now tested and documented.
5. **The rule trusts that the stop reason means a requested sequence matched,**
   seen with one model and one SDK version. *Accepted;* the documentation says it
   has not been run live.

## Sibling risk

Other fields in the offline stand-ins were also written from documentation, not
from a live reply. None is known to be wrong.

## Found on the way: the host rehearsal depended on where it ran

One of this pull request's two `host-rehearsal` runs failed on a commit that
changes nothing under `deploy/aws`; the other passed. The failing check expects
`use-bedrock.sh` to stop when the host has no identity document, and on that runner
the metadata address answered with one. *Fixed here:* the rehearsal now blocks that
address for the one check. A pitfall line is added.
