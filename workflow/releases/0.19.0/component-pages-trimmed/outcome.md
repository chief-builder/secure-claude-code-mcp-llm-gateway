# Outcome: component-pages-trimmed

Status: done on 2026-12-20. Four component READMEs. No code, test or command
block changed.

The task, from the roadmap: the broker's and the MCP gateway's READMEs lose what
a concept page already says, repeated limits are merged, and each README gets a
table of its options. Finding D9 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

- **Options tables**, new, in three READMEs: the MCP gateway's, the model
  gateway's and the authorization server's (which also lists its four
  commands). `--github-token-dir`, `MCP_GATEWAY_UPSTREAM_TOKEN`,
  `GATEWAY_MOCK_TOKEN`, `init-keys` and `init-client` were only inside command
  blocks. The broker's README already had one; the two mocks' pages are short
  and were left.
- **`components/gateway/README-mcp.md`, Limits**: 19 bullets in one list are 17
  under five labels (what it serves, what a tool server may send, tool lists,
  with GitHub's tool server, records and secrets). The two bullets on
  `Mcp-Param` headers are one, and so are the two on the one-event stream.
- **`components/broker/README.md`**: the list of differences from a fixed
  prompt now points to the concept page's table and keeps what that table does
  not hold. "What it costs in time" keeps its conclusions and links to the
  record, which has every figure. One repeated limit is merged.

## Sizes

| Page | Before | After |
|---|---|---|
| `components/broker/README.md` | 21.5 KB | 20.7 KB |
| `components/gateway/README-mcp.md` | 19.7 KB | 20.8 KB |

The MCP guide is longer, not shorter: its new options table outweighs the
merged limits. The broker's page lost less than first cut, because the verifier
showed that five facts were on no other page and they were put back.

## Not done

- **"Add GitHub's tool server" stays in the MCP guide.** The review offered
  moving it as an option; four pages link to that section and it is a
  procedure, which belongs with the guide.
- **The `--text-only` profile, what the lab's AWS user can still do, and "a key
  belongs to a Mac" are still each said in three places.** Each place is short
  and serves a different reader; merging them was not attempted.

## The verifier's findings, all corrected

| Finding | Answer |
|---|---|
| "If an option's file is missing or wrong it prints one line" holds for four of the MCP gateway's inputs only | The sentence now names those four |
| `probe` works only against a server in Bearer mode, sends three more exchanges, and takes `--addresses` | Row corrected |
| The merge dropped "a server whose tools no longer fit is left out of that list" | Put back |
| Five facts removed from the broker's page were on no other page | Put back |
| `GATEWAY_MOCK_TOKEN` is required with the mock backend; Bedrock needs the DPoP options | Both rows corrected |

It found right: every other row of the three tables, every other fact of the
old Limits list, all 18 timing figures in the record, the anchors, and the
strings a test reads from the MCP guide.

## Checks

- `uv run python tools/check_docs.py`: 0 problems. `uv run ruff check`: passed.
- `cd tools && uv run python -m pytest -q`: 188 passed (one test reads the MCP
  guide).
- No command block changed, so nothing was pasted into a shell.
