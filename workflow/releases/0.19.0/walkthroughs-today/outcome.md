# Outcome: walkthroughs-today

Status: done on 2026-12-20. Two concept pages. No code, test or command changed.

The task, from the roadmap: the authorization server's and the gateway's code
walkthroughs name the broker as the caller, where they still named an
"Integration test client", and show the Bedrock branch. Finding D8 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

**`docs/concepts/authorization-server-walkthrough.md`**

- The caller is the broker throughout: the opening, the sequence diagram, the
  table and drawing of who signs, and the table of headers. "The Component 5
  lab" and "the Component 5 client" are gone.
- New: when the broker makes this request. Once for a model token, once more
  with the same ID token for an MCP token, and both again at each renewal of a
  typed session.
- The DPoP key is described as the session's key, in the broker's memory or in
  the signing helper's hardware, and Keycloak is named as a verifier of proofs.

**`docs/concepts/gateway-walkthrough.md`**

- The caller is the broker.
- The Bedrock branch is shown: the diagram and step 4 have the route's check
  (`prepare`), which runs before the proof is recorded, so a request refused
  there does not use its proof up. Step 5 describes both backends and links the
  two Bedrock concept pages.
- A line says that the MCP gateway imports the checks the page describes.

## The verifier's findings, all corrected

It read both pages whole, old text included, against the code. No sentence was
contradicted; seven were looser than the code.

| Finding | Answer |
|---|---|
| The MCP gateway's challenge has a longer `WWW-Authenticate` than the model gateway's | The sentence now says what is the same and what is added |
| With a signing helper the broker does not hold the DPoP key | Table and drawing corrected |
| The diagram's note and step 4 disagreed on how long an ID token's record lasts | Both now say about a minute after it expires |
| `session_expired` is the log's word; the caller gets `invalid_request` | Said so |
| `bedrock_request_rejected` is the log's word; the caller gets status 400 | Said so |
| Keycloak verifies proofs too | Added to the drawing |
| "The existing exchange policy" speaks of a past state | "The exchange policy" |

It also showed that a remembered nonce helps less than the page implied: a
nonce is good for a minute and renewals come about three minutes apart. The
page now says each renewal's first exchange is challenged again. That is read
from the code's figures, not seen in a run.

It found right: the order of every step in both diagrams, every function the
pages name, the statuses, and the three tests named.

## Checks

- `uv run python tools/check_docs.py`: 0 problems. `uv run ruff check`: passed.
- No test suite was run: nothing a test reads changed.
