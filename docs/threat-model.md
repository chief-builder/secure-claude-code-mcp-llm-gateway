# Threat model

Who might attack the lab, what stops each of them, which test shows it, and what
the lab does not try to stop. Other pages hold pieces of this; this page is the
one place that has all of it.

The lab is a worked example with synthetic users and disposable keys. This page
describes what its design defends, not a product's guarantees. The
[known limitations](limitations.md) list every limit in detail.

## What is being protected

- **The model and the tools behind the gateways.** Only a signed-in lab user
  reaches them, and each user reaches only the tools the policy gives them.
- **The credentials that open them.** The model token and the MCP token, the key
  they are tied to, the GitHub tokens the MCP gateway holds, and the AWS
  credentials the model gateway uses for Bedrock.

Prompts and replies are not protected beyond that: the lab has no control over
what data goes to a model or comes back from a tool, which is why it takes
synthetic data only.

## Where trust changes

The lab has three lines that a credential does not cross. Each attacker below
stands on one side of one of them.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 260}}}%%
flowchart LR
    subgraph cc["Claude Code and the model: trusted with nothing"]
        C["Claude Code<br/>holds a session secret"]
    end
    subgraph user["The rest of the laptop: trusted as the person"]
        B["Broker<br/>holds the tokens and the client key,<br/>and the DPoP key unless<br/>a signing helper has it"]
    end
    subgraph servers["The servers: trusted to check"]
        A["Keycloak and the<br/>authorization server"]
        G["Model gateway"]
        M["MCP gateway<br/>holds the GitHub tokens"]
    end
    subgraph out["Outside the lab: not trusted"]
        K["Amazon Bedrock"]
        H["GitHub's tool server"]
    end
    C -->|"line 1: loopback,<br/>session secret"| B
    B -->|"line 2: token, fresh proof,<br/>server's certificate"| G
    B -->|"line 2"| M
    B -->|"sign-in and exchange"| A
    G -->|"line 3: the host's<br/>own AWS role"| K
    M -->|"line 3: one GitHub token<br/>for each user"| H
    classDef lab fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class C bad
    class B lab
    class A,G,M good
    class K,H bad
```

1. **Between Claude Code and the broker.** Claude Code gets one secret that
   works only at the broker, on loopback, for one session. No gateway token, key
   or AWS credential crosses to it.
2. **Between the laptop and the servers.** A token crosses only together with a
   fresh proof signed by the key the token names. The key itself never crosses.
3. **Between the servers and the outside.** The GitHub tokens and the
   credentials the gateway uses for Bedrock stay on the server side. One
   exception: on AWS, the Mac that creates the host keeps its own AWS key, and
   that key can also call Bedrock.

[The whole lab in one picture](concepts/the-whole-lab.md#who-holds-what) lists
what each part holds and never holds.

## The attackers, and what stops each

Each test is named by its file and function. A test marked "property" tries
generated inputs ([how](concepts/property-tests.md)).

### Someone who copied a gateway token

A token read from a network capture, a log or a crash report.

| What they try | What stops it | Test |
|---|---|---|
| Use the token alone | The gateway asks for a proof signed by the key the token names (`Verifier.validate` in [`dpop.py`](../components/oauth-as/dpop.py)) | `test_dpop_gateway_rejects_substitution_and_downgrade` in [`test_gateway.py`](../components/gateway/tests/test_gateway.py) |
| Sign a proof with their own key | The proof's key must match the token's `cnf.jkt` | The same test; and the property `test_p_proof_1_right_proof_accepted_and_any_one_change_refused` in [`test_oauth_as_properties.py`](../components/oauth-as/tests/test_oauth_as_properties.py) |
| Present the DPoP token as a Bearer token | A token that names a key is refused as Bearer, and one that names none is refused as DPoP (`validate_access_token` in [`gateway.py`](../components/gateway/gateway.py)) | The property `test_p_at_1_a_token_without_a_binding_is_refused_under_dpop_and_one_with_a_binding_under_bearer` in [`test_gateway_properties.py`](../components/gateway/tests/test_gateway_properties.py) |
| Use a model token at the MCP gateway, or the other way round | Each gateway checks the token's audience, with its issuer, type, lifetime, scope and client | `test_dpop_model_gateway_refuses_a_token_issued_for_the_mcp_gateway` in `test_gateway.py`; `test_refuses_a_token_that_is_not_a_valid_mcp_token` in [`test_mcp_gateway.py`](../components/gateway/tests/test_mcp_gateway.py) |
| Wait and use it later | A token lasts five minutes | The property `test_p_at_1_a_valid_token_changed_in_one_way_is_refused` in `test_gateway_properties.py` |

In the model gateway's Bearer mode the first two rows do not hold: a copied
token works on its own. That mode exists only to show the difference
([tokens and modes](concepts/tokens-and-modes.md)). The MCP gateway and the
Bedrock backend have no Bearer mode.

### Someone who also captured a proof

A token together with one proof that was sent with it.

| What they try | What stops it | Test |
|---|---|---|
| Send the proof again | A proof's identifier is accepted once, also across gateway processes (`record_proof` in `gateway.py`) | `test_gateway_dpop_replay_across_processes` in `test_gateway.py`; `test_refuses_a_missing_wrong_or_replayed_proof` in `test_mcp_gateway.py` |
| Use the proof for another address or another token | A proof names the address and a hash of the token | The property `test_p_proof_1_right_proof_accepted_and_any_one_change_refused` |
| Keep the proof for later | A proof carries a recent challenge (nonce) from the gateway, and a nonce expires | `test_p_nonce_1_nonce_window_and_expiry` and `test_p_nonce_2_any_other_value_is_refused_with_a_usable_nonce` in `test_oauth_as_properties.py` |

### Someone who copied a sign-in token

The ID token Keycloak issues, or the refresh token of a typed session.

| What they try | What stops it | Test |
|---|---|---|
| Exchange the ID token for a gateway token | The exchange also needs a statement signed by the broker's client key, and that statement is accepted once | `test_bad_requests_and_client_consumption` (a missing or wrongly signed statement) and `test_exchange_replay_restart_and_diagnostics` (a second use) in [`test_exchange.py`](../components/oauth-as/tests/test_exchange.py) |
| Exchange an ID token that was already used | An ID token is accepted once for each kind of token | `test_one_sign_in_yields_one_token_per_target` in `test_exchange.py` |
| Use a copied refresh token | Keycloak asks for a proof signed by the session's key, and replaces the refresh token at each use | `test_the_realm_makes_keycloak_require_a_proof_and_issue_one_use_refresh_tokens_for_an_hour` in [`test_login.py`](../components/oauth-lab/tests/test_login.py) reads the realm's settings; three live tests in [`test_keycloak_live.py`](../components/oauth-lab/tests/test_keycloak_live.py) show the behaviour and do not run in CI |
| Keep one sign-in going for good | A sign-in is honoured for one hour with each key | `test_a_sign_in_is_honoured_for_one_hour_from_its_first_exchange` in [`test_oauth_as_orders.py`](../components/oauth-as/tests/test_oauth_as_orders.py) |

What remains: the ID token is not tied to the DPoP key. For one minute, someone
with a copied ID token **and** the broker's client key can exchange it for a
kind of token it was not yet exchanged for. Nothing takes back a gateway token
that was issued: a user disabled at Keycloak keeps access for up to five
minutes. On AWS the client key belongs to a laptop, not to a person, so either
lab user can sign in with either laptop's keys.

### The model, and text that reaches it

The model decides what Claude Code asks for. Text a tool returns, for example a
file from a public GitHub repository, goes to the model unread and can try to
steer it.

| What it could try | What stops it | Test |
|---|---|---|
| Read a gateway token or an AWS credential from Claude Code's environment | Claude Code is started with a fixed list of variables that names none (`child_env` in [`broker.py`](../components/broker/broker.py)) | `test_the_variables_claude_code_is_given_are_a_fixed_list_that_names_no_credential` and `test_child_environment_has_only_local_credential` in [`test_broker.py`](../components/broker/tests/test_broker.py) |
| Run a shell command or read a file | The broker starts Claude Code with its built-in tools off | `test_claude_code_is_given_a_private_configuration_file_and_no_token` in [`test_broker_mcp.py`](../components/broker/tests/test_broker_mcp.py) fixes the whole command line Claude Code is started with; the daily [release check](concepts/claude-code-release-check.md) runs a real Claude Code |
| Call a tool the user may not use | The MCP gateway hides it from the list and refuses the call, in the same words as for a tool that does not exist | `test_a_hidden_tool_and_a_missing_tool_are_refused_identically` in `test_mcp_gateway.py`; the property `test_p_toolcall_1_a_call_reaches_the_tool_server_exactly_when_the_policy_allows_it` in [`test_mcp_gateway_properties.py`](../components/gateway/tests/test_mcp_gateway_properties.py) |
| Send a request Bedrock would be charged heavily for, or one the lab does not vouch for | The Bedrock adapter refuses images, thinking and prompt caching and caps the reply's length | `test_rejects_before_sdk` (images, thinking, length) and `test_a_tool_block_of_the_wrong_form_or_in_the_wrong_place_is_refused` (prompt caching) in [`test_bedrock.py`](../components/gateway/tests/test_bedrock.py) |

What remains: the model can call every tool its user is allowed, with any
arguments, and what it writes into a call to one of GitHub's tools goes to
GitHub. The lab does not read or filter what a tool returns. "Built-in tools
off" binds the model only: the person can still run a shell command (`!`) or
attach a file (`@`) from Claude Code's prompt.

### A lab user who wants more than their share

A signed-in user asking for a tool that only the other user has.

| What they try | What stops it | Test |
|---|---|---|
| List or call a tool the policy does not give them | The MCP gateway decides from the user in the token, never from the request | `test_two_users_each_get_their_own_tools` and `test_a_tool_list_keeps_only_allowed_tools_and_drops_everything_else` in `test_mcp_gateway.py` |
| Reach the other user's GitHub token | A token is chosen by the user in the MCP token, and a user name cannot lead out of the token folder | `test_a_call_goes_to_the_owner_of_the_tool_with_the_callers_own_credential` and `test_a_user_name_cannot_lead_out_of_the_token_folder` in [`test_mcp_two_servers.py`](../components/gateway/tests/test_mcp_two_servers.py) |
| Get an MCP token while not on the list | The authorization server issues MCP tokens to listed users only, and never in Bearer mode | `test_mcp_token_needs_the_subject_listed` and `test_mcp_token_is_never_issued_without_dpop` in `test_exchange.py` |

### A tool server that misbehaves

GitHub's tool server is outside the lab, and the mock could be replaced.

| What it could try | What stops it | Test |
|---|---|---|
| Offer a tool the policy does not name | Only tools the policy names, from the server it names them for, reach the caller | `test_the_recorded_list_gives_exactly_the_tools_the_policy_names` in `test_mcp_two_servers.py`; the property `test_p_toollist_1_the_caller_gets_exactly_the_allowed_tools_in_order` |
| Send a reply of an unexpected form | The gateway passes on only the fields it knows and refuses the rest | `test_refuses_tool_server_replies_it_cannot_vouch_for` in `test_mcp_gateway.py`; the property `test_p_callresult_1_a_result_has_only_the_fields_the_caller_may_see_or_is_refused` |
| Learn who the lab user is | Nothing that names the user or the lab is sent to GitHub, apart from the GitHub token itself | `test_nothing_that_names_the_user_or_the_lab_reaches_github` in `test_mcp_two_servers.py` |

### Someone on the network

| What they try | What stops it | Test |
|---|---|---|
| Connect to a service | Every listener is on `127.0.0.1` | `test_every_listener_is_on_loopback` in [`test_addresses_one_place.py`](../components/oauth-lab/tests/test_addresses_one_place.py); for Keycloak's port, `test_keycloaks_address_comes_from_the_environment_and_its_port_stays_on_loopback` in [`test_lab_set_up_files.py`](../components/oauth-lab/tests/test_lab_set_up_files.py) |
| Stand in for a server | The broker asks a server only when its certificate holds against the lab's own certificate authority | `test_a_server_is_asked_only_with_a_certificate_that_holds` in `test_broker.py` |
| Call the broker's local listener | It accepts only a request that carries the session secret | The property `test_p_local_1_accepts_exactly_a_local_request_with_the_session_secret` in [`test_broker_properties.py`](../components/broker/tests/test_broker_properties.py) |
| Read a secret from a log | Logs carry event names and request IDs, and at the MCP gateway the user's mapped identity and the name of a tool the policy allowed; never a token, a prompt, arguments or results | `test_nonce_retry_json_sse_and_audit` in `test_broker.py` and `test_json_sse_and_diagnostics` in `test_gateway.py` search the logs for a token and a prompt; no test does so at the MCP gateway |

### Someone who copies the key to another machine

| What they try | What stops it | Test |
|---|---|---|
| Copy a hardware-held DPoP key | The helper makes a new key in the Secure Enclave or the TPM each session, and refuses to export it | `test_rejected_helper_requests_end_session` in [`test_hardware_signer.py`](../components/broker/tests/test_hardware_signer.py), on the owner's machines only. That the hardware itself cannot export a key is not something a test can show |
| Make the signing helper sign for another service | A helper signs only for the four addresses built into it, and the broker refuses a helper built for others | The helper's half: `test_rejected_helper_requests_end_session`, on the owner's machines only. The broker's half: `test_a_helper_built_for_other_addresses_is_refused_before_it_signs` in [`test_hardware_signer_stand_in.py`](../components/broker/tests/test_hardware_signer_stand_in.py), with a stand-in helper |

With the software key, the key is in the broker's memory and a debugger can read
it. No server can tell a hardware key from a software one. The tests marked "on
the owner's machines only" need the built helper and real hardware. CI's
Windows machine runs the same file against a variant of the Windows helper
built for the software key store; on Linux and on a Mac without the helper
they are skipped.

## What the lab does not defend against

- **Another program running as you.** It can read Claude Code's session secret,
  use the broker, read the client key file, or ask a signing helper to sign.
  Hardware decides where a key lives, not who may ask it to sign.
- **A changed broker.** The servers cannot tell the broker from another program
  that holds the client key and has signed in. Such a program still meets every
  server-side rule above, but not the rules only the broker applies: built-in
  tools off, which variables Claude Code gets, Claude Code's own traffic off,
  one request at a time, no retries, and the key held in hardware
  ([what stands behind the broker](concepts/broker-failure-map.md#what-stands-behind-the-broker)).
- **An attacker who controls a server.** Whoever controls Keycloak, the
  authorization server or a gateway host controls what it issues or accepts. On
  AWS one host holds all of them.
- **Text that steers the model.** What a tool returns goes to the model unread.
- **Leaks of real data.** Nothing here inspects a prompt or a reply.
- **Denial of service.** One long reply keeps the Bedrock route busy for
  everyone, and nothing limits how often a user asks.

## Controls that no test stands behind

The tests named above were read to see that each exercises its control. These
controls have no such test:

- **The signing helpers refuse to sign while the screen is locked.** Tried by
  hand on both kinds of laptop.
- **A GitHub token never appears in a reply or a log.** True by the code's
  design: the gateway puts a token only into the request it sends to GitHub. A
  test searches what the gateway prints at start; none searches its replies and
  request logs.
- **Every running service listens on loopback only.** The tests above read the
  services' source and Keycloak's set-up file. Only the mock tool server is
  started and checked as a running process, and the mock model's address is a
  command-line argument that no test reads.
- **Only the gateway host holds the AWS credentials used for Bedrock.** This is
  how the lab is deployed. In code, one test shows that the Bedrock client takes its
  credentials from the host's role alone:
  `test_workload_factory_selects_only_instance_role_and_disables_retries` in
  `test_bedrock.py`.

Four checks that were planned and never completed are
[listed with the limitations](limitations.md#checks-that-were-planned-but-not-completed).

## How the tests themselves are tested

A passing test shows the code works, not that the test would notice if it did
not. For most of the checks on this page the project keeps
[a list of deliberate mistakes](../workflow/verification/properties/mutants.toml):
each one weakens a check, and a test must fail. The
[broker's failure points](broker-failure-points.md) give the mistake that
stands behind each of the broker's checks. Not every control above has an
entry. Among those without one: the built-in tools switched off and the list of
variables Claude Code gets, the list of users who may have an MCP token, the
one use of a client statement and of an ID token, and the choice of the host's
role for Bedrock.
