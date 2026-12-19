# Recorded replies of GitHub's tool server

Replies of GitHub's MCP server at `https://api.githubcopilot.com/mcp/readonly`,
recorded by the owner on 2026-12-18 with
[`record_github.py`](../../../../workflow/releases/0.18.0/outside-tool-server/record_github.py)
and kept as received, byte for byte. The tests replay them; no test connects to
GitHub. No file holds a token.

| File | The request | The reply |
|---|---|---|
| `github-list.body` | `tools/list` | 200, `text/event-stream`: one event with 29 tools |
| `github-call-search-repositories.body` | `tools/call` of `search_repositories` | 200, `text/event-stream`: one event with the result |
| `github-call-get-file-contents.body` | `tools/call` of `get_file_contents` for the file `README` of `octocat/Hello-World` | 200, `text/event-stream`: a text and the file as a resource |
| `github-call-list-commits.body` | `tools/call` of `list_commits`, one commit | 200, `text/event-stream`: the structured part of the result is a list |
| `github-call-argument-missing.body` | `tools/call` of `get_file_contents` without `repo` | 200, `text/event-stream`: a result marked as an error |
| `github-call-header-missing.body` | `tools/call` with `owner` in the arguments and no `Mcp-Param-owner` header | 400, `application/json` |
| `github-made-up-token.body` | any request with a made-up token | 401, `text/plain; charset=utf-8` |

The tool names and descriptions in the list are from GitHub's MCP server, which
GitHub publishes under the MIT licence (`github/github-mcp-server`). The results
describe the public repository `octocat/Hello-World` and its public commits.
