# Outcome: missing-concept-pages

Status: done on 2026-12-20. Three new concept pages and links to them. No code,
test or command changed.

The task, from the roadmap: concept pages, each with a diagram, for three things
that have none: the signing helper, text streaming on Bedrock, and the replay
stores. Finding D11 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

| Page | What it explains | Diagrams |
|---|---|---|
| [`signing-helper.md`](../../../../docs/concepts/signing-helper.md) | The three questions the broker asks the helper, that the helper writes the proof itself, the checks before a signature, that one mistake ends the helper, the key's life on a Mac and on Windows, what it does not give | 2 |
| [`bedrock-text-stream.md`](../../../../docs/concepts/bedrock-text-stream.md) | The path of a streamed reply, one request at a time, each Bedrock event and what is sent for it, naming the matched stop sequence, what the caller sees for each failure before and after a reply has begun, a caller who leaves | 2 |
| [`replay-stores.md`](../../../../docs/concepts/replay-stores.md) | The three stores, every kind of thing recorded with how long it is kept and what a second use gets, why checking and recording are one step, what a refused request uses up, what is not in a store | 2 |

Linked from the index, the glossary's entries for the signing helper and for
replay protection, and two neighbouring concept pages.

One sentence of `docs/threat-model.md` is corrected as well: it said the helper's
tests are skipped in CI, and CI's Windows machine runs them against a variant of
the helper.

The review's finding has a fourth item, the exchange client's key on the
laptop. The roadmap line names three pages, so it is left; the threat model and
the limitations now say what that key is and who can read it.

## How the pages' statements were checked

Three explorers read the code and reported facts for one page each. A verifier
then tried to refute the three pages. Its findings, all corrected:

| Page | Finding |
|---|---|
| Signing helper | CI's Windows machine does run the helper's test file, against a software-store variant |
| Signing helper | Closing the helper's input is Windows only; on a Mac the helper is ended |
| Signing helper | The helper checks the screen first, and the nonce's form and unknown members, which the chart left out |
| Signing helper | The broker checks the public key's form as well as the addresses |
| Signing helper | The Windows helper checks the screen at start too |
| Signing helper | Three lines for a helper that fails, not one |
| Signing helper | "Could reach this one" was not backed by the code; now says what the native README says |
| Text stream | Status 503 and 504 for several Bedrock errors, not 502 for all |
| Text stream | The worker looks for a departed caller after an event arrives, so a silent Bedrock holds the lock up to 15 seconds |
| Text stream | A tool's result is allowed too, and only when the request offers tools |
| Text stream | A caller leaving a text reply is tested; only the gateway's log line is not |
| Text stream | A name Bedrock gives that the request did not is answered with none |
| Text stream | The cited test has no case of five stop sequences; listed as not tested |
| Text stream | Cells read from the code and not tested are now marked as such |
| Replay stores | One ID token, not one sign-in, yields one token of each kind |
| Replay stores | The READMEs' reason for replacing the nonce key is the empty store |
| Replay stores | Two rows hold in DPoP mode only |
| Replay stores | The failing-store test is the MCP gateway's only |

Statements the verifier could not settle are worded as what was seen: that
Claude Code tried again after a 504 comes from the live record, and the page
says the broker or the gateway may give up first.

## Left open

- No test sends more than four stop sequences, and none was found for a replay
  store that is not private. Both are stated on their pages. Added to the
  backlog line `threat-model-missing-mistakes`.

## Checks

- `uv run python tools/check_docs.py`: 0 problems. `uv run ruff check`: passed.
- Every test name on the three pages was looked up by script.
- The pages and their six diagrams were looked at as GitHub draws them.
- No test suite was run: nothing a test reads changed.
