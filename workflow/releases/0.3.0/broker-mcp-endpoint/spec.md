# Spec: broker-mcp-endpoint

Consumes: [intent.md](intent.md)
Status: **approved** (2026-11-27) · superseded in part in 0.4.0: Claude Code now calls a tool ([scripted-mock-model](../../0.4.0/scripted-mock-model/spec.md)), and MCP mode works with `--secure-signer` ([signer-mcp-address](../../0.4.0/signer-mcp-address/spec.md))

**Behavior.** The broker gains an optional MCP mode, switched on by a new option,
`--mcp-gateway-ca`. Without the option the broker behaves exactly as it does today.

*Sign-in and tokens.* With MCP mode on, the broker exchanges the one sign-in for
two tokens, a model token and then an MCP token, both bound to the same DPoP key.
It checks the MCP token as it already checks the model token: signature, audience,
scope and key binding. It then confirms the MCP gateway is up. If any of this
fails the session does not start. The session ends when the first of the two
tokens expires, which is at most five minutes.

*The local MCP endpoint.* The broker's local listener answers `POST /mcp` in
addition to `/v1/messages`. A request there passes the same local checks as a
model call: the expected `Host`, no `Origin` or forwarding headers, no `DPoP`
header, the session secret as a bearer credential, and a live session. A request
that passes is sent to the MCP gateway with the MCP token and a fresh proof. If
the gateway asks for a nonce the broker retries once.

*What the broker passes on, each way.* To the gateway: the request body as
received, and the three MCP headers (`MCP-Protocol-Version`, `Mcp-Method`,
`Mcp-Name`). Nothing else of Claude Code's request. The broker does not interpret
MCP; checking the headers against the body, and the per-tool rules, are the
gateway's job and stay there. Back to Claude Code: the gateway's status and JSON
body, at most 1 MB. The gateway's challenge headers are not passed on, because
they describe a credential Claude Code does not hold. If the gateway refuses the
broker's own credential, Claude Code gets a 502, not a 401.

*Launching Claude Code.* The broker writes an MCP configuration file into the
session's private temporary folder and points Claude Code at it. The file names
one server, `lab`, at the broker's local address, with the session secret as its
credential. The secret is not put on the command line, where other processes
could read it. Built-in tools stay disabled, as today; a probe on 2026-11-27
showed the installed Claude Code (2.1.331) still lists MCP tools with them
disabled.

*What the owner sees.* In MCP mode the broker reads Claude Code's own report of
its session and prints the MCP tools it listed, then the model's reply:

```text
MCP tools: mcp__lab__lab_echo
MOCK_OK — Local inference working
```

*The audit log* gains lines for MCP requests with the broker's and the gateway's
request IDs, as for model calls. No tool name, method or body is logged by the
broker; the gateway's log is the record of who called what.

**Scope.** `components/broker/broker.py` and its tests; `lab_invoke.py` only if
the exchange helper needs it; the broker README; `README-mcp.md`, whose last step
becomes "run the broker"; the root README; the quickstart's "where next"; the
request walkthrough or a new diagram under `docs/concepts/`; the glossary.

**Non-goals.**

- Claude Code does not call a tool. No model in the lab asks for one.
- No token refresh. The session still ends within five minutes.
- Not with the Bedrock backend or `--text-only`: that adapter rejects requests
  that offer tools. The broker refuses the combination at startup.
- Not with the Secure Enclave signer, which signs only for a fixed list of
  addresses that does not include the MCP gateway. Refused at startup; filed.
- No MCP features beyond what the gateway allows: tools only.
- The broker does not cache tool lists or answer any MCP request itself.

**Other requirements.** Security: Claude Code's environment, arguments and files
must contain no token and no key, only the session secret; this is tested. The
existing broker tests pass unchanged.

**Acceptance criteria.**

- [ ] Without `--mcp-gateway-ca`, the broker's behavior and its 13 tests are
      unchanged, and `/mcp` does not exist.
- [ ] With it, one sign-in yields both tokens; a failure to obtain or verify the
      MCP token, or an MCP gateway that is down, stops the session before Claude
      Code starts.
- [ ] A local `/mcp` request with the session secret reaches the gateway carrying
      the MCP token, a proof for the gateway's address, the body unchanged and the
      three MCP headers, and nothing else of the caller's.
- [ ] Refused locally, with nothing sent to the gateway: a wrong or missing
      secret; a wrong `Host`; an `Origin`, forwarding or `DPoP` header; an
      oversized body; any request after the session has ended or expired; `GET`.
- [ ] The model token is never sent to the MCP gateway and the MCP token is never
      sent to the LLM gateway.
- [ ] A nonce challenge from the gateway is retried once; a malformed one is not.
- [ ] The gateway's challenge headers do not reach Claude Code, and a gateway 401
      becomes a 502.
- [ ] Claude Code's arguments and environment contain no token, and the
      configuration file is readable only by the owner and removed when the
      session ends.
- [ ] `--mcp-gateway-ca` with `--text-only`, or with `--secure-signer`, is refused
      at startup.
- [ ] Each security check is shown to be tested by breaking it; the list is in the
      outcome.
- [ ] A live run: one Keycloak sign-in, the broker in MCP mode, and the real
      Claude Code reporting `lab_echo` and not `lab_add`. Recorded in the task
      folder.
- [ ] A diagram shows the whole path from Claude Code to the tool server.
- [ ] `docs/concepts/mcp-request.md` shows a complete request, headers and body,
      and states that the method is in the JSON-RPC body, that the headers are a
      copy added in this revision, and which component compares them.

**Open questions.** None. Decided by the owner on 2026-11-27:

1. MCP mode works with the software DPoP key only in this task. `--mcp-gateway-ca`
   together with `--secure-signer` is refused at startup, and adding the MCP
   gateway's address to the signer is filed in the backlog.
2. One local listener with a second path, `/mcp`, behind the same checks and the
   same session secret. Decision 0003 gets a note.
3. The instructions go in the MCP gateway's README; the quickstart stays the
   model-only path and points to it.

Approved as a whole on 2026-11-27, with one addition asked for by the owner: the
documentation must show a complete request with its headers and body, and say
plainly that the method stays in the JSON-RPC body and the headers are a copy.
