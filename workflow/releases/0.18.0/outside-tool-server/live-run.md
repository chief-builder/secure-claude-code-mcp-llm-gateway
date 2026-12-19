# Live run: GitHub's tool server behind the MCP gateway

Run on 2026-12-18 on the owner's Mac, with Claude Code 2.1.337 and the mock model.
The MCP gateway connected to GitHub's real server at
`https://api.githubcopilot.com/mcp/readonly`. Everything else was the local lab.

## How it was set up

- A fresh clone of the branch `outside-tool-server` at commit `3ba8c1f`, under the
  home folder.
- The lab was built from the pages' own blocks, pasted into a clean interactive
  shell: steps 1 to 5 of `docs/quickstart.md`, then "Run it" and "Add GitHub's
  tool server" in `components/gateway/README-mcp.md`. The keys went to a folder of
  this run's own under `~/secure-claude-lab` (`LAB_HOME`).
- The owner made two fine-grained GitHub tokens (public repositories, read-only,
  no added permissions, 7 days or less), one for each lab user, and put each in
  its file with the page's two clipboard blocks. Claude did not see, read or copy
  either token.
- The tool policy was the page's: `synthetic-employee` has `lab_echo` and
  `get_file_contents`; `synthetic-analyst` has those, `lab_add`,
  `search_repositories` and `list_commits`.
- The owner signed in to Keycloak for each run and signed out between them.

## Run 1: `synthetic-employee`

The broker's last lines, as Claude Code printed them:

```text
MCP tools: mcp__lab__get_file_contents, mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
MOCK_TOOL_OK — get_file_contents returned: [Resource from lab at repo://octocat/Hello-World/sha/7fd1a60b01f91b314f59955a4e4d4e80d8edf11d/contents/README] Hello World!
```

A line of JSON with the same result followed, as the page says. The MCP gateway's
audit lines for the run:

```text
mcp_gateway event=discovered request_id=… subject=synthetic-gateway-subject-01
mcp_gateway event=tools_listed request_id=… subject=synthetic-gateway-subject-01
mcp_gateway event=tool_called request_id=… subject=synthetic-gateway-subject-01 tool=lab_echo
mcp_gateway event=tool_called request_id=… subject=synthetic-gateway-subject-01 tool=get_file_contents
```

So the real Claude Code called one tool on the mock and one on GitHub's real
server, through the broker and the gateway, and the file's text came back.

## Run 2: `synthetic-analyst`

```text
MCP tools: mcp__lab__get_file_contents, mcp__lab__lab_add, mcp__lab__lab_echo, mcp__lab__list_commits, mcp__lab__search_repositories
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
MOCK_TOOL_OK — get_file_contents returned: [Resource from lab at repo://octocat/Hello-World/sha/7fd1a60b01f91b314f59955a4e4d4e80d8edf11d/contents/README] Hello World!
```

Five tools, the two of the mock and the three the policy names of GitHub's 29. The
gateway's lines were the same four, with `subject=synthetic-gateway-subject-02`.

## Run 3: a token GitHub refuses

The MCP gateway was started again with a second folder that held two made-up
tokens of the right form. The owner's token files were not touched. Signed in as
`synthetic-employee`:

```text
MCP tools: mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

```text
mcp_gateway event=discovered request_id=… subject=synthetic-gateway-subject-01
mcp_gateway event=tool_server_failed request_id=… subject=synthetic-gateway-subject-01 server=github reason=invalid_upstream_response
mcp_gateway event=tools_listed request_id=… subject=synthetic-gateway-subject-01
mcp_gateway event=tool_called request_id=… subject=synthetic-gateway-subject-01 tool=lab_echo
```

GitHub's tools were left out, the mock's stayed, the broker ended with exit code 0,
and the user was not told their own credential was wrong.

## What was checked, and what was not

- No log of any service in the three runs holds a GitHub token: each log was
  searched for `github_pat_`, and the third run's for the made-up text as well.
- **Each user's request carried that user's token**: the gateway's lines show which
  user asked; which token GitHub saw is shown only by "last used" on GitHub's token
  page, which the owner read: see "The owner's checks" below. It shows that each
  token was used, not which request carried which.
- Not tried live: one user's token refused while the other's works. Both made-up
  tokens were in the folder for run 3, so that the owner's real files stayed as
  they were. The offline tests cover it.
- Not tried live: `search_repositories` and `list_commits` called by Claude Code.
  The scripted mock model asks for `lab_echo` and `get_file_contents` only. Both
  were recorded answering on the real server, and `search_repositories`'s recorded
  reply is replayed in tests.
- Not tried live: the hardware key, Bedrock, the AWS host, Windows. None of them
  is changed by this task.

## The owner's checks

After the three runs the owner read GitHub's page of fine-grained tokens: "last
used" showed a use for each of the two tokens. The owner then revoked both.

## Afterwards

The five services were stopped, Keycloak's container removed, and Docker (Colima)
stopped. After the owner had revoked the tokens, the clone and the run's folder,
with its keys and the two token files, were deleted.
