# Plan: bedrock-tool-use

Consumes: [spec.md](spec.md)

Plan approval was not asked for. The change is in the Bedrock adapter's
translation, not in token validation, DPoP, replay protection, key handling or
the broker's local side, and a route must opt in before any of it runs.

**Design summary.** No new shapes of our own: the adapter maps Anthropic's tool
forms onto Bedrock's, one function per direction.

- `offered_tools` turns the request's `tools` into `toolConfig.tools` and leaves
  out deferred entries. `content_blocks` replaces `text_blocks` for message
  content and adds the two tool blocks. `prepare` reads `tools` and `tool_choice`
  only when the route lists `tool_use`; otherwise the old code refuses them.
- `tool_call` checks one call from Bedrock, for both reply forms. The set of tool
  names that were sent is worked out from the prepared request and handed to
  `output_blocks` and `stream_events`, so a reply can only call what was sent.
- In a stream, a tool block's input pieces are kept in a list until the block
  ends, read with the gateway's strict JSON reader, and sent on as one piece.
- Alternative considered for the route switch: a separate boolean field on the
  route. A fifth capability won because the route file already has a list that
  says what a route can do.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Request and reply translation in `bedrock.py`, with example tests | `test_bedrock.py`; the 362 earlier gateway tests unchanged | **done** |
| 2 | `manual_claude_check.py --bedrock-mcp` | the real Claude Code lists the tool, calls it and prints the result; all three modes pass | **done** |
| 3 | Rules in `rules.md`, committed before their tests; property tests; mutants | `mutants.py`: every mutant caught | **done** |
| 4 | Concept page, READMEs, product file, roadmap | `tools/check_docs.py` | **done** |
| 5 | All suites and the linter, here and in `python:3.12-slim` | the commands in `workflow/PROJECT.md` | **done** |
| 6 | Verifier pass, answered in `outcome.md` | the verifier's report | **done** |

**Risks.** Live Bedrock may send a field the strict checks refuse, such as a
`type` inside `toolUse`. That shows as a 502 in the live run of
`real-model-tool-call`, which is where it would be loosened, on evidence.
