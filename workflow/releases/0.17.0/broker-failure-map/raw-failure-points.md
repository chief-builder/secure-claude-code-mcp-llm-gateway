# Raw findings: failure points and their tests

An explorer's report of 2026-12-15, read from the code at commit `1acb4a6`, kept as
working material for this task. Line numbers are of that commit. Nothing here was
run. The task's pages are written from it after the findings are checked.

## Broker failure map (read-only; I ran no tests and started no processes)

**Abbreviations.** Source files:
- B = `components/broker/broker.py`
- HS = `components/broker/hardware_signer.py`
- BW = `components/broker/broker_windows.py`
- GW = `components/gateway/gateway.py`
- LI = `components/gateway/lab_invoke.py`
- OI = `components/oauth-lab/oidc.py`
- LG = `components/oauth-lab/login.py`
- LA = `components/oauth-lab/lab_addresses.py`
- WP = `components/oauth-as/windows_private.py`

Broker test files are in `components/broker/tests/`:
- tb = `test_broker.py`
- tm = `test_broker_mcp.py`
- ti = `test_broker_interactive.py`
- tr = `test_broker_renewal.py`
- tw = `test_broker_proof_wait.py`
- tp = `test_broker_properties.py`
- to = `test_broker_orders.py`
- ts = `test_hardware_signer_stand_in.py`
- th = `test_hardware_signer.py` (skips without `SECURE_SIGNER_TEST_BINARY`)
- tt = `test_tpm_signer.py` (Windows CI only)
- twin = `test_broker_on_windows.py` (Windows only)

Other suites, cited when the broker suite has nothing: `components/oauth-lab/tests/test_login.py` (oauth-lab:login), `components/oauth-as/tests/test_windows_private.py` (oauth-as:wp).

Kind: S = security check, A = availability failure. "gw-suite" means the mutant changes shared code in GW and is proven only by `components/gateway/tests/test_gateway_properties.py`, not by a broker test.

### 1. Start and options
| # | Where | Condition | Seen | Kind | Test | Mutant |
|---|---|---|---|---|---|---|
|1.1|LA:144-147 (import)|Bad `--addresses` file|`addresses: <reason>`, exit 1|A|NONE in broker suite|NONE|
|1.2|B `main` 982-996|Missing or unknown option|argparse usage message, exit 2|A|NONE|NONE (M-ADDR-2m covers `allow_abbrev` only)|
|1.3|B `main` 997-998|`--interactive` without a terminal on stdin and stdout|`--interactive needs a terminal`, exit 2|A|ti::test_interactive_without_a_terminal_is_refused_before_any_sign_in|NONE|
|1.4|B `main` 1016-1018|`claude` not on PATH|`session_failed`, exit 1, nothing printed|A|NONE|NONE|
|1.5|B `main` 1021-1023|KeyboardInterrupt or CancelledError (also SIGTERM via B:941)|`session_cancelled`, exit 130|A|NONE at `main` level|NONE|
|1.6|B `main` 1024-1025|Exception type not in the list (RuntimeError, RecursionError, `termios.error`, `webbrowser.Error`; probably `cryptography` UnsupportedAlgorithm, a guess)|Python traceback, exit 1|A|NONE|NONE|

### 2. The client key file (`read_exchange_key` B:115-129, `read_owner_only` B:97-112)
Every row ends in `session_failed` and exit 1, with nothing printed.

| # | Where | Condition | Kind | Test | Mutant |
|---|---|---|---|---|---|
|2.1|B:117-118|Folder is a symbolic link or a junction|S|Windows junction: tb::test_on_windows_the_client_key_is_read_only_from_a_folder_private_to_the_user. Mac symlink: NONE|W-BROKER-1 (junction only)|
|2.2|B:119|Folder missing (`resolve(strict=True)`)|A|NONE|NONE|
|2.3|B:120-121|Folder inside the repository|S|tb::test_a_client_key_inside_the_repository_is_refused|NONE|
|2.4|B:99|Mac: `O_NOFOLLOW`/`O_DIRECTORY` open of the folder fails|S|NONE|NONE|
|2.5|B:102-103|Mac: folder owner is not the user, or mode is not 0700|S|NONE|NONE|
|2.6|B:104|Mac: key file is a symbolic link, or missing (OSError)|S|NONE|NONE|
|2.7|B:107-109|Mac: file not regular, wrong owner, mode not 0600, or more than one link|S|tb::test_lab_exchange_key_requires_safe_path_and_permissions (mode 0644 only)|NONE|
|2.8|WP `read_private` 237-254 (via B:122)|Windows: folder or file not private, is a link, has two names, or the path differs|S|tb Windows test above (Everyone grant); oauth-as:wp test_an_entry_for_everyone_is_refused, test_entries_taken_from_the_folder_above_are_refused, test_another_owner_is_refused, test_a_key_file_with_a_second_name_is_refused, test_a_junction_to_a_private_folder_is_refused, test_a_key_file_that_is_a_link_is_refused, test_a_missing_folder_or_key_is_refused|W-FILE-1, 2, 4, 5; M-WINKEY-1a to 1h. The path check (WP:253) has none|
|2.9|B:124-125|Key larger than 65,536 bytes|S|NONE|NONE|
|2.10|B:126|Not PEM, or encrypted (ValueError or TypeError)|A|NONE|NONE|
|2.11|B:127-128|Not RSA, or under 2048 bits|S|NONE|NONE|

### 3. The signing helper
| # | Where | Condition | Seen | Kind | Test | Mutant |
|---|---|---|---|---|---|---|
|3.1|B:1007|`--secure-signer` path missing|`session_failed`, exit 1, no event before it|A|NONE|NONE|
|3.2|HS:34|Helper cannot be started (Popen OSError)|same|A|NONE|NONE|
|3.3|HS:45, 71-98|`public` request fails: helper dead, slow, or a bad answer. Helper stderr goes to DEVNULL (HS:35)|same; the Mac screen-locked case lands here|A|tt::test_without_a_tpm_the_client_has_no_signer, tt::test_without_a_tpm_the_broker_starts_no_session (Windows CI only)|NONE|
|3.4|HS:47-53|Public key has the wrong members, length, or is not on the curve|same|S|NONE|NONE|
|3.5|HS:55-61, B:1008-1014|Helper built for other addresses, or refuses `addresses`|prints "build it again" line, then `session_failed`, exit 1|S|ts::test_a_helper_built_for_other_addresses_is_refused_before_it_signs, ts::test_the_broker_ends_with_a_line_that_says_to_build_the_helper_again, th::test_a_helper_built_for_other_addresses_signs_for_those_and_is_refused_here|M-ADDR-3a, 3b, 3c, 3e|
|3.6|HS:71-72|Request over 24,576 bytes, or helper already ended. This path does **not** close the helper|ValueError|A|helper ended: ts::test_an_answer_that_is_not_one_json_object_closes_the_helper (second `sign`). Size: NONE|NONE|
|3.7|HS:75-83 (Mac), 112-114 (Windows)|No answer within 5 s|ValueError, helper closed|A|ts::test_a_helper_that_answers_too_late_is_closed_after_five_seconds|W-SIGNER-1 (Windows); Mac: NONE|
|3.8|HS:85-86, 115-116|End of output, or more than 16 KiB buffered|ValueError, helper closed|S|ts::test_an_answer_longer_than_the_client_reads_closes_the_helper; Windows flood test|W-SIGNER-2 (Windows); Mac: NONE|
|3.9|HS:90-93|Not one JSON object, members other than {id, answer}, or a different id|ValueError, helper closed|S|ts::test_an_answer_that_is_not_one_json_object_closes_the_helper. A different id or an extra member: NONE|NONE in the broker suite (M-JSON-2a/2b change `foundation.read_object`, oauth-as suite)|
|3.10|HS:126-128|Proof is not a string, or over 8192 characters|ValueError, helper closed|S|NONE|NONE|
|3.11|B `supervise_signer` 911-914|Helper process exits at any time|run task cancelled, so **`session_cancelled`, exit 130**|A|ts::test_such_an_answer_ends_the_brokers_run_as_any_helper_that_stops_does (cancellation only, not the 130)|NONE|
|3.12|OI `token_request` 182-185, swallowed at LG:89-92|Signing fails during the first sign-in|SignerFailed, which LG turns into "Login denied" (see 4.8)|A|ts::test_a_sign_in_reports_such_an_answer_as_a_signer_failure (oidc level only)|NONE|

### 4. Sign-in and token exchange (`acquire` B:192-224)
Everything except 4.9 ends in `session_failed`, exit 1, with nothing printed.

| # | Where | Condition | Kind | Test | Mutant |
|---|---|---|---|---|---|
|4.1|OI `tls_client` 90-93|Keycloak CA file missing or invalid|A|NONE|NONE|
|4.2|OI `discover` 123-150|Keycloak unreachable or 5xx (LoginUnavailable), 4xx, oversized, or metadata pins differ|S|oauth-lab:login::test_discovery_pins|NONE (M-ADDR-2d is the constant only)|
|4.3|OI `load_keys` 152-178|Bad JWKS: ids, private parameters, small key, no usable key|S|unclear: no test names these refusals|NONE|
|4.4|LG:108|Callback port busy (OSError)|A|oauth-lab:login::test_port_conflict_never_opens_browser|NONE (M-ADDR-2o guards the bind address)|
|4.5|LG:119-120|Browser could not be opened|A|NONE|NONE|
|4.6|LG:121-124|Sign-in not finished in time|A|NONE (the deadline in `callback_code` is a different check)|NONE|
|4.7|LG `callback_code` 21-52, 78-85|Callback has the wrong host, state, iss or path, or duplicates|S; browser gets 400 and the wait goes on|oauth-lab:login::test_invalid_callback, test_callback_path_host_duplicates_and_deadline, test_listener_rejects_then_redeems_at_most_once|NONE|
|4.8|LG:89-94, 127-128 (OI `redeem`/`validate_id_token` 202-289)|Code refused, token reply invalid, ID token invalid, signer fails, or Keycloak down. All become "Login denied"; the browser tab says "Login failed"|S|oauth-lab:login::test_token_response, test_a_reply_that_is_not_bound_is_refused, test_invalid_identity, test_bad_signature_and_algorithm, test_duplicate_claim_and_missing_nonce, test_correlated_error_consumes_without_redemption|M-JSON-1b (OI `read_object`, oauth-as suite)|
|4.9|B:208-213|Interactive, and no refresh token or no `sid`|A; prints "docker compose down…", then `session_failed`|tr::test_an_interactive_start_without_a_refresh_token_stops_before_claude_code_and_names_the_fix|NONE|
|4.10|LI:60|Authorization-server CA missing or invalid|A|NONE|NONE|
|4.11|LI:68-80|Exchange: hardware signing fails (raw ValueError, not SignerFailed), bad nonce challenge (LI:47-51), non-JSON 400, or HTTP 4xx/5xx|A|partial: tr::test_a_start_that_fails_at_the_exchange_closes_the_connection_to_keycloak (stand-in raises; checks clean-up only)|NONE|
|4.12|LI:83-84|`token_type` is not DPoP|S|NONE|NONE|
|4.13|LI:85-94|Issued token: JWKS kid not unique, bad signature, aud, iss or exp, aud not alone, `cnf` not the session key, wrong scope|S|NONE in any suite found|NONE|

### 5. Checking the tokens received, and the health checks (`run`, `verified` B:917-960)
All at start end in `session_failed`, exit 1; the last event logged is `login_succeeded`. During renewal they count as "refused" or "unreachable" (stage 10).

| # | Where | Condition | Kind | Test | Mutant |
|---|---|---|---|---|---|
|5.1|B `https_client` 227-231|CA file missing or invalid for the authorization server, gateway or MCP gateway|A|NONE|NONE|
|5.2|GW `validate_access_token` 144-171 (B:919, 926)|typ, kid, signature, iss, aud, sub, jti, iat, exp, lifetime, nbf or `cnf` shape wrong. Failure 401 `authentication_failed`|S|tm::test_a_bad_mcp_token_or_a_gateway_that_is_down_stops_the_session (MCP: aud, expired, not a token); tr::test_renewed_tokens_that_fail_a_check_are_a_refusal (model: aud, not a token)|M-AT-1a to 1l, V-AT-a/b (gw-suite)|
|5.3|GW `Trust.key` 116-124|Authorization server metadata or JWKS unreachable. Failure 503 `trust_unavailable`|A|NONE in the broker suite|NONE|
|5.4|GW `enforce_policy` 174-178 (B:920, 927)|client_id or scope wrong. Failure 403|S|tm (MCP scope, client); tr ("another client")|M-POLICY-1a/b (gw-suite)|
|5.5|B:921-922|Model token `cnf.jkt` is not the session key|S|tr::test_renewed_tokens_that_fail_a_check_are_a_refusal[model token for another key] (renewal path only; not at start)|NONE|
|5.6|B:928-929|MCP token `jkt` is not the session key|S|tm::test_a_bad_mcp_token_or_a_gateway_that_is_down_stops_the_session (other ProofClient); tr [MCP token for another key]|NONE|
|5.7|B:950|Gateway `/health` fails or is unreachable|A|NONE (the `start` helper only varies the MCP port)|NONE|
|5.8|B:951-952|MCP gateway `/health` fails|A|tm::test_a_bad_mcp_token_or_a_gateway_that_is_down_stops_the_session[503]|NONE|
|5.9|B:958-959|Renewed tokens are not for the same targets|S|tr [no MCP token in MCP mode]|NONE|

### 6. The local listener (`serve_claude` B:741-764, 844-845)
All end in `session_failed`, exit 1.

| # | Where | Condition | Kind | Test | Mutant |
|---|---|---|---|---|---|
|6.1|B:741, 749|Temporary folder or `config` cannot be made|A|NONE|NONE|
|6.2|B:750|Bind to loopback port 0 fails|A|NONE|NONE (M-ADDR-2n only checks the address is loopback)|
|6.3|B:758-763|Server task ends before starting (`OSError("Local listener failed to start")`), or 5 s pass (TimeoutError)|A|NONE|NONE|
|6.4|B:764|Session already expired before Claude Code starts (Failure 401)|S|NONE|NONE|
|6.5|B:844-845|Listener stops while Claude Code runs (`OSError("Local listener stopped unexpectedly")`)|A|NONE|NONE|

### 7. Starting Claude Code and its configuration
| # | Where | Condition | Seen | Kind | Test | Mutant |
|---|---|---|---|---|---|---|
|7.1|B `write_private` 598-605 (via 767, 771, 786)|`.claude.json` or `mcp.json` exists or is a link (`O_EXCL`/`O_NOFOLLOW`)|`session_failed` 1|S|tm::test_the_configuration_file_is_never_written_over_an_existing_one; tm::test_claude_code_is_given_a_private_configuration_file_and_no_token (mode)|W-BROKER-4 (Windows branch); Mac: NONE|
|7.2|B:793-798|Report pipe cannot be made|`session_failed` 1|A|NONE|NONE|
|7.3|B:804-818|Spawn fails|`session_failed` 1|A|NONE|NONE|
|7.4|B:841-843|Fixed prompt not finished by the token's expiry plus 60 s|`session_failed` 1 (TimeoutError)|A|NONE (ti::test_a_fixed_prompt_still_gets_its_minute_after_the_token_ends checks the value only)|NONE|
|7.5|B:847, 855, 858|Claude Code exits non-zero|its code; no broker line|A|tm::test_an_unreadable_report_is_a_failure (exit 3, MCP mode). Non-MCP: NONE|NONE|
|7.6|B:853-855|MCP: report lacks tools or reply|"Claude Code's session report could not be read", exit code or 1|A|tm::test_an_unreadable_report_is_a_failure; tm::test_a_failed_tool_call_is_said_even_when_the_report_cannot_be_read|NONE|
|7.7|B:858|MCP: report says `is_error`|reply printed, exit 1|A|tm::test_an_unreadable_report_is_a_failure[is_error]|NONE|
|7.8|B:851-852, 858|MCP: a tool call failed|"A tool call failed or was refused", exit 1|A|tm::test_the_broker_exits_with_a_failure_when_a_tool_call_did_not_succeed|NONE on these lines|
|7.9|B `read_report` 628-632|Report line longer than 4 MiB|rest is drained, not read; leads to 7.6|A|tm::test_an_unreadable_report_is_a_failure (5 MiB cases)|NONE|

### 8. Each model request (`/v1/messages`: B:460-482, `BrokerInvocation` 270-314, GW `Invocation` 275-392)
Refusals before forwarding are logged as `broker event=<event>`.

| # | Where | Condition | Status / event | Kind | Test | Mutant |
|---|---|---|---|---|---|---|
|8.1|B:359|Host header is not exactly `[host]`|400 `local_boundary_rejected`|S|tb::test_rejects_local_requests_and_expiry_before_forwarding; tp::test_p_local_1_*|M-LOCAL-1e|
|8.2|B:360|`origin` or `forwarded` present|400 same|S|tb same; tp|NONE (M-LOCAL-1a drops `dpop` only)|
|8.3|B:360|`dpop` present|400 same|S|tb; tp|M-LOCAL-1a|
|8.4|B:361|any `x-forwarded-*`|400 same|S|tb; tp|M-LOCAL-1b, V-LOCAL-c|
|8.5|GW:130-131|Authorization over 16 KiB|431 `header_too_large`|S|tp::test_p_local_1_accepts_exactly_a_local_request_with_the_session_secret|M-CRED-1f (gw-suite)|
|8.6|GW:132-135|Two Authorization headers, a comma, cookie, x-api-key, or `access_token` in the query|400 `ambiguous_credentials`|S|tb (two headers, cookie); tp|M-CRED-1a, b, c, d, g (gw-suite)|
|8.7|GW:136-140|No Authorization, or not `Bearer <token>`|401 `authentication_failed`|S|tb; tp|M-CRED-1e, h (gw-suite)|
|8.8|B:363-365|Secret does not match|401 `local_authentication_failed`|S|tb; tp::test_p_local_1_pinned_secrets_and_empty_boundary_headers|M-LOCAL-1c, V-LOCAL-b|
|8.9|B:366, 245-247|Session inactive or expired at the door|401 `session_expired`|S|tb (expiry=0); tb::test_second_local_client_with_secret_can_invoke_until_shutdown; tp|M-LOCAL-1d, 1f|
|8.10|B:465, 468-471|Body not read within 15 s|400 `local_body_timeout`|A|NONE (only the MCP path is tested)|NONE|
|8.11|GW:212-216|Content-type or encoding wrong|415 `unsupported_media`|A|NONE in the broker suite|NONE|
|8.12|GW:217-218|Query other than `beta=true`|400 `invalid_query`|S|tb (`?url=`)|NONE|
|8.13|GW:219-222|Body over 1 MiB|413 `body_too_large`|A|tb|NONE|
|8.14|GW:224-227|Not a strict JSON object, or nested too deep to read|400 `invalid_json`|A|tb::test_a_body_that_is_read_but_cannot_be_rewritten_is_refused_and_nothing_is_sent (depth only)|M-JSON-2c/2d (gw-suite)|
|8.15|GW:228-230|`access_token` or `api_key` in the body, or `stream` not a boolean|400 `invalid_body`|S|NONE in the broker suite|NONE|
|8.16|B:328-329|More than one inline system message|400 `unsupported_inline_system_message`|A|tb::test_adapts_single_inline_system_message_for_text_mock; tp::test_p_inline_1_*|M-INLINE-1a|
|8.17|B:335-339|System content not text|400 same|A|same|M-INLINE-1b, 1c|
|8.18|B:340-341|Inline content is None|400 same|A|tb::test_adapts…|NONE|
|8.19|B:345-347|Infinity cannot be written|400 `unsupported_number`|A|tm::test_a_body_that_cannot_be_written_back_as_json_is_refused_by_the_broker; tp::test_f_inline_overflowing_*|M-INLINE-1d|
|8.20|B:348-351|Too deep to write again|400 `invalid_json`|A|tb depth test; tp::test_f_inline_body_nested_too_deeply_*|M-INLINE-1e|
|8.21|B:352-353|Rewritten body over 1 MiB|413|A|tb::test_adapts… ("grows")|NONE|
|8.22|B:475-477|Caller leaves during the body read|400 `client_disconnected`|A|NONE for /v1/messages|NONE|
|8.23|B:478-481|Unplanned exception|`invocation_failed`, re-raised (500)|A|tm::test_an_unexpected_error_is_logged_once_and_passed_on[/v1/messages]|NONE|
|8.24|B:281-282|Session ended while waiting for the lock|401 `session_expired`|S|tw::test_a_request_that_waited_its_turn_does_not_ask_a_signer_that_failed_meanwhile[second=model]. Line 288 would also catch it, so removing 282 alone would go unnoticed|NONE|
|8.25|B:288|Per-attempt check, attempt 2 after a nonce challenge|401|S|NONE for model (MCP only)|NONE|
|8.26|B `sign` 257-264|Signer raises|503 `signer_unavailable`; `session.active=False`|S|tm::test_a_failed_signer_is_reported_as_a_failed_request; tw::test_a_signer_that_fails_after_a_wait_ends_the_session; tw::test_a_signer_that_fails_after_the_caller_was_cancelled_still_ends_the_session; ts::test_a_request_in_a_session_reports_such_an_answer_as_the_signer; th::test_the_broker_reports_a_real_signer_that_stops|NONE|
|8.27|B:266|Session ended during the proof wait|401|S|tw::test_a_session_that_ends_during_the_wait_sends_nothing[model]|V-RELAY-b2|
|8.28|GW:323-326|Transport error, or `httpx` timeout|502 `gateway_failed` / 504 `gateway_timeout`|A|tb::test_only_retries_explicit_well_formed_nonce_challenge[transport]; tm::test_a_broken_connection_to_a_gateway_is_a_named_refusal|NONE|
|8.29|B:306-312|Nonce challenge without exactly one 75-character nonce|502 `invalid_gateway_nonce`|S|tb [bad_nonce]|NONE|
|8.30|GW:376-379|Second challenge, any non-200 (including the gateway's 401, 403, 413 and **429**), wrong media or encoding|502 `invalid_gateway_response`|A|tb [repeated_nonce] (a 401 only)|NONE|
|8.31|GW:386-389|Non-stream reply not strict JSON|502 same|A|NONE|NONE|
|8.32|GW `bounded_bytes` 234-239|Reply over 1 MiB|502, event **`mock_response_too_large`**|A|NONE|NONE|
|8.33|GW:316, 324|60 s DEADLINE over lock wait plus the whole streamed reply|504 `gateway_timeout` (or an SSE error event once started)|A|NONE in the broker suite|NONE|
|8.34|GW:328-341|Caller leaves|`client_disconnected`; upstream closed|A|tw::test_a_request_whose_caller_leaves_during_the_wait_for_a_proof_is_not_sent[model]|NONE (the V-LEFT mutants change the MCP path)|
|8.35|GW:287-298|Writing to a departed caller|`client_disconnected`|A|NONE|NONE|
|8.36|GW:350-355|Unplanned error while forwarding|`invocation_failed`, re-raised|A|NONE|NONE|

### 9. Each MCP request (`/mcp`: B:487-538, `read_mcp` 369-390, `forward_mcp` 393-439)
| # | Where | Condition | Status / event | Kind | Test | Mutant |
|---|---|---|---|---|---|---|
|9.1|B:497 (`check_local_request`, = 8.1-8.9)|Local boundary|as 8.1-8.9|S|tm::test_refuses_locally_and_sends_nothing; tm::test_refuses_other_local_requests_and_sends_nothing; tm::test_an_ended_session_is_refused_at_the_door_and_again_before_signing; tp|as 8.x|
|9.2|B:371-375|Media or encoding wrong|415|A|tm::test_refuses_locally…; tm::test_refuses_other…|NONE|
|9.3|B:376-377|Any query|400 `invalid_query`|S|tm::test_refuses_other…|NONE|
|9.4|B:379-382|MCP header twice, empty, longer than 1024, or a non-printing character|400 `local_boundary_rejected`|S|tm::test_refuses_locally…; tm::test_refuses_other…; tp::test_p_relay_1_and_2_*|NONE (the M-RELAY-1 mutants change what is passed, not the refusal)|
|9.5|B:386-388|Body over 1 MiB|413|A|tm::test_refuses_other…|NONE|
|9.6|B:504-507|Body not read within 15 s|400 `local_body_timeout`|A|tm::test_a_body_that_does_not_arrive_is_given_up_on|NONE|
|9.7|B:397|Per-attempt check|401|S|tm::test_an_ended_session_is_refused_at_the_door_and_again_before_signing; tm::test_a_session_that_ends_between_the_challenge_and_the_retry_sends_no_second_proof; tp::test_p_relay_1_nothing_is_sent_once_the_session_is_inactive_or_expired; tw::test_a_request_that_waited_its_turn…|V-RELAY-b|
|9.8|B:402 (`sign`)|Signer raises|503 `signer_unavailable`|S|tm::test_a_failed_signer_is_reported_as_a_failed_request[/mcp]; tw::test_a_signer_that_fails_after_a_wait_ends_the_session[mcp]|NONE|
|9.9|B:266|Session ended during the proof wait|401|S|tw::test_a_session_that_ends_during_the_wait_sends_nothing[mcp]|V-RELAY-b2|
|9.10|B:416-423|Bad nonce|502 `invalid_mcp_gateway_nonce`|S|tm::test_gateway_replies (short nonce)|NONE|
|9.11|B:426-427|401 or 403 from the gateway, including a second or malformed challenge|502 `mcp_gateway_refused_credential` (no challenge passed on)|S|tm::test_gateway_replies; tp::test_p_relay_1_and_2_only_401_and_403_become_the_brokers_502; tp::test_p_relay_1_and_2_relay_carries_only_named_parts_both_ways|M-RELAY-2b, V-RELAY-c|
|9.12|B:429-431|Reply over 1 MiB|502 `invalid_mcp_gateway_response`|A|tm::test_gateway_replies|NONE|
|9.13|B:433-436|Body that is not JSON media, or not identity encoding|502 same|A|tm::test_gateway_replies; tp|NONE|
|9.14|B:509, 514-515|35 s deadline (includes the lock wait), or `httpx` timeout|504 `mcp_gateway_timeout`|A|tm::test_the_deadline_bounds_a_slow_gateway; tm::test_mcp_requests_wait_for_the_session_lock; tm::test_gateway_replies (ReadTimeout)|NONE|
|9.15|B:516-518|HTTPError or OSError|502 `mcp_gateway_failed`|A|tm::test_gateway_replies (ConnectError); tm::test_a_broken_connection_to_a_gateway_is_a_named_refusal|NONE|
|9.16|B:512-513, 523-525|Caller leaves|400 `client_disconnected`; not sent, or abandoned|A|tw::test_a_request_whose_caller_leaves_during_the_wait_for_a_proof_is_not_sent[mcp]; tw::test_a_tool_call_whose_caller_leaves_while_it_waits_its_turn_is_not_sent_and_the_session_goes_on; tw::test_a_tool_call_whose_caller_leaves_after_it_was_sent_is_given_up_at_once; tw::test_a_tool_call_whose_caller_leaves_before_the_gateway_answers_at_all_is_given_up_at_once; tm::test_a_tool_call_whose_caller_disconnects_is_remembered|V-LEFT-a, b, c, d, e|
|9.17|B:526-529|Unplanned error|`mcp_request_failed`, re-raised|A|tm::test_an_unexpected_error_is_logged_once_and_passed_on[/mcp]|NONE|
|9.18|B:442-454, 493-502, 530-533|A tool call that did not succeed marks the session (drives 7.8)|—|A|tm::test_the_session_remembers_a_tool_call_that_did_not_succeed; tm::test_a_tool_call_the_broker_refuses_is_remembered_only_from_the_session_holder; to::test_a_refused_tool_call_*; tp::test_p_toolok_1_*|M-TOOLOK-1a, b, c, V-TOOLOK-a (none on the "only the session holder" rule)|

### 10. Renewal and the session's end (`keep_alive` B:670-716, `renewal_failure` 656-667, `launch` 830-838, 905-907)
| # | Where | Condition | Seen | Kind | Test | Mutant |
|---|---|---|---|---|---|---|
|10.1|B:688-692|Renewal raises SignerFailed (`Signing` wrapper B:139-143)|`session_renewal_signer_failed`, session ends, closing line "signing helper failed", **exit 0**|S|tr::test_a_signer_that_fails_ends_the_session_at_once; tr::test_a_signer_that_fails_during_a_renewal_is_named_wherever_it_fails; tr::test_the_closing_line_and_the_log_say_why_the_session_ended[signer]|NONE|
|10.2|B:660-664, 693-695|5xx, LoginUnavailable, HTTPError, OSError, TimeoutError, Failure ≥ 500|`session_renewal_unavailable`; retried every 15 s|A|tr::test_a_service_that_cannot_be_reached_is_tried_again_every_15_seconds; tr::test_a_service_that_stays_away_is_tried_until_the_tokens_end_and_no_longer; tr::test_a_server_error_from_the_authorization_server_is_tried_again; tr::test_keycloaks_answer_to_a_refresh_decides_whether_it_is_tried_again[503]|NONE|
|10.3|B:667, 693-695|4xx, LoginError, ValueError, jwt errors, Failure < 500, anything else|`session_renewal_refused`; not retried; runs to the token's end, then the closing line, exit 0|S|tr::test_a_refusal_is_not_tried_again_and_the_tokens_are_used_to_their_end; tr::test_keycloaks_answer_to_a_refresh_decides_whether_it_is_tried_again[400]; tr::test_renewed_tokens_that_fail_a_check_are_a_refusal|NONE|
|10.4|B:684-685|Renewal still running when the tokens end|counts as unreachable|A|tr::test_a_renewal_that_outlasts_the_tokens_is_given_up|NONE|
|10.5|B:698-702|Tokens arrive after the old ones expired|not used; "expired"|S|tr::test_tokens_that_arrive_after_the_old_ones_expired_are_not_put_in_place; tr::test_a_computer_that_slept_past_the_tokens_end_has_ended_its_session|NONE|
|10.6|B:679-680, 697, 703-705|Hour reached; tokens cut to it|"hour"|S|tr::test_tokens_are_renewed_with_two_minutes_left_until_the_hour_is_up; tr::test_tokens_that_would_outlast_the_hour_are_cut_to_it|NONE|
|10.7|B:678, 833-838, 905-907|Tokens expire|`session_ended`, closing line, exit 0|A|ti::test_the_session_ends_when_the_token_does_and_the_terminal_is_put_back; tr::test_the_closing_line_and_the_log_say_why_the_session_ended|NONE|
|10.8|B:713-715|A request found the signer failed|ends with reason "signer"|A|tr::test_a_signer_that_fails_on_a_request_ends_the_session_with_that_reason|NONE|

### 11. Stopping Claude Code and cleaning up (B:864-908, `run` 967-978, `main` 1028-1032)
| # | Where | Condition | Seen | Kind | Test | Mutant |
|---|---|---|---|---|---|---|
|11.1|B:941, 1021-1023|SIGTERM to the broker|`session_cancelled`, 130|A|launch level only (ti::test_a_broker_stopped_from_outside_stops_claude_code_and_puts_the_terminal_back; tb::test_child_exit_or_cancellation_releases_listener[cancel]); `main` 130: NONE|NONE|
|11.2|B:878-884|`killpg` or `kill` raises something other than ProcessLookupError|propagates from `finally`; `session_failed`|A|NONE (unclear whether it can happen)|NONE|
|11.3|B:889-893|Claude Code ignores SIGTERM for 2 s|SIGKILL|A|ti::test_a_second_stop_while_claude_code_is_slow_to_leave_still_cleans_up|NONE|
|11.4|B:881|An interactive Claude Code that has already exited is not signalled (its pid may have been reused)|—|S|ti::test_a_claude_code_that_has_left_is_not_signalled|NONE|
|11.5|B:902|`tcsetattr` fails (`termios.error`)|traceback|A|NONE|NONE|
|11.6|B:908|Server does not stop within 5 s, or the server task raised|raised from `finally`, which **replaces the session's return value**; `session_failed`|A|NONE|NONE|
|11.7|B:741 (exit of the `with`)|Temporary folder cannot be removed|`session_failed`|A|NONE|NONE|

### 12. Windows-specific paths
| # | Where | Condition | Kind | Test | Mutant |
|---|---|---|---|---|---|
|12.1|BW `Job.__init__` 87-97|Job cannot be created or configured (WinError, `session_failed`)|A|NONE|NONE (W-BROKER-8 changes the flag value)|
|12.2|BW `Job.add` 99-119|Claude Code cannot be put in the job or let run; it is ended (OSError)|S|failure branch: NONE. Property only: twin::test_claude_code_does_not_run_before_it_is_in_the_job, twin::test_nothing_claude_code_started_outlives_the_session_and_its_folder_is_removed|W-BROKER-2, W-BROKER-7|
|12.3|BW `Job.end`/`running` 121-133|QueryInformation fails during clean-up|A|NONE|NONE|
|12.4|BW `StopRequests` 149-164; B:939|Ctrl-Break or window closed: cancelled, 130. Handler install failure: `session_failed`|A|twin::test_ctrl_break_ends_the_broker_with_130_and_leaves_nothing_behind (its own driver, not `main`); twin::test_a_request_the_handler_does_not_know_is_left_to_windows. Install failure: NONE|W-BROKER-6|
|12.5|B:745-746; WP 278-288|Private session and config folders (CreateDirectoryW failure: OSError)|S|twin::test_the_session_folder_is_private_to_the_user_while_claude_code_runs (property; failure: NONE)|W-BROKER-3|
|12.6|B:599-602; WP 291-307|Private config file; refused over an existing file|S|tm::test_claude_code_is_given_a_private_configuration_file_and_no_token (on Windows); oauth-as:wp::test_a_private_file_is_never_made_over_something_that_is_there|W-BROKER-4|
|12.7|B:738, 900; BW 195-210|Console mode put back (GetConsoleMode failures silently ignored)|A|twin::test_after_an_interactive_session_is_stopped_the_console_is_as_it_was|W-BROKER-5|
|12.8|BW `report_pipe` 178-190|Reader thread errors swallowed, ends as EOF, then 7.6|A|NONE|NONE|
|12.9|HS `close` 132-139|2 s grace so the helper can delete its key before being stopped|S|ts::test_closing_lets_the_helper_end_by_itself|W-SIGNER-3|

Also: 16 entries in `mutants-tpm.toml` (W-TPM-1 to 16) change `components/broker/native/TpmSigner.cs`. They are proven only by th tests on the owner's TPM laptop.

---

### (a) Security checks with no test
2.4, 2.5, 2.6, 2.9, 2.11 (Mac folder open, folder owner/mode, key-file `O_NOFOLLOW`, key size, RSA ≥ 2048), plus the Mac half of 2.1 (folder symlink). Also 3.4 (helper public key shape), 3.10 (proof length or type), 4.3 (Keycloak JWKS refusals; unclear), 4.12 and 4.13 (all of `exchange_token`'s checks on the issued token; `verified` re-checks some of them later), 6.4 (session expired before launch), 8.15 (`invalid_body`, a credential in the body), 8.25 (model retry-attempt check), and 12.2 (the job-add failure branch). Partly untested: 3.9 (a different id or extra member) and 5.5 (model `jkt` at start; tested only through renewal).

### (b) Security checks with a test but no mutant
2.3, 2.7, 3.9, 4.2, 4.7, 5.5, 5.6, 5.9, 8.2, 8.12, 8.24, 8.26 (the `session.active = False` in `sign`), 8.29, 9.3, 9.4, 9.8, 9.10, 10.1, 10.3, 10.5, 10.6, 11.4.

Mutants exist only for Windows on 3.8 and 7.1; their Mac code paths (selector buffer limit, `O_EXCL|O_NOFOLLOW`) have none. 5.2, 5.4 and 8.5-8.7 have mutants only in the gateway suite; no broker test is proven able to fail.

### (c) Availability failures with no test, most likely first
1. 8.33: the 60 s deadline covers the lock wait and the entire streamed reply. A long Bedrock answer (the profile allows 10,000 output tokens), or a slow MCP call holding the lock, cuts the reply off.
2. 4.5, 4.6: browser not opened, or the sign-in times out.
3. 5.7, 5.1, 4.1, 4.10: gateway `/health` down, or a CA wrong or expired (lab certificates last 7 days).
4. 4.11 (exchange refused or the server down; partial test only), and 5.3 (`trust_unavailable` at start).
5. 1.4: Claude Code not on PATH.
6. 3.1, 3.2, and 3.3 on a Mac: helper missing, or failing at start, for example with the screen locked.
7. 8.30 (partial): the gateway's 429, 403 or 413 all become 502 `invalid_gateway_response`.
8. 2.2, 2.10: key folder missing, or the key unreadable.
9. 7.4: a fixed prompt overruns its expiry plus 60 s. 7.5 in non-MCP mode: Claude Code's non-zero exit.
10. 8.10 (body timeout), 8.22 and 8.35 (caller leaves during the body read or the write).
11. 1.5 and 11.1 (130 at `main` level), 11.6 (server stop within 5 s), 11.2, 11.5, 11.7.
12. 6.1, 6.2, 6.3, 6.5, 7.2, 7.3.
13. 8.11, 8.31, 8.32, 8.36, 1.1, 1.2, 1.6, 12.1, 12.3, 12.4 (handler install), 12.8.

### (d) Where the only outcome is `session_failed` and exit 1
The exception's message is never printed. The only clue is the last broker event logged. In order:
- **No event at all** (these fail before `*_signer_selected`, B:1015): 3.1, 3.2, 3.3, 3.4. The helper's own stderr goes to DEVNULL (HS:35), so "Windows has no TPM" and "Mac screen locked" both look like this.
- **After `software_signer_selected` or `hardware_signer_selected`, before `login_succeeded`:** 1.4, and every row of stage 2 (2.1-2.11). Also 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.8 and 3.12. For 4.8 and 3.12, the browser tab says "Login failed. You can close this tab." (LG:94); the terminal says nothing.
- **After `login_succeeded`, before `exchange_verified`:** 4.10-4.13, a hardware signing failure during the exchange, and 5.1-5.8. A refused exchange, a wrong-key token, an unreachable authorization server and a gateway that is down all look identical. One exception: 4.9 prints its "docker compose down" line first.
- **After `exchange_verified`:** 6.1-6.5, 7.1-7.4, 11.2, 11.6, 11.7, 12.1, 12.2. In interactive mode "This session ends at …" may already have been printed. The log lines are held until the end (B:636-653). For 6.3, uvicorn may log its own error.
- **Before verification (Windows):** 12.4 handler install failure (B:939).

Not `session_failed` at all: 1.6 and 11.5 give a raw traceback.

### Counts
- Total failure points: **143**. Per stage: 6, 11, 12, 13, 9, 5, 9, 36, 18, 8, 7, 9.
- Security checks: **60**.
- Tested (the condition is set up and the outcome asserted, in any suite; mostly the broker suite): **89** in all, of which **46** are security checks.
- With a mutant entry that removes or weakens the check: **35**. Of these, 7 are proven only in the gateway or oauth-as suites (5.2, 5.4, 8.5, 8.6, 8.7, 8.14, 4.8), and 6 only on Windows (2.1, 3.7, 3.8, 7.1, and the 12.x rows).
- "Unclear" rows: 4.3, 4.11, 8.24 and 8.25 (lines 282 and 288 mask each other), and 11.2.

### Risky or surprising
- **A hardware helper that fails mid-session is reported as `session_cancelled`, exit 130.** `request()` closes the helper on every error (HS:95-98). `supervise_signer` then cancels the run within 0.1 s (B:911-914), and `main` reports it like Ctrl-C (B:1021-1023). In interactive mode the "signing helper failed" closing line is then probably never printed; it is a race, unclear. No test covers this, because the tests use software keys without a `process`.
- If the helper fails the `addresses` request for any reason, including a 5 s timeout, the person is told to rebuild it (HS:57-61, B:1008-1014).
- The broker cannot tell its own client key refused from Keycloak or the gateways being down: all of these are a silent exit 1.
- In interactive mode a refused renewal or a signer failure still exits 0 (B:838).
- B:908 runs in `finally`, so a slow server stop turns a completed session into `session_failed`.
- On the model path every non-200 from the gateway becomes 502, including 429. Claude Code never sees a rate limit as one (GW:376-379).
- When the broker's reply exceeds 1 MiB, its log says `mock_response_too_large` (GW:239).
- `main`'s list of caught exceptions omits RuntimeError, RecursionError, `termios.error` and `webbrowser.Error` (B:1024-1025).
- HS:71-72 raises without closing the helper, unlike every other helper failure.
- During the first sign-in, a signer failure is turned into "Login denied" (LG:89-92), so SignerFailed is lost there.
- `exchange_token`'s checks on the issued token (LI:83-94) have no negative test in any suite I found.

