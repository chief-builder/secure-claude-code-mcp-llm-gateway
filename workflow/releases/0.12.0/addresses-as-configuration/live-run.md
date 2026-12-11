# Live lab run: addresses-as-configuration

Run on 2026-12-11 on the owner's Mac, from a fresh clone of the task branch under
the home folder and a fresh lab folder (`LAB_HOME`), with the installed Claude
Code, the mock model and the mock tool server. Every command was taken from the
documents' shell blocks; the set-up blocks were pasted into an interactive shell.
The owner signed in to Keycloak both times as `synthetic-employee`.

## Run 1: a lab on `localhost` and six other ports

From [docs/other-addresses.md](../../../../docs/other-addresses.md): the addresses
file with `https://localhost:9080` to `9083` and `http://127.0.0.1:9765` and
`9767`, certificates for `localhost`, Keycloak started with `LAB_KEYCLOAK_HOST`
and `LAB_KEYCLOAK_PORT`, five services with `--addresses`.

- The page's health checks answered. The authorization server's metadata gave
  `"issuer":"https://localhost:9081"` and the MCP gateway's
  `"resource":"https://localhost:9083/mcp"`.
- All six listeners were on `127.0.0.1` (listed with `lsof`).
- The Secure Enclave helper was built with the page's command,
  `native/build_signer.py --addresses`, and the broker was started in MCP mode
  with it and the file. Its log has `hardware_signer_selected`, and the run ended:

  ```text
  MCP tools: mcp__lab__lab_echo
  MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
  ```

- The authorization server logged two `exchange_succeeded`, the LLM gateway two
  `invocation_succeeded`, and the MCP gateway `discovered`, `tools_listed` and
  `tool_called … subject=synthetic-gateway-subject-01 tool=lab_echo`.
- The same broker command with a helper built for today's addresses ended before
  any sign-in, exit 1, with the line "The Secure Enclave helper was not built for
  the addresses this broker was started with. Build it again: …" and
  `session_failed`.

## Run 2: today's addresses, no option, next to the first lab

While the first lab was still running, a second one was created from the
quickstart and the MCP page as they are: `127.0.0.1` on 8080 to 8083, 8765 and
8767, no `--addresses` anywhere. Both Keycloak containers ran side by side.

- The broker in MCP mode, with a helper built from the source as it is, ended with
  `MOCK_TOOL_OK` as above.
- The first lab's authorization server logged nothing during this run.

## Tests against the live parts

- The broker suite with `SECURE_SIGNER_TEST_BINARY` set, screen unlocked: 302
  passed, none skipped. This includes the rerun with the other addresses, which
  builds its own helper with `build_signer.py`, and the test that a helper built
  for other addresses signs for those and is refused here.
- The sign-in suite with `LAB_TLS_DIR` set and Keycloak on today's address: 166
  passed, none skipped.

## Not shown live

- A token or proof from one lab offered to the other by hand. The verifier did
  one such check on its own lab (a proof for the default gateway address was
  refused with 401 `invalid_dpop_proof`); the rest is in the offline tests.
- The live Keycloak tests against a Keycloak on another address: the rerun with
  the other addresses leaves them out.
- Anything on AWS. `deploy/aws` is unchanged and its rehearsal passed.
