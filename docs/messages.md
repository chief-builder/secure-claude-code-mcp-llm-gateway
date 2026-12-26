# Messages and what to do

Every message a service of the lab prints or logs, with what it means and what
to do about it. Find the line you see, then read across.

The broker has [a page of its own](broker-failure-points.md#what-the-broker-says-when-it-stops)
for the lines it prints when it stops. This page covers the servers: the
authorization server, the two gateways, the two mocks and the sign-in. For why
the replies say so little and the logs so much, read
[when a request fails](concepts/when-a-request-fails.md).

## Where to look

A reply tells the caller almost nothing on purpose. The cause is one line in
the log of the service that refused, and the two share an ID.

| Where the lab runs | Where a service's lines are |
|---|---|
| On one Mac | In the terminal the service was started in. Nothing keeps them |
| On the AWS hosts | In each host's journal, one unit for each service. On the identity host: `lab-as` (authorization server). On the gateway host: `lab-gateway` (model gateway), `lab-mcp` (MCP gateway), `lab-model` (mock model), `lab-tools` (mock tool server). Keycloak is not in the journal. [Look at a host](../deploy/aws/README.md#look-at-a-host) has the command |

A line looks like this, with the level in front:

```text
INFO:     gateway event=authentication_failed request_id=5f0c…
```

| The line begins | Written by | The ID is also in |
|---|---|---|
| `token_exchange event=` | The authorization server | The reply's `X-Request-ID` header |
| `gateway event=` | The model gateway | The reply's `request-id` header and its body |
| `bedrock event=` | The Bedrock adapter, inside the model gateway | The gateway's own line next to it, where the adapter's line has an ID |
| `mcp_gateway event=` | The MCP gateway | The reply's `request-id` header |
| `broker event=` | The broker | [Its own page](broker-failure-points.md) |

Start with the broker's log: just before its line for a failed request is a
`gateway_response` line with the ID the gateway gave, which finds the gateway's
line.

## What Claude Code shows is the broker's answer

Claude Code talks to the broker, not to a gateway, and the broker does not pass
a gateway's status on.

| The model gateway answers | Claude Code is shown | The broker logs |
|---|---|---|
| Any refusal: 400, 429, 503, 504 or another | Status 502 | `invalid_gateway_response` |
| Nothing at all: the gateway is not running | Status 502 | `gateway_failed` |
| Nothing for 15 seconds, or not within 60 seconds in all, before a reply has begun | Status 504 | `gateway_timeout` |
| The same after a reply has begun | A reply that ends in an error | `gateway_timeout` |
| A reply that began and was then cut off by the gateway | A reply that ends in an error | `invocation_succeeded`: the broker relayed what it was sent |

Claude Code shows a status as "API Error: 502". So that line says only that the
model gateway refused or failed, and the gateway's log says which. Without
`--text-only`, Claude Code may try again by itself, and one failure is then
several lines in the logs. A tool call is different: the broker
passes the MCP gateway's answer on as it is, except that a 401 or 403 from it
becomes a 502.

## A service will not start

A service that cannot start says so in one of three ways: one line about its
options, one line about its files, or a Python traceback whose last line names
the cause.

### Any service: the port or the addresses

| You see | What to do |
|---|---|
| `address already in use` | Something else holds the port. Find it with `lsof -nP -iTCP:8081 -sTCP:LISTEN` (change the number) and stop it |
| A line beginning `addresses:` | The file given with `--addresses` is wrong, and the rest of the line says how: an entry missing or unknown, not an address, two entries on one port, a mock not on `127.0.0.1`. Correct the file ([the lab on other addresses](other-addresses.md)) |
| A traceback about a certificate or a key, straight after the command | The file given with `--tls-cert` or `--tls-key` is missing or unreadable. On a local lab, make them again from step 2 of the [quickstart](quickstart.md) |

### The authorization server

| You see | What to do |
|---|---|
| `Could not provision keys in the requested new directory` | `init-keys` makes a new folder and will not write into one that exists. Give it a new path |
| `--dpop-nonce-key and --allow-bearer require --exchange-policy` | Add `--exchange-policy`, or drop the mode option |
| `Choose one mode: give --dpop-nonce-key for DPoP, or --allow-bearer …` | Give exactly one of the two |
| `--exchange-policy is required with this Keycloak address` | The addresses file moves Keycloak, and the built-in policy names the usual address. Give a policy file |
| A traceback ending `2B local key, CA, or policy configuration invalid` | A file it reads at start is missing, not private, or not what it should be: the key folder (your own, mode 700), `signing.key` (mode 600), the client's key list, the policy file, or the Keycloak certificate authority. On a local lab the surest repair is to make the folder again from step 2 of the quickstart |
| A traceback ending `2B pinned upstream trust unavailable` | Keycloak is not running, not ready yet, or not the Keycloak the lab expects. Repeat step 3 of the quickstart and wait for `Keycloak is ready`. On AWS, Keycloak's first start takes minutes |
| A traceback ending `Nonce key must be an owner-only regular file`, `Expected a 32-byte nonce key` or `FileNotFoundError` | The file given with `--dpop-nonce-key` is not private, not 32 bytes, or missing. Make it again as step 2 does |
| A traceback ending `Invalid enabled exchange policy` | The policy file is JSON but not a policy: wrong or extra fields, or users in the wrong form. Compare it with the one the quickstart writes |
| A traceback ending `Invalid replay database` | The replay file in the key folder is not yours alone ([the replay stores](concepts/replay-stores.md)) |

### The model gateway

| You see | What to do |
|---|---|
| `Select bedrock with --bedrock-routes, or mock without it` | Give `--backend bedrock` and `--bedrock-routes` together, or neither |
| `Choose one mode: give --dpop-nonce-key and --dpop-replay-dir for DPoP, or --allow-bearer …` | Give both DPoP options, or `--allow-bearer` alone |
| `Gateway CA or disposable mock credential configuration invalid` | One line for five causes; the commonest first. `GATEWAY_MOCK_TOKEN` is not set in this terminal, or is not 22 to 128 letters, digits, `_` or `-` (mock backend). `--as-ca` does not name a certificate. Only one of the two DPoP options was given. Bedrock was asked for with `--allow-bearer`. The routes file is not valid: it must hold exactly one route ([the Bedrock page](../deploy/aws/bedrock.md)) |
| A traceback ending in a nonce key line, `Invalid replay directory`, `Invalid replay database` or `FileNotFoundError` | The file given with `--dpop-nonce-key`, or the folder given with `--dpop-replay-dir`, is missing or not yours alone |

### The MCP gateway

| You see | What to do |
|---|---|
| `MCP gateway CA, tool policy, tool server credential or GitHub token configuration invalid` | One line for four kinds of cause. The line does not say which, so check each |
| A traceback ending in a nonce key line, `Invalid replay directory`, `Invalid replay database` or `FileNotFoundError` | As for the model gateway |

The four kinds behind that one line:

| Check | What must hold |
|---|---|
| The shared secret | `MCP_GATEWAY_UPSTREAM_TOKEN` is set in this terminal, to 22 to 128 letters, digits, `_` or `-`. Only its form is checked here: a value that differs from the mock tool server's starts fine and shows later as `invalid_upstream_response` |
| The certificate authority | `--as-ca` names the authorization server's CA file |
| The tool policy | The file is JSON with exactly `servers` and `tools`; every tool belongs to one server; every tool a user has belongs to some server; a server is named `mock` or `github`, and no other name is known |
| The GitHub tokens, when the policy gives a user one of GitHub's tools | `--github-token-dir` is given; the folder is yours alone (mode 700); it has one file for each such user, named for the user, yours alone (mode 600); each holds a fine-grained token (`github_pat_…`) and nothing else; no two users have the same token |

### The mocks

| You see | What to do |
|---|---|
| `Set MOCK_LLM_TOKEN to a disposable mock credential` | The variable is not set in the mock model's terminal. Run the `lab.env` line of the quickstart there |
| `Set MOCK_MCP_TOKEN to a disposable mock credential` | The same for the mock tool server. Its value must be 22 to 128 letters, digits, `_` or `-` |

## A request was refused

Each table gives the event name in the log, the status the caller of that
service got, and what to do. "The caller" of a gateway is the broker.

### Nothing to do

These are normal and appear in every working session.

| Event | Where | Why |
|---|---|---|
| `dpop_nonce_required` | All three servers | The first request of a session is answered with a nonce, and the broker sends it again with a fresh proof |
| `exchange_succeeded`, `invocation_succeeded`, `discovered`, `tools_listed`, `tool_called` | | A request that worked |
| `tool_refused` | MCP gateway | A user asked for a tool the policy does not give them. The policy is working. The status is 200, with an error inside that says "Unknown tool" |
| `client_disconnected` | Both gateways | The caller left before the reply was complete, for example because you interrupted Claude Code |

### The authorization server

| Event | Status | What it means, and what to do |
|---|---|---|
| `client_rejected` | 400 | The broker's signed statement about itself was not accepted. On two machines, compare the clocks first: more than 5 seconds ahead or 30 behind is refused. Check that the broker and the server use the same addresses. Otherwise the client folder the broker was given does not belong to this server's keys: both are made together in step 2 of the quickstart, so make both again |
| `client_replay` | 400 | That statement was used before. The broker makes a new one each time, so this means something sent a request twice |
| `subject_rejected` | 400 | The ID token was not accepted, or its user is not in the exchange policy, or not on the list for MCP tokens. Check that the user is in the policy file |
| `subject_replay` | 400 | That ID token was already exchanged for this kind of token. Start the broker again to sign in afresh |
| `session_expired` | 400 | The sign-in is more than an hour old. Start the broker again |
| `dpop_rejected` | 400 | Every time: the authorization server runs with `--allow-bearer`, and the broker needs DPoP mode. Once: a proof was more than 30 seconds old or was sent twice |
| `target_rejected`, `scope_rejected`, `grant_rejected`, `form_rejected` | 400 | The request was not one the broker makes: a wrong target, scope or form. Seen only when something other than the lab's broker asks |
| `dependency_failed` | 503 | Keycloak could not be reached, or the replay file or the signing key failed. Check Keycloak first (step 5 of the quickstart) |
| `exchange_failed` | 500 | An error nobody planned for. The log has a traceback below the line |

### The model gateway

| Event | Status | What it means, and what to do |
|---|---|---|
| `authentication_failed` | 401 | No token, or one this gateway does not accept. With the lab's broker the likely causes are: the gateway runs with `--allow-bearer` and the broker sends a DPoP token; the authorization server was started again with new keys during a session; the gateway's clock is more than 5 seconds behind |
| `dpop_rejected` | 401 | The proof was wrong, more than 30 seconds old, or sent twice |
| `trust_unavailable` | 503 | The gateway cannot fetch the authorization server's keys. Start the authorization server, or check `--as-ca` |
| `replay_unavailable` | 503 | The replay file failed while a request was served: it was removed or cannot be written, or the clock was set back by more than 5 seconds |
| `policy_denied` | 403 | The token is valid but for another client or scope |
| `ambiguous_credentials`, `header_too_large`, `unsupported_media`, `invalid_query`, `body_too_large`, `invalid_json`, `invalid_body` | 400, 413, 415 or 431 | The request was not in the form the gateway accepts. Seen with a new Claude Code release that sends something new: run the [release check](concepts/claude-code-release-check.md) |
| `mock_failed`, `mock_timeout`, `invalid_mock_response`, `mock_response_too_large` | 502 or 504 | The mock model is not running, was started with another secret than `GATEWAY_MOCK_TOKEN`, or answered too slowly or too much. Start it as step 4 of the quickstart does |
| `bedrock_request_rejected` | 400 | The Bedrock route does not allow this request: an image, thinking, too high a `max_tokens`. Start the broker with `--text-only --model lab-claude-text`. With tools, the route must also list `tool_use` ([a tool call by a real model](../deploy/aws/bedrock.md#a-tool-call-by-a-real-model)) |
| `bedrock_rejected` | 400, 413, 429, 502, 503 or 504 | Bedrock or the adapter refused before a reply began. Read the `bedrock event=` line next to it, below |
| `bedrock_failed` | 502, or an error at the end of a reply that had begun | The reply was cut off. Read the `bedrock event=` line next to it |
| `bedrock_timeout` | 504, or an error at the end of a reply | The whole request took more than 60 seconds. Ask for a shorter text |
| `invalid_bedrock_response` | 502 | The adapter's answer was not in the expected form |
| `invocation_failed` | 500 | An error nobody planned for. The log has a traceback below the line |

### The Bedrock adapter's own lines

| Line | What it means, and what to do |
|---|---|
| `bedrock event=busy` | The adapter serves one request at a time and was serving another. Try again when that reply has ended |
| `bedrock event=sdk_error … code=ThrottlingException` or `ServiceQuotaExceededException` | Bedrock is limiting the account. Wait, then try again |
| `… code=AccessDeniedException` | The host's role may not call this model. The lab's log keeps the code, not Bedrock's reason: send the model one word in the Bedrock console to learn whether the account may use it, and see [change which models the host may call](../deploy/aws/bedrock.md#change-which-models-the-host-may-call) |
| `… code=ResourceNotFoundException` | The route names a model or an inference profile that does not exist in this Region |
| `… code=ValidationException` | Bedrock found the request invalid. One cause is a model that must be called through an inference profile |
| `… code=UnrecognizedClientException` or `ExpiredTokenException` | Bedrock did not accept the host's credentials |
| `… code=ServiceUnavailableException`, `InternalServerException`, `ModelErrorException` or `ModelTimeoutException` | Bedrock or the model failed on its side. Try again |
| `… code=Unclassified`, or `category=ParamValidationError` or `UnexpectedError` | Something the adapter has no name for. The category is all the log keeps |
| `… code=ModelNotReadyException` | The model is not ready. Try again |
| `… category=NoCredentialsError`, `PartialCredentialsError` or `CredentialRetrievalError` | The gateway has no AWS credentials. It takes them only from the host's role, so this is expected off the AWS host |
| `… category=ReadTimeoutError` | Bedrock sent nothing for 15 seconds. Seen live with one model on a request for a long text; ask for a shorter one |
| `… category=ConnectTimeoutError`, `EndpointConnectionError` or `SSLError` | The host cannot reach Bedrock |
| `bedrock event=reply_refused reason=throttled` | Bedrock limited the account as a reply began or in the middle of one |
| `bedrock event=reply_refused reason=…` with another reason | Bedrock's reply was not in a form the adapter vouches for: `event_order`, `content`, `tool_call`, `tool_input`, `stop_reason`, `usage`, `too_large`, `incomplete` and a few more. `too_large` is a reply over 1 MB. For the others, a model new to the lab may send something the adapter does not know |
| `bedrock event=worker_not_started` | The gateway could not start a thread for the request. Start the gateway again |
| `bedrock event=cleanup_failed` | Closing Bedrock's stream raised an error. The request was not failed by it |
| `bedrock event=response …` | Not a failure: a reply was received, with the route and AWS's own request ID |

The `sdk_error` line carries no request ID. It is the line just above the
gateway's.

### The MCP gateway

| Event | Status | What it means, and what to do |
|---|---|---|
| `authentication_failed`, `dpop_rejected`, `trust_unavailable`, `replay_unavailable`, `policy_denied` | 401, 503 or 403 | As for the model gateway. A user who is not on the authorization server's list for MCP tokens never gets this far: the broker stops at the exchange |
| `origin_rejected` | 403 | The request came from a web page. The gateway serves the broker only |
| `invalid_request`, `invalid_params`, `invalid_json`, `invalid_query`, `unsupported_media`, `body_too_large`, `header_too_large`, `ambiguous_credentials`, `header_mismatch`, `unsupported_version`, `method_refused` | 400, 404, 413, 415 or 431 | The request was not one the gateway accepts: a method that is not a tool list or a tool call, another protocol version, headers that do not match the body. Seen with a new Claude Code release: run the release check |
| `upstream_failed` | 502 | A tool server could not be reached. For the mock, start it; for GitHub's, check the internet connection |
| `upstream_timeout` | 504 | A tool server gave no connection within a few seconds, sent nothing for 15 seconds, or took more than 30 in all. A missing internet connection often shows here |
| `invalid_upstream_response` | 502 | A tool server answered, but not with something the gateway passes on. One cause is a refused credential: for the mock, `MCP_GATEWAY_UPSTREAM_TOKEN` and `MOCK_MCP_TOKEN` differ; for GitHub's, the user's token has expired or was revoked. Another is a tool of GitHub's that needs a header the gateway does not write |
| `tool_server_failed`, with `server=` and `reason=` | none: the list was still answered | One tool server was left out of a tool list, and the user sees only the other's tools. `reason=` is one of the three events above |
| `request_failed` | 500 | An error nobody planned for. The log has a traceback below the line |

### The mocks

Neither mock writes a line of its own. A wrong secret shows in the gateway in
front of it: `invalid_mock_response` at the model gateway,
`invalid_upstream_response` at the MCP gateway.

## The sign-in

The broker signs in for you and says why it stopped in
[its own words](broker-failure-points.md#what-the-broker-says-when-it-stops).
What the browser shows:

| The browser tab says | What happened |
|---|---|
| `Login complete. You can close this tab.` | The sign-in worked |
| `Login failed. You can close this tab.` | Keycloak refused, or you cancelled. Start the broker again |
| `Invalid login response.` | The tab is left from an earlier try. Close it and use the newest one |
| Nothing: the page does not load | The broker is no longer waiting. It gives a sign-in five minutes; start it again |

## Two cases that mislead

- **A reply that stops after it began.** The model gateway logs
  `bedrock_failed` and ends the reply with an error. The broker relayed a
  complete reply as far as it can tell, so it logs `invocation_succeeded`. If
  the broker's own 15 seconds run out first, it is the other way round: the
  broker logs `gateway_timeout`, and the gateway sees its caller leave and logs
  `client_disconnected`. Either way, read both logs.
- **Bedrock limits the account in the middle of a reply.** The adapter's line
  says `reason=throttled`, but the gateway's event is `bedrock_failed`, not
  `bedrock_rejected` with 429: the reply had already begun with status 200, so
  it ends in an error.
