# Outcome: one-name-and-glossary

Status: done on 2026-12-19. Wording and diagram labels only. No code, test or
command changed.

The task, from the roadmap: one name for the model gateway in every page and
diagram, where three were used, and the glossary entries the README's terms lack.
It answers finding D6 of
[the review of the documentation](../docs-and-videos-review/report.md).

## The name: model gateway

The pages said "LLM gateway" 31 times, "model gateway" 27 times and plain
"Gateway" in some diagrams. They now say **model gateway**.

Decided on the owner's behalf, for three reasons:

- It is what the broker itself prints when it stops ("the model gateway gave no
  answer"), and a test and a deliberate mistake quote that phrase. The other
  choice would have changed code.
- It sits beside the lab's other names: mock model, model token, model request.
- It needs no abbreviation explained.

The project's name keeps "LLM Gateway". The glossary's entry says that the two
mean the same thing, and that "the gateways" means this one and the MCP gateway.

## What changed

- **"LLM gateway" became "model gateway"** in 14 current pages: the root README
  and its diagram, the READMEs of the gateway (its title too), the MCP gateway
  and the signing helpers, the AWS guide, `docs/other-addresses.md`,
  `workflow/PROJECT.md` and seven concept pages with their diagrams.
- **Two diagrams that said plain "Gateway"** for the model gateway alone now name
  it: `request-walkthrough.md` and `tool-call-on-bedrock.md`.
- **The glossary** entry "Gateway" is now "Model gateway", and the README's link
  to it follows. Ten entries were added, each compared with the code: session
  secret, fixed prompt and interactive session, exchange client, model token and
  MCP token, signing helper, tool server, Bedrock route, stop sequence, SSH
  tunnel, addresses file.

## Left as it is, and why

- **Plain "Gateway" where either gateway is meant**: the lock diagram of the
  interactive session, the signer diagram of `when-a-request-fails.md`, the
  two-users picture and the authorization server's walkthrough. "The gateway" as
  the short form inside the gateway's own pages also stays.
- **`workflow/PRODUCT.md`** says the lab is for "engineers building an LLM
  gateway": that is the readers' word for their own work.
- **Identifiers** such as `urn:lab:llm-gateway` and the replay database's file
  name: they are values, not names in prose.
- **The host's scripts and two code comments** still say "the LLM gateway". One
  of them is a line the host's set-up log prints. Changing a script under
  `deploy/aws` needs the host rehearsal; it is on the backlog as
  `scripts-say-model-gateway`.
- **History**: the changelog, decision records, task records and the frozen
  component folders.

## Checks

- `uv run python tools/check_docs.py`: 0 problems.
- No test suite was run: no code changed. No verifier pass: wording only, which
  the project's rules exempt.
