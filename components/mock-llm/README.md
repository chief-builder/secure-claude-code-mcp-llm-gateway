# Mock LLM

## What it is

A stand-in for a model. It speaks enough of the Anthropic Messages API for Claude
Code to talk to it and answers `MOCK_OK — Local inference working`, as JSON
or as a server-sent event stream. Offered the lab's `lab_echo` tool, it follows a
fixed script instead: it asks for that tool once, then for GitHub's `get_file_contents` if that is
offered too, and reports what came back. It
lets the whole security path be exercised without calling a real model. This is
Component 1 of the build.

## Run it

Run `uv sync` once at the repository root. The mock refuses to start without a
credential, so give it any throwaway value:

```sh
MOCK_LLM_TOKEN=local-mock-only \
  uv run python -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --no-access-log
```

In another terminal:

```sh
token=local-mock-only
curl --silent http://127.0.0.1:8765/health && echo
curl --silent http://127.0.0.1:8765/v1/messages \
  -H "authorization: Bearer $token" -H 'content-type: application/json' \
  -d '{"model":"any","max_tokens":16,"messages":[{"role":"user","content":"hi"}]}' && echo
```

The second command returns a Messages response whose text is the `MOCK_OK` line. Add
`"stream":true` to the body to get the same text as events.

To point Claude Code straight at the mock, with no gateway in between:

```sh
ANTHROPIC_BASE_URL=http://127.0.0.1:8765 ANTHROPIC_AUTH_TOKEN=local-mock-only \
  claude --print "hello"
```

In the full lab the gateway sits in front of the mock; see the
[quickstart](../../docs/quickstart.md).

## The tool script

The mock keeps no memory. The request it is sent decides the reply:

| The request | The reply |
|---|---|
| Its last message carries the result of `lab_echo`, not marked as an error, and it also offers a tool named `get_file_contents` or ending in `__get_file_contents` | A call of that tool, which is one of GitHub's, with `owner` set to `octocat`, `repo` to `Hello-World` and `path` to `README`, stop reason `tool_use` |
| Its last message carries any other tool result | The text `MOCK_TOOL_OK — lab_echo returned: ` and the result's text, stop reason `end_turn`. After the second call, a second line follows: `MOCK_TOOL_OK — get_file_contents returned: ` and that result's text. If the result is marked as an error, as when the call was refused, the text is `MOCK_TOOL_FAILED — `, the tool's name, ` did not run: ` and the error |
| Otherwise, it offers a tool named `lab_echo` or ending in `__lab_echo` (Claude Code's name is `mcp__lab__lab_echo`) | A call of that tool with `text` set to `MOCK_TOOL_CALL`, stop reason `tool_use` |
| Anything else | `MOCK_OK — Local inference working`, stop reason `end_turn` |

This is what makes Claude Code call a tool in the lab's MCP mode.
[How a tool call works](../../docs/concepts/claude-code-to-tool-server.md#how-a-tool-call-works)
shows the three trips.

## Test it

```sh
uv run python -m pytest -q
```

Expect 36 passed. All tests run offline.

## How it works

- [`app/main.py`](app/main.py) — the `/health` and `/v1/messages` routes, the
  credential check, and the script (`scripted_reply`).
- [`app/streaming.py`](app/streaming.py) — the event stream, with a `delay` query
  parameter (0 to 10 seconds) between text fragments for testing slow responses and
  cancellation.
- [`app/models.py`](app/models.py) — the request and response shapes.
- [Design spec](../../docs/component-01/design-spec.md) and
  [acceptance report](../../docs/component-01/acceptance-report.md).

## Limits

- Two scripted tool calls and nothing more, each with fixed arguments: `lab_echo`,
  and then `get_file_contents` when that is offered too. A result whose call it
  cannot find is taken for `lab_echo`'s.
- The replies and the token counts are fixed; nothing is inferred from the prompt.
- It listens on plain HTTP and is meant for loopback only.
