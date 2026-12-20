# Outcome: lab-big-picture

Status: done on 2026-12-20. One new concept page and links to it. No code, test
or command changed.

The task, from the roadmap: the whole-lab diagram redrawn with GitHub's server,
the browser and the trust boundaries, linked from the index, and one "who holds
what" that the other pages point to. Finding D7 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What was made

- **[The whole lab in one picture](../../../../docs/concepts/the-whole-lab.md)**,
  a new page with:
  - one diagram of every part in three boxes (the laptop, the server side,
    outside the lab), with the browser, the signing helper, GitHub's tool server
    and Bedrock, the sign-in numbered 1 to 4, and what each arrow carries;
  - one table, "Who holds what", with a row for each part and a column for what
    it never holds;
  - a table of where to read on.
- **Links to it**: second row of the documentation index, the README's
  Architecture section, and the six pages that draw a holder diagram of their
  own (`interactive-session.md`, `two-tool-servers.md`, `mcp-gateway.md`,
  `claude-code-to-tool-server.md`, `servers-on-aws.md`, `windows-laptop.md`).

## Decided on the owner's behalf

- **The holder list is a table, not a seventh diagram.** A table has room for
  "never holds", which is half of the design.
- **The six local holder diagrams stay.** Each shows its page's own part; they
  now point to the one complete table instead of being replaced by it.
- **The README keeps its own diagram** and gains a link. Whether the front page
  should carry the new picture instead is for `docs-front-door`, the next task.
- **The two crowded diagrams** left by `docs-stale-facts` were not redrawn: the
  new picture does not replace either. They stay with the tasks that next
  change their pages.

## Checks

- Each row of the table and each arrow was compared with the code or with a
  page a verifier had already checked: the broker keeps a refresh token whenever
  Keycloak issues one and uses it only in a typed session (`oidc.py`,
  `broker.py`); the sign-in returns a code that the broker redeems (`oidc.py`);
  the mock tool server compares one shared credential (`mock_mcp.py`); each of
  the three services keeps a record of what was already used (the three
  `*-replay.sqlite3` names).
- One sentence found stale on the way and corrected: `two-tool-servers.md` called
  the GitHub tokens the lab's only real secrets; a lab on AWS also has an AWS key.
- `uv run python tools/check_docs.py`: 0 problems. `uv run ruff check`: passed.
- The diagram was looked at as GitHub draws it, on the pushed branch.
- No test suite was run and no verifier pass was made: wording and a diagram,
  which the project's rules exempt.
