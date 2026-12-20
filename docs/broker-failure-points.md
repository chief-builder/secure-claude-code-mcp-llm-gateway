# The broker's failure points

Every place where the [broker](glossary.md#credential-broker) refuses
something, gives up or ends, in the order a session meets them: what goes wrong,
what a person or Claude Code sees, and the test that covers it. For the idea
behind it, with diagrams, read
[Where the broker can fail, and what stands behind it](concepts/broker-failure-map.md).

Written from the code on 2026-12-15 for the task
[`broker-failure-map`](../workflow/releases/0.17.0/broker-failure-map/outcome.md).

## How to read the tables

- **Where** names the function. Most are in `components/broker/broker.py`; the
  broker also runs code of the sign-in, the authorization server's client and
  the model gateway.
- **Kind** is *protects* when a check refuses something to keep a token, a key
  or the local boundary safe, and *breakdown* when something does not work.
- **Test** is the test that sets up that condition and looks at the outcome, or
  "none".
- **Proof** names the entries in the lists of deliberate mistakes
  (`workflow/verification/properties/`) that remove the check and were caught by
  the test. A breakdown mostly has none, and needs none: no one gains by it.

There are 153 rows: 71 protecting checks and 82 breakdowns. Every
protecting check has a test. 19 breakdowns have none.

"`session_failed`, exit 1" is the broker's one line for most failures before and
around a session. Just before it, the broker prints the reason in one line on
standard error, `The broker stopped: …`, always one of the
[fixed phrases](#what-the-broker-says-when-it-stops).

## What the broker says when it stops

One line, chosen by the stage the broker was in and the type of the error, never
by the error's text. So no token, path or word from a server can be in it. The
phrases of that line are in `components/broker/broker_reasons.py`. The broker's
other fixed lines are in `components/broker/broker.py`: the two lines of advice
named below; two that MCP mode with a fixed prompt prints, "A tool call failed or
was refused" and "Claude Code's session report could not be read"; and, for a
session a person types in, the line that says when it will end and the closing
line "This session is over: …" with one of four endings
([what each means](../components/broker/README.md#with-a-person-typing)).

| The line says | Tables below |
|---|---|
| Claude Code was not found | 1 |
| the client key was refused, with all the rules it must meet | 2 |
| the signing helper did not start, or gave no usable key; or: did not sign; or: stopped during the session, or gave an answer the broker cannot use | 3, 10 |
| Keycloak, the authorization server, the model gateway or the MCP gateway gave no answer, did not answer as an HTTPS server, answered with an error, or has a certificate that expired, is not valid yet, or is not one its authority file vouches for; or that file cannot be used | 4, 5 |
| Keycloak's settings or keys are not what the lab expects | 4 |
| the port for the browser's answer is in use; the browser could not be opened; the sign-in was not finished in five minutes; it was refused, or Keycloak's reply failed a check | 4 |
| the authorization server refused the exchange, or its token failed a check; or its keys could not be fetched | 4, 5 |
| the session's private folder, the local listener, or tokens that had expired | 6 |
| Claude Code could not be started, or did not finish its prompt in time | 7 |
| clearing up after the session did not finish | 11, 12 |
| an error it does not expect, and what it was doing | any |

In two cases a line of advice with its own words is printed instead: a helper built
for other addresses, and a Keycloak that issues no refresh token. Ctrl-C and a
request to stop are no failure and get no reason.

When the clearing-up after a failure fails as well, the line names the first
failure. A refused exchange and a token that fails a check share one phrase, as do all the
rules for the client key: what to do is the same.

## The tables

### 1. Start and options

Nothing has been signed in yet.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The addresses file cannot be used | `lab_addresses.py` | `addresses:` and the reason, exit 1 | breakdown | none here; the file's own tests are in `components/oauth-lab/tests/test_lab_addresses.py` |  |
| An option is missing or unknown | `main` | the usage text, exit 2 | breakdown | none |  |
| `--interactive` without a terminal | `main` | `--interactive needs a terminal`, exit 2 | breakdown | `test_interactive_without_a_terminal_is_refused_before_any_sign_in` |  |
| Claude Code is not found | `main` | `session_failed`, exit 1 | breakdown | `test_a_claude_code_that_is_not_there_is_named` |  |
| Ctrl-C, or a request to stop | `main` | `session_cancelled`, exit 130. A request to stop (SIGTERM) during the sign-in ends the broker at once, with nothing printed | breakdown | `test_a_helper_that_dies_of_the_same_ctrl_c_does_not_break_off_the_clearing_up`; `test_a_ctrl_c_that_reaches_the_helper_first_stops_the_run_only_once`; `test_a_person_who_stops_the_broker_after_the_helper_stopped_is_believed` | M-HELPER-1b, M-HELPER-1c, M-HELPER-1i |
| An error of a kind `main` does not name | `main` | `session_failed`, exit 1, and a line that says what the broker was doing | breakdown | `test_an_unexpected_error_says_where_and_prints_no_traceback` |  |

### 2. The client key file

Every row ends in `session_failed`, exit 1, and one line that names all these rules, not the one that was broken.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The folder is a link (on Windows, a junction) | `read_exchange_key`, `read_owner_only` | `session_failed`, exit 1 | protects | `test_a_client_key_folder_that_is_a_link_is_refused`; `test_on_windows_the_client_key_is_read_only_from_a_folder_private_to_the_user` | M-FMAP-2a, M-FMAP-2b, W-BROKER-1 |
| The folder is missing | `read_exchange_key` | `session_failed`, exit 1 | breakdown | `test_every_way_a_client_key_is_refused_gives_the_same_reason` |  |
| The folder is inside the repository | `read_exchange_key` | `session_failed`, exit 1 | protects | `test_a_client_key_inside_the_repository_is_refused` | M-FMAP-2c |
| Others can enter the folder | `read_owner_only` | `session_failed`, exit 1 | protects | `test_a_client_key_folder_that_others_can_enter_is_refused` | M-FMAP-2d |
| The folder has another owner | `read_owner_only` | `session_failed`, exit 1 | protects | `test_a_client_key_folder_or_file_of_another_owner_is_refused` | M-FMAP-2e |
| The key file is a link | `read_owner_only` | `session_failed`, exit 1 | protects | `test_a_client_key_file_that_is_a_link_is_refused` | M-FMAP-2f |
| The key is not a file | `read_owner_only` | `session_failed`, exit 1 | protects | `test_a_client_key_that_is_not_a_file_is_refused` | M-FMAP-2g |
| The key file has another owner | `read_owner_only` | `session_failed`, exit 1 | protects | `test_a_client_key_folder_or_file_of_another_owner_is_refused` | M-FMAP-2h |
| Others can read the key file | `read_owner_only` | `session_failed`, exit 1 | protects | `test_lab_exchange_key_requires_safe_path_and_permissions` | M-FMAP-2i |
| The key file has a second name | `read_owner_only` | `session_failed`, exit 1 | protects | `test_a_client_key_file_with_a_second_name_is_refused` | M-FMAP-2j |
| On Windows, the folder or file is not private, is a link or has two names | `read_private` | `session_failed`, exit 1 | protects | `test_an_entry_for_everyone_is_refused`; `test_another_owner_is_refused`; `test_a_key_file_with_a_second_name_is_refused`; `test_a_junction_to_a_private_folder_is_refused`; `test_a_key_file_that_is_a_link_is_refused` | W-FILE-1, W-FILE-2, W-FILE-4, W-FILE-5, M-WINKEY-1a to 1h |
| The key file is longer than 64 KB | `read_exchange_key` | `session_failed`, exit 1 | protects | `test_a_client_key_file_that_is_too_long_is_refused` | M-FMAP-2k |
| The key cannot be read as a key, or has a password | `read_exchange_key` | `session_failed`, exit 1 | breakdown | `test_every_way_a_client_key_is_refused_gives_the_same_reason` |  |
| The key is not RSA, or is shorter than 2048 bits | `read_exchange_key` | `session_failed`, exit 1 | protects | `test_a_client_key_that_is_short_or_not_rsa_is_refused` | M-FMAP-2l, M-FMAP-2m |

### 3. The signing helper

Only with `--secure-signer`. What the helper itself prints is thrown away, so a locked screen and a missing TPM look the same; the broker says to run the helper by itself.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The helper's path does not exist, or it cannot be started | `main`, `HardwareProofClient` | `session_failed`, exit 1 | breakdown | `test_a_signing_helper_that_is_missing_or_gives_no_key_is_named` |  |
| The helper ends, is silent or answers badly when asked for its key | `HardwareProofClient` | `session_failed`, exit 1 | breakdown | `test_without_a_tpm_the_client_has_no_signer`; `test_without_a_tpm_the_broker_starts_no_session` (both on GitHub's Windows machine only) |  |
| Its public key has other members, or another kind or curve | `HardwareProofClient` | `session_failed`, exit 1 | protects | `test_a_helper_key_with_other_members_is_refused_before_it_is_asked_anything_else` | M-FMAP-3a, M-FMAP-3b, M-FMAP-3c |
| Its public key has the wrong length | `HardwareProofClient` | `session_failed`, exit 1 | protects | `test_a_helper_key_of_the_wrong_length_is_refused_before_it_is_asked_anything_else` | M-FMAP-3d, M-FMAP-3e |
| Its public key is not on the curve | `HardwareProofClient` | `session_failed`, exit 1 | protects | `test_a_helper_key_that_is_not_on_the_curve_is_refused_before_it_is_asked_anything_else` | M-FMAP-3f |
| It was built for other addresses | `HardwareProofClient`, `main` | "Build it again", then `session_failed`, exit 1 | protects | `test_a_helper_built_for_other_addresses_is_refused_before_it_signs`; `test_the_broker_ends_with_a_line_that_says_to_build_the_helper_again` | M-ADDR-3a, M-ADDR-3b, M-ADDR-3c, M-ADDR-3e |
| A request is too long to send | `request` | the request fails; the helper is left open (fault 7) | breakdown | none |  |
| No answer within five seconds | `request` | the helper is closed | breakdown | `test_a_helper_that_answers_too_late_is_closed_after_five_seconds` | W-SIGNER-1 (Windows) |
| An answer is longer than 16 KB | `request` | the helper is closed | protects | `test_an_answer_longer_than_the_client_reads_closes_the_helper` | M-FMAP-3k, W-SIGNER-2 |
| An answer is not one JSON object | `request` | the helper is closed | protects | `test_an_answer_that_is_not_one_json_object_closes_the_helper` | shared reader: M-JSON-2a |
| An answer has another member, or belongs to another request | `request` | the helper is closed | protects | `test_an_answer_with_a_member_more_closes_the_helper`; `test_an_answer_to_another_request_closes_the_helper` | M-FMAP-3g, M-FMAP-3h |
| A proof is not text, or is too long | `sign` in `hardware_signer.py` | the helper is closed | protects | `test_a_proof_that_is_not_a_string_or_is_too_long_closes_the_helper` | M-FMAP-3i, M-FMAP-3j |
| The helper ends during a session | `supervise_signer`, `run` | `session_failed`, exit 1, and "the signing helper stopped, or gave an answer the broker cannot use" | breakdown | `test_a_helper_that_stops_is_the_reason`; `test_an_interactive_session_ends_with_the_same_reason_and_the_terminal_put_back`; `test_a_helper_that_stops_stays_the_reason_when_clearing_up_fails` | M-HELPER-1a, M-HELPER-1d, M-HELPER-1h |
| The helper ends after Claude Code has left, or while a session that is over is being cleared up | `serve_claude` | nothing: the session's own result stands | breakdown | `test_a_helper_that_stops_after_claude_code_has_left_does_not_cost_the_reply`; `test_a_helper_that_stops_while_an_ended_session_is_cleared_up_changes_nothing` | M-HELPER-1e, M-HELPER-1j |
| Claude Code leaves over a request the helper did not sign | `serve_claude` | the same line as when the helper ends | breakdown | `test_a_helper_that_answers_wrongly_is_the_reason_even_if_claude_code_leaves_first` | M-HELPER-1f |
| Signing fails during the first sign-in | `token_request` | `session_failed`, exit 1; the browser says "Login failed" | breakdown | `test_a_sign_in_reports_such_an_answer_as_a_signer_failure` |  |

### 4. Sign-in and token exchange

Most rows end in `session_failed`, exit 1, after the line with the reason.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| A certificate authority file is missing or invalid | `tls_client` in `oidc.py` and `lab_invoke.py` | `session_failed`, exit 1 | breakdown | `test_an_authority_file_that_cannot_be_used_is_named` |  |
| A server's certificate is from another authority, for another name, or has expired | `tls_client`, `https_client` | at the start `session_failed`, exit 1; later, as a server that cannot be reached | protects | `test_a_server_is_asked_only_with_a_certificate_that_holds` | M-FMAP-1a to M-FMAP-1d |
| Keycloak cannot be reached | `Keycloak.request` | `session_failed`, exit 1 | breakdown | `test_a_server_that_is_silent_or_shows_a_wrong_certificate_is_named` |  |
| Keycloak describes itself otherwise than the lab expects | `discover` | `session_failed`, exit 1 | protects | `test_discovery_pins` | M-FMAP-4j, M-FMAP-4k, M-FMAP-4l, M-FMAP-4x, M-FMAP-4y |
| Keycloak's keys are malformed, private, short, share an id, or none fits | `load_keys` | `session_failed`, exit 1 | protects | `test_issuer_keys_that_do_not_fit_are_refused`; `test_a_short_issuer_key_is_refused` | M-FMAP-4m to M-FMAP-4q |
| The port for the sign-in's answer is taken | `login` | `session_failed`, exit 1 | breakdown | `test_port_conflict_never_opens_browser` |  |
| The browser does not open | `login` | `session_failed`, exit 1 | breakdown | `test_the_ways_a_browser_sign_in_fails_are_told_apart` |  |
| The sign-in is not finished in time | `login` | `session_failed`, exit 1 | breakdown | `test_the_ways_a_browser_sign_in_fails_are_told_apart` |  |
| The browser's answer has another host, issuer, state or path, a field twice, or comes too late | `callback_code` | the browser gets 400 and the broker goes on waiting, until its own time is up | protects | `test_invalid_callback`; `test_callback_path_host_duplicates_and_deadline` | M-FMAP-4r to M-FMAP-4v |
| A second answer arrives for one sign-in | `do_GET` in `login.py` | the browser gets 400, or finds that the listener has gone | protects | `test_a_listener_that_has_its_answer_redeems_no_second_one` | M-FMAP-4w |
| Keycloak refuses the code, or its reply or ID token is not valid | `redeem`, `validate_id_token` | `session_failed`, exit 1; the browser says "Login failed" | protects | `test_a_reply_that_is_not_bound_is_refused`; `test_invalid_identity`; `test_bad_signature_and_algorithm`; `test_duplicate_claim_and_missing_nonce` | the token's type: M-FMAP-4z; the JSON reader: M-JSON-1b (see below) |
| An interactive session gets no refresh token | `acquire` | a line that says to run `docker compose down`, then `session_failed`, exit 1 | breakdown | `test_an_interactive_start_without_a_refresh_token_stops_before_claude_code_and_names_the_fix` |  |
| The authorization server cannot be reached or refuses the exchange | `exchange_token` | `session_failed`, exit 1 | breakdown | `test_a_start_that_fails_at_the_exchange_closes_the_connection_to_keycloak` (the clean-up only) |  |
| The token is not a DPoP token | `exchange_token` | `session_failed`, exit 1 | protects | `test_the_exchange_refuses_a_token_that_is_not_dpop` | M-FMAP-4a |
| The token's key id names two keys | `exchange_token` | `session_failed`, exit 1 | protects | `test_the_exchange_refuses_a_token_whose_key_id_names_two_keys` | M-FMAP-4b |
| The token's signature, audience, issuer or expiry is wrong | `exchange_token` | `session_failed`, exit 1 | protects | `test_the_exchange_refuses_a_token_with_a_bad_signature`; `test_the_exchange_refuses_a_token_for_another_audience`; `test_the_exchange_refuses_a_token_from_another_issuer`; `test_the_exchange_refuses_an_expired_token` | M-FMAP-4c to M-FMAP-4f |
| The token has a second audience, another key or another scope | `exchange_token` | `session_failed`, exit 1 | protects | `test_the_exchange_refuses_a_token_whose_audience_is_not_alone`; `test_the_exchange_refuses_a_token_bound_to_another_key`; `test_the_exchange_refuses_a_token_with_another_scope` | M-FMAP-4g, M-FMAP-4h, M-FMAP-4i |

### 5. Checking the tokens

The gateways' own checks, made by the broker before it uses a token. At start every row ends in `session_failed`, exit 1; during a renewal it counts as a refusal, unless the row says otherwise.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| A certificate authority file is missing or invalid | `https_client` | `session_failed`, exit 1 | breakdown | `test_an_authority_file_that_cannot_be_used_is_named` |  |
| The token is not valid: type, key, signature, issuer, audience, times | `validate_access_token` | `session_failed`, exit 1 | protects | `test_a_bad_mcp_token_or_a_gateway_that_is_down_stops_the_session`; `test_renewed_tokens_that_fail_a_check_are_a_refusal` | M-AT-1a to 1l (gateway suite) |
| The authorization server's keys cannot be fetched | `Trust.key` | `session_failed`, exit 1; in a renewal, tried again | breakdown | `test_tokens_that_fail_the_gateways_own_checks_are_named` |  |
| The token is for another client or scope | `enforce_policy` | `session_failed`, exit 1 | protects | the same two | M-POLICY-1a, M-POLICY-1b (gateway suite) |
| The model token is tied to another key | `verified` | `session_failed`, exit 1 | protects | `test_a_model_token_bound_to_another_key_stops_the_session` | M-FMAP-5a |
| The MCP token is tied to another key | `verified` | `session_failed`, exit 1 | protects | `test_a_bad_mcp_token_or_a_gateway_that_is_down_stops_the_session` | M-FMAP-5b |
| The model gateway does not answer | `run` | `session_failed`, exit 1 | breakdown | `test_a_server_that_is_silent_or_shows_a_wrong_certificate_is_named` |  |
| The MCP gateway does not answer | `run` | `session_failed`, exit 1 | breakdown | `test_a_bad_mcp_token_or_a_gateway_that_is_down_stops_the_session` |  |
| Renewed tokens are not for the same gateways | `run` | a refused renewal | protects | `test_renewed_tokens_that_fail_a_check_are_a_refusal` | M-FMAP-5c |

### 6. The local listener

Every row ends in `session_failed`, exit 1.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The session's folder cannot be made | `serve_claude` | `session_failed`, exit 1 | breakdown | `test_the_stages_of_a_session_are_told_apart` |  |
| No port can be had on loopback | `serve_claude` | `session_failed`, exit 1 | breakdown | none |  |
| The listener does not start within five seconds | `serve_claude` | `session_failed`, exit 1 | breakdown | `test_the_stages_of_a_session_are_told_apart` (one that fails, not one that is slow) |  |
| The session has ended before Claude Code starts | `serve_claude` | `session_failed`, exit 1 | protects | `test_a_session_that_has_ended_before_claude_code_starts_does_not_start_it` | M-FMAP-6a |
| The listener stops while Claude Code runs | `serve_claude` | `session_failed`, exit 1 | breakdown | `test_a_listener_that_stops_or_does_not_end_is_named` |  |

### 7. Starting Claude Code

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| A configuration file is already there, or is a link | `write_private` | `session_failed`, exit 1 | protects | `test_the_configuration_file_is_never_written_over_an_existing_one` | M-FMAP-7a, W-BROKER-4 |
| The pipe for its report cannot be made | `serve_claude` | `session_failed`, exit 1 | breakdown | none |  |
| It cannot be started | `serve_claude` | `session_failed`, exit 1 | breakdown | `test_the_stages_of_a_session_are_told_apart` |  |
| A fixed prompt is not done a minute after the token's end | `serve_claude` | `session_failed`, exit 1 | breakdown | `test_a_fixed_prompt_still_gets_its_minute_after_the_token_ends` (the length of the wait only) |  |
| It ends with an error | `serve_claude` | its own exit code | breakdown | `test_an_unreadable_report_is_a_failure` (MCP mode) |  |
| Its report lacks the tools or the reply | `serve_claude` | "Claude Code's session report could not be read", exit 1 or its own code | breakdown | `test_an_unreadable_report_is_a_failure` |  |
| Its report says it failed | `serve_claude` | the reply, exit 1 | breakdown | `test_an_unreadable_report_is_a_failure` |  |
| A tool call failed | `serve_claude` | "A tool call failed or was refused", exit 1 | breakdown | `test_the_broker_exits_with_a_failure_when_a_tool_call_did_not_succeed` |  |
| A line of its report is longer than 4 MB | `read_report` | as a report that cannot be read | breakdown | `test_an_unreadable_report_is_a_failure` |  |

### 8. Each model request

The status is what Claude Code gets; the word after it is the event in the broker's log. The session goes on unless the row says otherwise.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The path or the method is another one | `create_app` | 404 or 405, with no line in the broker's log | breakdown | `test_rejects_local_requests_and_expiry_before_forwarding` (404); `test_refuses_other_local_requests_and_sends_nothing` (404 and 405, for `/mcp`) |  |
| The `Host` header is not the listener's | `check_local_request` | 400 `local_boundary_rejected` | protects | `test_rejects_local_requests_and_expiry_before_forwarding` | M-LOCAL-1e |
| There is an `Origin` or `Forwarded` header | `check_local_request` | 400 `local_boundary_rejected` | protects | `test_p_local_1_pinned_secrets_and_empty_boundary_headers` | M-FMAP-8a, M-FMAP-8b |
| There is a `DPoP` header | `check_local_request` | 400 `local_boundary_rejected` | protects | `test_rejects_local_requests_and_expiry_before_forwarding` | M-LOCAL-1a |
| There is an `X-Forwarded-` header | `check_local_request` | 400 `local_boundary_rejected` | protects | `test_rejects_local_requests_and_expiry_before_forwarding` | M-LOCAL-1b |
| The `Authorization` header is too long | `access_credential` | 431 `header_too_large` | protects | `test_p_local_1_accepts_exactly_a_local_request_with_the_session_secret` | M-CRED-1f (gateway suite) |
| There are two credentials, a cookie or an API key | `access_credential` | 400 `ambiguous_credentials` | protects | `test_rejects_local_requests_and_expiry_before_forwarding` | M-CRED-1a to 1d, M-CRED-1g (gateway suite) |
| There is no credential | `access_credential` | 401 `authentication_failed` | protects | `test_rejects_local_requests_and_expiry_before_forwarding` | M-CRED-1e, M-CRED-1h (gateway suite) |
| The session's secret is wrong | `check_local_request` | 401 `local_authentication_failed` | protects | `test_rejects_local_requests_and_expiry_before_forwarding` | M-LOCAL-1c |
| The session has ended | `check_active` | 401 `session_expired` | protects | `test_rejects_local_requests_and_expiry_before_forwarding` | M-LOCAL-1d, M-LOCAL-1f |
| The body takes longer than 15 seconds | `create_app` | 400 `local_body_timeout` | breakdown | none on this path |  |
| The content type or encoding is wrong | `read_messages` | 415 `unsupported_media` | breakdown | none in the broker's suite |  |
| There is a query other than `beta=true` | `read_messages` | 400 `invalid_query` | protects | `test_rejects_local_requests_and_expiry_before_forwarding` | M-FMAP-8c |
| The body is over 1 MB | `read_messages` | 413 `body_too_large` | breakdown | `test_rejects_local_requests_and_expiry_before_forwarding` |  |
| The body is not one JSON object, or is nested too deep | `read_messages` | 400 `invalid_json` | breakdown | `test_a_body_that_is_read_but_cannot_be_rewritten_is_refused_and_nothing_is_sent` (depth only) | M-JSON-2c, M-JSON-2d (gateway suite) |
| The body carries a credential, or `stream` is not true or false | `read_messages` | 400 `invalid_body` | protects | `test_a_credential_in_the_body_or_a_stream_that_is_not_a_boolean_is_refused_and_nothing_is_sent` | M-FMAP-8d, M-FMAP-8e, M-FMAP-8f |
| There are two system messages, or one that is not text | `mock_compatible_body` | 400 `unsupported_inline_system_message` | breakdown | `test_adapts_single_inline_system_message_for_text_mock` | M-INLINE-1a, M-INLINE-1b, M-INLINE-1c |
| A number cannot be written as JSON | `mock_compatible_body` | 400 `unsupported_number` | breakdown | `test_a_body_that_cannot_be_written_back_as_json_is_refused_by_the_broker` | M-INLINE-1d |
| The body can be read and not written again | `mock_compatible_body` | 400 `invalid_json` | breakdown | `test_a_body_that_is_read_but_cannot_be_rewritten_is_refused_and_nothing_is_sent` | M-INLINE-1e |
| The body is over 1 MB once rewritten | `mock_compatible_body` | 413 `body_too_large` | breakdown | `test_adapts_single_inline_system_message_for_text_mock` |  |
| The caller leaves while sending the body | `create_app` | `client_disconnected` | breakdown | none on this path |  |
| An error nobody foresaw, before forwarding | `create_app` | 500 `invocation_failed` | breakdown | `test_an_unexpected_error_is_logged_once_and_passed_on` |  |
| The session ends while the request waits its turn | `BrokerInvocation.forward` | 401 `session_expired` | protects | `test_a_request_that_waited_its_turn_does_not_ask_a_signer_that_failed_meanwhile` | none possible (see below) |
| The session ends between a nonce challenge and the second try | `open_upstream` | 401 `session_expired` | protects | `test_a_session_that_ends_between_the_challenge_and_the_retry_asks_for_no_second_proof` | M-FMAP-8g |
| The signer fails | `sign` | 503 `signer_unavailable`; the session ends | protects | `test_a_failed_signer_is_reported_as_a_failed_request` | M-FMAP-8h |
| The session ends while the proof is made | `sign` | 401 `session_expired` | protects | `test_a_session_that_ends_during_the_wait_sends_nothing` | V-RELAY-b2 |
| The gateway cannot be reached, or is too slow | `Invocation.__call__` | 502 `gateway_failed`, 504 `gateway_timeout` | breakdown | `test_only_retries_explicit_well_formed_nonce_challenge`; `test_a_broken_connection_to_a_gateway_is_a_named_refusal` |  |
| The gateway sends nothing for 15 seconds, before a reply or between two pieces of one | `https_client` sets the wait; `Invocation.__call__` answers | 504 `gateway_timeout`, or an error event once the reply has begun. With the Bedrock backend the gateway waits as long for Bedrock, so a model that goes quiet for 15 seconds ends this way ([seen live](../workflow/releases/0.18.0/real-model-long-session/outcome.md#findings), where Claude Code showed "API Error: 504") | breakdown | `test_only_retries_explicit_well_formed_nonce_challenge` for a wait that ends before a reply; none for the 15 seconds themselves or for a wait between two pieces |  |
| The gateway's nonce is malformed | `open_upstream` | 502 `invalid_gateway_nonce` | protects | `test_only_retries_explicit_well_formed_nonce_challenge` | M-FMAP-8i |
| The gateway answers anything but 200, or in another form | `Invocation.forward` | 502 `invalid_gateway_response`, whatever the gateway's own status (fault 2) | breakdown | `test_only_retries_explicit_well_formed_nonce_challenge` (401 only) |  |
| A whole reply is not JSON | `Invocation.forward` | 502 `invalid_gateway_response` | breakdown | none |  |
| A reply is over 1 MB | `bounded_bytes` | 502 `mock_response_too_large` (fault 6); for a streamed reply, status 200 and then an error event | breakdown | none |  |
| A request and its reply take more than 60 seconds, its wait for a turn included | `Invocation.__call__` | 504 `gateway_timeout`, or an error event once the reply has begun | breakdown | none in the broker's suite |  |
| The caller leaves while the request is served | `Invocation.__call__` | `client_disconnected`; the gateway's reply is dropped | breakdown | `test_a_request_whose_caller_leaves_during_the_wait_for_a_proof_is_not_sent` |  |
| The reply cannot be written to the caller | `Invocation.__call__` | `client_disconnected` | breakdown | none |  |
| An error nobody foresaw, while forwarding | `Invocation.__call__` | `invocation_failed` | breakdown | none |  |

### 9. Each MCP request

The local boundary is the same as for a model request, with the same tests run on both paths.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The content type or encoding is wrong | `read_mcp` | 415 `unsupported_media` | breakdown | `test_refuses_other_local_requests_and_sends_nothing` |  |
| There is a query | `read_mcp` | 400 `invalid_query` | protects | `test_refuses_other_local_requests_and_sends_nothing` | M-FMAP-9a |
| An MCP header is sent twice | `read_mcp` | 400 `local_boundary_rejected` | protects | `test_refuses_other_local_requests_and_sends_nothing` | M-FMAP-9b |
| An MCP header is empty, too long or does not print | `read_mcp` | 400 `local_boundary_rejected` | protects | `test_refuses_locally_and_sends_nothing` | M-FMAP-9c, M-FMAP-9d, M-FMAP-9e |
| The body is over 1 MB | `read_mcp` | 413 `body_too_large` | breakdown | `test_refuses_other_local_requests_and_sends_nothing` |  |
| The body takes longer than 15 seconds | `create_app` | 400 `local_body_timeout` | breakdown | `test_a_body_that_does_not_arrive_is_given_up_on` |  |
| The session has ended | `forward_mcp` | 401 `session_expired` | protects | `test_an_ended_session_is_refused_at_the_door_and_again_before_signing` | V-RELAY-b |
| The signer fails | `sign` | 503 `signer_unavailable`; the session ends | protects | `test_a_failed_signer_is_reported_as_a_failed_request` | M-FMAP-9f |
| The session ends while the proof is made | `sign` | 401 `session_expired` | protects | `test_a_session_that_ends_during_the_wait_sends_nothing` | V-RELAY-b2 |
| The gateway's nonce is malformed | `forward_mcp` | 502 `invalid_mcp_gateway_nonce` | protects | `test_gateway_replies` | M-FMAP-9g |
| The gateway refuses the broker's credential | `forward_mcp` | 502 `mcp_gateway_refused_credential` | protects | `test_gateway_replies` | M-RELAY-2b, V-RELAY-c |
| A reply is over 1 MB, or not marked as JSON (what it holds is not read) | `forward_mcp` | 502 `invalid_mcp_gateway_response` | breakdown | `test_gateway_replies` |  |
| No reply within 35 seconds, the wait for a turn included | `create_app` | 504 `mcp_gateway_timeout` | breakdown | `test_the_deadline_bounds_a_slow_gateway` |  |
| The gateway cannot be reached | `create_app` | 502 `mcp_gateway_failed` | breakdown | `test_a_broken_connection_to_a_gateway_is_a_named_refusal` |  |
| The caller leaves | `create_app` | `client_disconnected`; the call is not sent, or is given up | breakdown | `test_a_tool_call_whose_caller_leaves_after_it_was_sent_is_given_up_at_once` | V-LEFT-a to V-LEFT-e |
| An error nobody foresaw | `create_app` | 500 `mcp_request_failed` | breakdown | `test_an_unexpected_error_is_logged_once_and_passed_on` |  |
| A tool call does not succeed | `tool_call_succeeded` | remembered; the broker ends with exit 1 | breakdown | `test_the_session_remembers_a_tool_call_that_did_not_succeed` | M-TOOLOK-1a, M-TOOLOK-1b, M-TOOLOK-1c |

### 10. Renewal and the session's end

Only with `--interactive`. An end that the tokens bring prints a line that says why, with exit code 0. A signing helper that fails ends it as a failure, with exit code 1.

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The signer fails during a renewal | `keep_alive`, `Signing` | the session ends at once: `session_failed`, exit 1, and "the signing helper stopped, or gave an answer the broker cannot use" | protects | `test_a_signer_that_fails_ends_the_session_at_once`; `test_a_signer_that_fails_during_a_renewal_is_named_wherever_it_fails`; `test_a_signer_that_fails_during_a_renewal_is_a_failure_and_not_an_ending` | M-FMAP-10a, M-FMAP-10b, M-FMAP-10c, M-HELPER-1g |
| A service cannot be reached | `renewal_failure` | tried again every 15 seconds until the tokens end | breakdown | `test_a_service_that_cannot_be_reached_is_tried_again_every_15_seconds` |  |
| The renewal is refused, or the new tokens fail a check | `renewal_failure`, `keep_alive` | not tried again; the session ends with its tokens | protects | `test_a_refusal_is_not_tried_again_and_the_tokens_are_used_to_their_end` | M-FMAP-10d to M-FMAP-10g |
| Keycloak's fresh ID token is for another person or another sign-in | `continues` in `oidc.py` | a refused renewal | protects | `test_a_refresh_reply_that_fails_a_check_is_refused_and_nothing_is_kept` | M-FMAP-10l, M-FMAP-10m |
| A renewal outlasts the tokens | `keep_alive` | given up, as a service that cannot be reached | breakdown | `test_a_renewal_that_outlasts_the_tokens_is_given_up` |  |
| New tokens arrive after the old ones ended | `keep_alive` | not used; the session ends | protects | `test_tokens_that_arrive_after_the_old_ones_expired_are_not_put_in_place` | M-FMAP-10h |
| The hour is up | `keep_alive` | "its sign-in has lasted one hour" | protects | `test_tokens_that_would_outlast_the_hour_are_cut_to_it`; `test_tokens_are_renewed_with_two_minutes_left_until_the_hour_is_up` | M-FMAP-10i, M-FMAP-10j, M-FMAP-10k |
| The tokens end | `keep_alive` | "its token has expired" | breakdown | `test_the_session_ends_when_the_token_does_and_the_terminal_is_put_back` |  |
| A request found that the signer failed | `keep_alive` | the session ends, with the same line | breakdown | `test_a_signer_that_fails_on_a_request_ends_the_session_with_that_reason` |  |

### 11. Stopping Claude Code and cleaning up

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The broker is told to stop | `run`, `serve_claude` | `session_cancelled`, exit 130 | breakdown | `test_a_broker_stopped_from_outside_stops_claude_code_and_puts_the_terminal_back` (not the exit code) |  |
| Claude Code cannot be signalled | `serve_claude` | `session_failed`, exit 1 | breakdown | none |  |
| Claude Code does not leave within two seconds | `serve_claude` | it is ended by force | breakdown | `test_a_second_stop_while_claude_code_is_slow_to_leave_still_cleans_up` |  |
| An interactive Claude Code has already left | `serve_claude` | it is not signalled: its number may be another program's | protects | `test_a_claude_code_that_has_left_is_not_signalled` | M-FMAP-11a |
| The terminal cannot be put back | `serve_claude` | `session_failed`, exit 1 | breakdown | none |  |
| The listener does not stop within five seconds | `serve_claude` | `session_failed`, exit 1, even after a session that went well (fault 5) | breakdown | `test_a_listener_that_stops_or_does_not_end_is_named` (one that fails, not one that is slow) |  |
| The session's folder cannot be removed | `serve_claude` | `session_failed`, exit 1 | breakdown | none |  |

### 12. Windows only

| What goes wrong | Where | What is seen | Kind | Test | Proof |
|---|---|---|---|---|---|
| The job that holds Claude Code cannot be made | `Job` | `session_failed`, exit 1 | breakdown | none |  |
| Claude Code cannot be put in the job, or let run | `Job.add` | it is ended, then `session_failed`, exit 1 | protects | `test_a_claude_code_that_cannot_be_put_in_the_job_or_let_run_is_ended`; `test_claude_code_does_not_run_before_it_is_in_the_job`; `test_nothing_claude_code_started_outlives_the_session_and_its_folder_is_removed` | W-BROKER-2, W-BROKER-7, W-BROKER-9, W-BROKER-10 |
| Windows cannot say what runs in the job | `Job.running` | `session_failed`, exit 1 | breakdown | none |  |
| Ctrl-Break, or the window is closed | `StopRequests` | `session_cancelled`, exit 130 | breakdown | `test_ctrl_break_ends_the_broker_with_130_and_leaves_nothing_behind` | W-BROKER-6 |
| The session's folder is not private | `make_private_folder` | `session_failed`, exit 1 | protects | `test_the_session_folder_is_private_to_the_user_while_claude_code_runs` | W-BROKER-3 |
| A private file would be written over another | `create_private_file` | `session_failed`, exit 1 | protects | `test_a_private_file_is_never_made_over_something_that_is_there` | W-BROKER-4 |
| The console cannot be put back | `restore_console` | nothing is said | breakdown | `test_after_an_interactive_session_is_stopped_the_console_is_as_it_was` (that it is put back) | W-BROKER-5 |
| The thread that reads the report fails | `report_pipe` | as a report that cannot be read | breakdown | none |  |
| The helper needs a moment to delete its key | `close` in `hardware_signer.py` | it is given two seconds | protects | `test_closing_lets_the_helper_end_by_itself` | W-SIGNER-3 |

## Protecting checks without a proof of their own

Four rules are checked twice, so removing one of the two changes nothing that a
test could see. Each has a test of the rule, and no entry for the second check.

- **The session ends while a request waits its turn.** `BrokerInvocation.forward`
  and `open_upstream` ask the same question, one directly after the other.
- **A configuration file that is a link.** Refusing a file that exists
  (`O_EXCL`) refuses a link as well; `O_NOFOLLOW` adds nothing on a Mac or Linux.
- **The path of the browser's answer.** `callback_code` looks at it before and
  after taking the address apart.
- **More than one nonce in a reply**, from either gateway. The function that
  remembers a nonce refuses it too.

One entry, M-FMAP-4d, is caught by the kind of refusal only: without the
library's audience check, the broker's own comparison still refuses the token.

The checks of Keycloak's ID token (`validate_id_token`) have tests, and a proof
only for the reading of its JSON. Rules on generated inputs for it are on the
[roadmap's backlog](../workflow/ROADMAP.md#backlog).

## Faults found while making this list

Each was tried on 2026-12-15 with stand-ins for the servers
([what was run](../workflow/releases/0.17.0/broker-failure-map/outcome.md#the-seven-faults)).
None lets anyone past a check. Numbers 3 and 4 were fixed on 2026-12-15 by
[`broker-failure-reasons`](../workflow/releases/0.17.0/broker-failure-reasons/spec.md),
and number 1 on 2026-12-16 by
[`broker-helper-death-exit-code`](../workflow/releases/0.18.0/broker-helper-death-exit-code/spec.md);
the others are on the roadmap's backlog.

1. Fixed. A signing helper that ended during a session was reported as if the person
   had stopped the broker: `session_cancelled`, exit code 130, and no reason.
2. Claude Code gets 502 for every refusal of the model gateway, so it cannot
   tell a busy model (429) from a gateway that is broken.
3. Fixed. A client key that is refused, Keycloak being down and a gateway being
   down printed exactly the same lines.
4. Fixed. An error of a kind `main` did not name ended in a Python traceback. A
   client key on a curve the library does not know did this.
5. A listener that is slow to stop turns a session that went well into
   `session_failed`. Seen only with a delay put there on purpose.
6. A reply over 1 MB is logged as `mock_response_too_large`, whatever the model.
7. A request too long for the signing helper fails and leaves the helper open,
   where every other failure closes it. Nothing sends one that long today.
