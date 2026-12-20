# Outcome: threat-model-page

Status: done on 2026-12-20. One new page, `docs/threat-model.md`, and links to
it. No code, test or command changed.

The task, from the roadmap: one page that names the attackers, the control that
stops each with a link to its test, and what is out of scope, with a
trust-boundary diagram; the three thief tables and the README's section point to
it. Finding D3 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

- **[`docs/threat-model.md`](../../../../docs/threat-model.md)**, new:
  - what is protected;
  - a diagram of the three lines a credential does not cross;
  - eight attackers, each with a table of what they try, what stops it and the
    test that shows it (28 rows, 42 test functions named);
  - what the lab does not defend against;
  - the controls no test stands behind;
  - how the tests themselves are tested, and which controls have no entry in
    the list of deliberate mistakes.
- **`README.md`**: the Threat model section links the page and gains one line
  the review found missing, text that steers the model.
- **`docs/README.md`**: a row for the page.
- **The three thief tables** (`request-walkthrough.md`,
  `claude-code-to-tool-server.md`, `tokens-and-modes.md`) each point to it.

## How the page's statements were checked

1. An explorer read the code and the tests and gave, for 16 controls, the
   function that enforces each and the tests that exercise it. The page was
   written from that.
2. A verifier then tried to refute the page. All 33 test names then on the page
   existed as spelled. Its findings, and the answer to each:

| Finding | Answer |
|---|---|
| "The laptop never sees AWS credentials" ignores the AWS key on the Mac that creates the host | Corrected, and named as the one exception |
| "Listed with a test only when removing the control makes it fail" was not shown for every row; several controls have no entry in the list of deliberate mistakes | The sentence now says the tests were read; the last section names the controls without an entry |
| The loopback test does not see the mock model, whose address is a command-line argument; Keycloak's port has its own test | Both tests named; the gap is in the list of controls without a test |
| An offline test of the refresh-token settings exists, and three live tests | A row added that names them and says the live ones do not run in CI |
| The helper's refusal to export a key is tested, on real hardware | Row corrected |
| "Signs only for four addresses" cited a test with a stand-in helper | Both halves cited; the hardware half marked |
| "Logs carry event names and request IDs" is too strong for the MCP gateway | Corrected; the page says no test searches that gateway's logs |
| The cited Bedrock test has no prompt-caching case | The test that has one is cited as well |
| In Bearer mode the third row still holds | "The first two rows do not hold" |
| Six weaker citations | The direct test is cited in each |
| Missing: three of the broker's six own rules, no early end to a token, the client key belonging to a laptop, the DPoP key in a helper, a row for the refresh token | All added |

After the corrections every test name on the page was looked up again by
script: each is defined in the file the page names.

## Left open

- **Controls without an entry in the list of deliberate mistakes.** The page
  names them. Adding the entries is filed in the backlog as
  `threat-model-missing-mistakes`.
- **No test searches the MCP gateway's replies and logs for a GitHub token.**
  Filed with the same line.

## Checks

- `uv run python tools/check_docs.py`: 0 problems. `uv run ruff check`: passed.
- The page and its diagram were looked at as GitHub draws them.
- No test suite was run: nothing a test reads changed.
