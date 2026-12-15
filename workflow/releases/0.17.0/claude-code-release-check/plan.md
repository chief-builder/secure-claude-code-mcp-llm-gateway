# Plan: claude-code-release-check

Consumes: [spec.md](spec.md)

**Design summary.** One new workflow file, `.github/workflows/claude-code.yml`,
separate from `ci.yml` so that its schedule and its not-required status are
plain to see. It reuses `components/gateway/manual_claude_check.py` unchanged.
No plan approval was asked for: no check of a token, a proof or a key changes,
and a workflow file is undone by deleting it.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | The workflow file | Its run on the task branch's push passes all three checks and shows the version in the log and on the summary page | **done** |
| 2 | Proof that it can fail | On a trial branch with the `stream-json` option the broker passes changed, the two MCP steps fail and the text-only step passes; branch deleted | **done** |
| 3 | The pages: gateway and broker READMEs, `workflow/PROJECT.md`, `workflow/PRODUCT.md`, `docs/limitations.md`, root `README.md`, two backlog lines | `uv run python tools/check_docs.py` passes | **done** |
| 4 | Independent verifier pass, findings answered in `outcome.md` | Each finding has an answer | **done** |
| 5 | Pull request; after the merge, a run started by hand and the first scheduled run are read | All check lines read; both runs recorded | **done**, but for the first scheduled run, not yet due when the task closed |

**Risks.** A run started by hand needs the workflow file on `main`, so that
criterion can only be met after the merge; the spec says so. GitHub may delay
or skip a scheduled run at busy times; the record says when the first one ran.
