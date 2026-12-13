# Property rules

The rules the property tests check, in plain words. Each rule must hold for every
input, and a test generates inputs that try to break it. How a run is done:
[the `verify-properties` skill](../../../.claude/skills/verify-properties/SKILL.md).

This file is current state. A rule is written here, and committed, before its test
exists, so the history shows that no rule was bent to fit the code. A later change
to a rule is made here, with its reason in the record of the task that made it.

The test of a rule carries the rule's ID in its name: `P-NONCE-1` is checked by a
function whose name starts with `test_p_nonce_1`. "Refused" means refused with the
error named, and with no other kind of error: an error of an unplanned kind
reaches the caller as a 500, and that is a finding.

Several functions run only after a reader has accepted the bytes: `prepare` and
`mock_compatible_body` after `read_messages`, for one. Their rules start from "a
body the reader accepted", because turning unreadable bytes into the right error
is the reader's job and rule P-JSON-2 holds the reader to it. Python's JSON reader
refuses a number of more than 4,300 digits and nesting too deep for it; both count
as unreadable.

A whole number means a JSON integer: `5.0`, `true` and `"5"` are not whole numbers.
A value that must equal a pinned one must equal it exactly: not in another letter
case, not with spaces around it, not with something added after it.

## DPoP proofs and nonces — `components/oauth-as/dpop.py`

| ID | Rule |
| --- | --- |
| P-B64-1 | `decode` accepts a text exactly when it is not empty and is the unpadded URL-safe Base64 of some bytes, and then `encode(decode(text))` is that text. Any other value is refused with `ValueError`. |
| P-NONCE-1 | A nonce that `new_nonce` made at second `t` is accepted by `nonce_expiry`, for the same key, endpoint and key thumbprint, exactly from second `t - 5` up to and not including `t + 60`, and the answer is `t + 60`. |
| P-NONCE-2 | Any other value is refused with `NonceRequired`: a nonce with one character changed, one made with another key, for another endpoint or for another thumbprint, and any value that is not a nonce. The refusal carries a new nonce, and that one is accepted. |
| P-PROOF-1 | `Verifier.validate` accepts a proof exactly when all of these hold: one proof was sent; its header is `typ`, `alg` and `jwk` and nothing else, with the values the lab pins; its signature is by the key in its header; `htm` is `POST`; `htu` is the endpoint; `iat` is a whole number from 30 seconds ago to 5 seconds ahead; `jti` is 22 to 128 URL-safe characters; it has no claim beyond `jti`, `htm`, `htu`, `iat` and `nonce`, plus `ath` only when a token comes with it; and, when a token comes with it, `ath` is the token's hash and the token's binding is the key's thumbprint. A proof made right and then changed in any one of these is refused with `InvalidProof`. |
| P-PROOF-2 | Whatever is sent as a proof, `validate` ends in one of three ways: a `Proof`, `InvalidProof` or `NonceRequired`. |
| P-PROOF-3 | `Proof.check_time` accepts exactly when `issued` is from 30 seconds before now to 5 seconds after and now is before the nonce's expiry. At every second it accepts, now is not after `replay_until`: the proof's replay record lasts at least as long as the proof. |

## Token and time checks in the exchange — `components/oauth-as/exchange.py`

| ID | Rule |
| --- | --- |
| P-TIME-1 | `valid_times(claims, now, lifetime, age)` is true exactly when `iat`, `exp` and `nbf` (taken as `iat` only when the claim is absent; `null` is not absent) are whole numbers, `iat` is from `age` seconds ago to 5 seconds ahead, `nbf` is no more than 5 seconds ahead, the token lasts more than 0 and at most `lifetime` seconds, `nbf` is before `exp`, and now is before `exp`. For claims of any JSON kind it answers true or false and raises nothing. |
| P-TPARTS-1 | `token_parts` accepts a text exactly when it is three non-empty parts of URL-safe Base64 characters, the first two decode to JSON objects with no repeated field, and the header says `RS256`, has a `kid` that is a non-empty text, and has no field beyond `alg`, `kid` and `typ`. Any other text is refused with `ValueError`. The third part, the signature, is checked for its characters only: whether it is a signature is for `verify`, which every caller runs next. |
| P-ATYPE-1 | `accepted_assertion_type` is true for no type, and for a text that is `client-authentication+jwt` or `jwt` once letter case and one leading `application/` are set aside. It is false for every other value, and raises nothing. |

## The replay store in one process — `ReplayStore` in `components/oauth-as/exchange.py`

| ID | Rule |
| --- | --- |
| P-REPLAY-1 | For any sequence of `reserve` calls, with any keys and expiries and a clock that moves any way between calls, the store answers as this plain description does: a call is refused with `FoundationError` when the clock is more than 5 seconds behind the latest second at which a call was accepted; otherwise records whose expiry plus 5 seconds has passed are forgotten, and the call is accepted exactly when none of its keys is still recorded and it names no key twice. The latest accepted second starts as the second the store was made. A second is the clock's reading with its fraction dropped. |
| P-REPLAY-2 | A key accepted with expiry `E` is refused, with the error the caller named, at every second up to and including `E + 5`, whatever else is reserved in between. This holds for every key of a call, the extra ones too. |
| P-REPLAY-3 | A refused call changes nothing: no key of it is recorded, also when it named several keys and only the last was spent, and the latest accepted second stays where it was. The same holds when the caller's own check, run inside the reservation, raises. |
| P-REPLAY-4 | For any sequence of `reserve` calls that name a session (the digest of a sign-in and a key), with a clock that only moves forward, the store answers as this plain description does: rows whose first second is more than `SESSION_KEPT` seconds before now are forgotten; a session with no row is accepted and gets a row with this second; a session with a row is refused when now is `SESSION_LIFETIME` seconds or more after the row's second. An accepted call hands the row's second to the caller's own check. A refused call, and one whose own check raises, leaves every row as it was. |

## Strict JSON — `oauth-as/foundation.py`, `oauth-lab/oidc.py`, `gateway/gateway.py`

| ID | Rule |
| --- | --- |
| P-JSON-1 | For any bytes and any text, `read_object` in `foundation.py` and `read_object` in `oidc.py` give the same object or both refuse. The two are copies (see the debt register); this rule is what notices when they drift. |
| P-JSON-2 | For any bytes, each of the three readers gives a JSON object or refuses with its own error (`FoundationError` for the two `read_object`; `ValueError`, `FoundationError` or `RecursionError` for `strict_json`, which its callers catch together). An object with a repeated field at any depth is refused, and `strict_json` refuses `NaN` and `Infinity`. |

## The gateway's credential and token checks — `components/gateway/gateway.py`

| ID | Rule |
| --- | --- |
| P-CRED-1 | `access_credential` follows this table for any headers and query, taking the first line that applies: an `Authorization` value over 16 KiB, 431; more than one `Authorization` value, a comma in it, a `Cookie` or `X-Api-Key` header, or `access_token` in the query, 400; no `Authorization`, 401; a value that is not the scheme, spaces and one token of the allowed characters, 401; otherwise the token, unchanged. The scheme may be written in any letter case. Every refusal is a `Failure`. |
| P-AT-1 | `validate_access_token` accepts a token exactly when: its header type is `at+jwt`; its signature is by the trusted key its `kid` names; the issuer and audience are the pinned ones; `sub` and `jti` are non-blank texts; `iat` and `exp` are whole numbers, the token lasts more than 0 and at most 300 seconds, was issued no more than 5 seconds ahead and has not expired; it has no `nbf`; and its `cnf` is one valid thumbprint under DPoP and absent under Bearer. A token made right and then changed in any one of these is refused with a 401 `Failure`. |
| P-POLICY-1 | `enforce_policy` accepts exactly when `client_id` is the lab's client and `scope` is exactly the scope asked for: not a longer list that contains it, and not a value of another kind. Every refusal is a 403 `Failure`. |

## The MCP gateway's tool rules — `components/gateway/mcp_gateway.py`

| ID | Rule |
| --- | --- |
| P-TOOLPOL-1 | `load_tool_policy` accepts a file exactly when it is one object with one field, `tools`, that maps each user name to a list of tool names with no repeats, every user name and tool name 1 to 128 characters from letters, digits, `_`, `.` and `-`. The result gives each user exactly the names written for them. Any other file is refused with `ValueError` or `FoundationError`, which stops start-up. |
| P-TOOLLIST-1 | For any tool list the tool server holds, split into pages any way, and any set of allowed names, the list the caller gets is exactly the server's tools whose names are allowed, in the server's order. A tool that is not allowed never appears. A repeated name, or more than 20 pages, is refused with a 502 `Failure`. The list ends only at a page with no marker: an empty text is a marker like any other. |
| P-TOOLCALL-1 | Through the running gateway, for any tool name and any policy, a call reaches the tool server exactly when the policy allows that user that tool. |
| P-RESULT-1 | `complete_result` accepts a tool server's reply exactly when it has the fields `jsonrpc`, `id` and `result` and no other, `jsonrpc` is `2.0`, `id` is the whole number 1, `result` is an object, and the result's `resultType` is `complete`. Anything else is refused with `ValueError`: an error, a request for the user's input, a task handle, an extra field. |
| P-CALLRESULT-1 | For any reply from the tool server, `call_result` gives a result with `resultType`, `content`, `isError` and, when present, `structuredContent`, and nothing else, each as the tool server sent it, or refuses with `ValueError`. It refuses unless `content` is a list of objects, `isError` is absent or `true` or `false`, and `structuredContent` is absent, `null` or an object. |
| P-UPSTREAM-1 | For any request from a caller, what `upstream_request` sends to the tool server is built from named fields only: the tool's name and arguments, an empty set of client capabilities, the page marker, and the gateway's own credential. Nothing else of the caller's `params` or `_meta` is in it. |

## The Bedrock request translation — `components/gateway/bedrock.py`

| ID | Rule |
| --- | --- |
| P-ROUTES-1 | For any JSON value, `validate_routes` gives the routes back or refuses with `ValueError`. Routes it accepts come back equal to what went in. |
| P-ROUTES-2 | For any bytes as a routes file, `load_routes` gives routes or refuses with `ValueError` or `FoundationError`, which stops start-up with its one-line message. |
| P-PREPARE-1 | For any request body the gateway's reader accepted, `prepare` gives a Bedrock request or refuses with `AdapterError(400)`. |
| P-PREPARE-2 | A request `prepare` accepts is within its route: the model is the route's, `maxTokens` is from 1 to the route's limit, `temperature` or `topP` (never both) is from 0 to 1, at most 4 stop sequences of 1 to 256 characters, every message has the caller's role, which is `user` or `assistant`, and the caller's text, in the caller's order, and no field is sent that the request did not carry or the route did not allow. |
| P-STREAM-1 | For any list of events, `stream_events` gives events for the caller or refuses with `AdapterError` (502, or 429 for throttling). For a well-formed sequence of events, the text pieces come out in order and join to the text that went in, there is one `message_start`, and `message_stop` comes last. A sequence that ends before its stop event or its usage event is refused. A usage count too long for Python to write out, over 4,300 digits, is outside this rule: `json.dumps` raises `ValueError` for it, and the worker thread that runs this function gives any error the answer a planned refusal gets. |
| P-TOOLS-1 | On a route that does not list `tool_use`, `prepare` refuses with `AdapterError(400)` any request that has a `tool_choice` field, a `tools` field other than an empty list, or a message whose content list holds an object of type `tool_use` or `tool_result`. A request it accepts is sent without `toolConfig`. |
| P-TOOLS-2 | On a route that lists `tool_use`, for any request body the gateway's reader accepted, `prepare` gives a Bedrock request or refuses with `AdapterError(400)`. In a request it accepts: the request offered at most 16 tools, each with a name, a schema of type `object`, at most a non-empty description and a true-or-false `defer_loading` besides, each name 1 to 64 letters, digits, `_` or `-`, and no two the same; `tool_choice` was absent or `{"type": "auto"}`; `toolConfig` is present exactly when at least one tool is not marked `defer_loading: true`, and holds exactly those tools, in the caller's order, each with the caller's name, description and schema; no `toolChoice` is sent; every block sent is the caller's block in the caller's order: text, or in an assistant message a tool call with the caller's ID, input and a name that was sent, or in a user message a tool's result with the caller's ID and text and the status `error` exactly when the caller's `is_error` is true; an ID is 1 to 64 letters, digits, `_`, `-`, `.` or `:`; and a request that holds a call or a result sent at least one tool. A well-formed request with tools is accepted. |
| P-TOOLREPLY-1 | For any value as the content of an ordinary Bedrock reply and any set of tool names that were sent, `output_blocks` gives blocks or refuses with `AdapterError(502)`. Each block it gives is the reply's block in the reply's order: text, or a tool call with the reply's ID, name and input, where the name was sent, the ID is 1 to 64 letters, digits, `_`, `-`, `.` or `:`, and the input is an object. A call may carry Bedrock's mark `type` with the value `tool_use`, which is not passed on; a call with any other `type`, or any other extra member, is refused. `message` refuses with `AdapterError(502)` the stop reason `tool_use` when no block is a tool call, and any other stop reason when a block is one. |
| P-TOOLREPLY-2 | For any list of events and any set of tool names that were sent, `stream_events` gives events for the caller or refuses with `AdapterError` (502, or 429 for throttling). For a well-formed sequence that holds tool calls: text comes out in order; each call comes out as a start with the reply's ID and name and an empty input, then exactly one `input_json_delta` whose text reads as the object whose JSON text Bedrock sent in pieces, then a stop; `message_stop` comes last. A call's start may carry the mark `type` with the value `tool_use`, as in rule P-TOOLREPLY-1. A sequence that starts a call to a tool that was not sent is refused, as is a call's input that is not one JSON object, the stop reason `tool_use` when there was no call, and any other stop reason when there was one. The pieces kept for one call are limited to 1 MB, counting one for each piece. |

## The broker's local boundary — `components/broker/broker.py`

| ID | Rule |
| --- | --- |
| P-LOCAL-1 | `check_local_request` accepts a request exactly when: its one `Host` header is the broker's own address; it has no `Origin`, `Forwarded`, `DPoP` or `X-Forwarded-` header; its credential passes rule P-CRED-1 for Bearer and equals the session's secret; and the session is active and not expired. Every refusal is a `Failure`. |
| P-RELAY-1 | Whatever headers and body Claude Code sends to `/mcp`, the request the broker sends to the MCP gateway carries the broker's MCP token and proof, a fixed set of headers, the three MCP headers as received and the body as received. The session's secret and every other header of Claude Code's are not in it. A request with an MCP header that is repeated, longer than 1,024 characters or not printable ASCII is refused with a 400, and nothing is sent. Nothing is sent, either, once the session is inactive or expired: `forward_mcp` checks again before each attempt. Nothing is sent, either, for a caller who has left before the request went out, and the wait for an answer is given up when the caller leaves after it; the session stays usable and a tool call ended this way is marked as failed. |
| P-RELAY-2 | Whatever the MCP gateway answers, the reply Claude Code gets carries the gateway's status and body and two headers of the broker's own, with two exceptions the broker answers with a 502 of its own: a 401 or 403 from the gateway, which refuses the broker's credential and is nothing Claude Code can fix, and a body that is not empty and is not declared as `application/json` with no encoding, or with the encoding `identity`. The broker judges the declared type, not the bytes. No other status is treated that way. No header of the gateway's is passed back, and neither token appears in it. |
| P-TOOLOK-1 | `tool_call_succeeded` is true exactly when the status is 200 and the reply is JSON that Python can read, an object without `error` whose `result` is an object in which `isError` is absent or `false`. For any status and any bytes it answers true or false and raises nothing. A reply Python cannot read, such as one with a number of more than 4,300 digits, counts as a failed call: the safe side. |
| P-INLINE-1 | For any body `read_messages` accepted, `mock_compatible_body` gives a body or refuses with a `Failure`. A body with no inline system message comes back byte for byte; one with exactly one comes back without it, with its text moved to `system` after any text already there, and every other message in order. More than one inline system message, or one whose content is absent or is not text, is refused. A body it would have to write with a number too large for a float is refused, because JSON has no form for infinity. A body nested too deeply to be written back, although it was read, is refused with `invalid_json`, the reader's own answer for a body a little deeper; whether a Python has such depths depends on its build and on what is nested: every 3.14 build measured has them for nested objects, some for nested lists, and 3.12 has none. A body it gives is one the gateway's reader accepts. |
| P-WINKEY-1 | On Windows, `private_to` in `components/oauth-as/windows_private.py` calls a file or folder private to a user exactly when: the user owns it; it has an access list and takes no entries from the folder above; and every entry either only takes access away or allows the user, the system or the Administrators group. Any other kind of entry is refused. Adding an entry that allows anyone else never leaves it private. |
| P-WINSIGNER-1 | On Windows, the broker's client for the signing helper (`components/broker/hardware_signer.py`) waits at most five seconds for an answer and reads at most 16,384 bytes of one, as on a Mac, and closes the helper when either limit is passed. When it closes a helper it ends the helper's input first and stops it by force only if it has not ended two seconds later, so that the helper can delete its key from the key store. |
| P-TPMSIGNER-1 | The Windows signing helper (`components/broker/native/TpmSigner.cs`) signs only for the addresses compiled into it, with a token's hash exactly where the address is a gateway's, and takes a request only in the one spelling the broker writes, with no member it does not know. Any other request ends the helper. |
| P-TPMSIGNER-2 | The helper's key is in the key store only while the helper runs: it is deleted when the helper ends by itself, and a key left by a helper that was stopped by force is deleted by the next helper to start, which leaves the key of a helper that is still running alone. With a TPM, the key is made with a secret that only the helper has, and a program that opens the key by its name is refused a signature. |

## The lab's addresses — `components/oauth-lab/lab_addresses.py`

| Rule | What must hold |
|---|---|
| P-ADDR-1 | `parse` gives the six addresses of a file or refuses it with a line naming the entry. It refuses anything but one JSON object with exactly the six entries, each written one way only: `https://host:port` for the four services (Keycloak's with its realm path), `http://127.0.0.1:port` for the two mocks, the host a DNS name or an IPv4 address, and no two entries with the same port, nor one with the sign-in callback's. `named` finds the file in a program's arguments in the two forms `--addresses FILE` and `--addresses=FILE`, and refuses the option given twice or without a file. With no option a program has today's six addresses, never an empty value. |
| P-ADDR-2 | Every address a program connects to, compares in a check or writes into a token or a metadata document is built from the six addresses it was started with, and from nothing else: the issuer, Keycloak's realm and its endpoints, the MCP resource, the model gateway's proof address, the two mock addresses, and each listener's port. A program started with one set holds no host and port of another. |
| P-ADDR-3 | A broker started with the hardware signer asks the helper which addresses it signs for, before any sign-in, and goes on only when the answer is exactly its own four addresses, each with the same rule about a token. A helper built for other addresses, for more or fewer, or one that cannot answer, ends the run with a line that says how to build it again. |
