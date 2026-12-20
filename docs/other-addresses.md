# Run the lab on other addresses

The [quickstart](quickstart.md) runs every service on `127.0.0.1` and a fixed port.
This page runs a second lab whose four HTTPS services are named `localhost` and
whose six ports are all different, next to the first one or without it.
[The lab's addresses](concepts/addresses.md) explains what an address is used for
and what the file may contain.

It ends with Claude Code calling a tool through the MCP gateway, as
[MCP mode](../components/gateway/README-mcp.md) does. You need what the quickstart
needs, `uv sync` done, and these ports free on `127.0.0.1`: 9080, 9081, 9082, 9083,
9765, 9767 and 8766.

## 1. Create the lab

From the repository root. The block writes the addresses file, makes a certificate
for `localhost` for each of the four services, and creates the keys, policies and
credentials of the quickstart and of MCP mode. Everything goes into a folder named
`other` inside `~/secure-claude-lab`; nothing is written inside the repository.

```sh
(
  set -eu
  repo="$PWD"
  lab_home="${LAB_HOME:-$HOME/secure-claude-lab}/other"
  mkdir -p -m 700 "$lab_home"
  addresses="$lab_home/addresses.json"
  printf '%s\n' '{' \
    '  "keycloak": "https://localhost:9080/realms/claude-security-lab",' \
    '  "authorization_server": "https://localhost:9081",' \
    '  "gateway": "https://localhost:9082",' \
    '  "mcp_gateway": "https://localhost:9083",' \
    '  "mock_model": "http://127.0.0.1:9765",' \
    '  "mock_tools": "http://127.0.0.1:9767"' \
    '}' > "$addresses"
  kc_work="$(mktemp -d "$lab_home/keycloak-tls.XXXXXX")"
  as_work="$(mktemp -d "$lab_home/as.XXXXXX")"
  gateway_work="$(mktemp -d "$lab_home/gateway.XXXXXX")"
  mcp_work="$(mktemp -d "$lab_home/mcp.XXXXXX")"

  sh components/oauth-lab/make-lab-tls.sh "$kc_work/tls" localhost
  sh components/oauth-lab/make-lab-tls.sh "$as_work/tls" localhost
  sh components/oauth-lab/make-lab-tls.sh "$gateway_work/tls" localhost
  sh components/oauth-lab/make-lab-tls.sh "$mcp_work/tls" localhost

  cd components/oauth-as
  uv run python app.py init-keys "$as_work/keys"
  uv run python lab_exchange.py init-client "$as_work/exchanger" "$as_work/keys"
  uv run python - --addresses "$addresses" "$as_work/exchange-policy.json" \
    9ae7b8d8-cb6a-49f3-924c-2d73c8bd5b95 synthetic-gateway-subject-01 \
    4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70 synthetic-gateway-subject-02 <<'PY'
import json
import sys
from pathlib import Path
from foundation import EXCHANGE_CANDIDATE

subjects = dict(zip(sys.argv[4::2], sys.argv[5::2]))
Path(sys.argv[3]).write_text(json.dumps({
    "exchange_enabled": True,
    "issuance_enabled": True,
    "candidate": EXCHANGE_CANDIDATE,
    "subjects": subjects,
    "mcp_subjects": list(subjects),
}))
PY

  umask 077
  mkdir -m 700 "$gateway_work/dpop" "$mcp_work/dpop"
  uv run python -c 'import secrets; print(secrets.token_urlsafe(32))' > "$gateway_work/mock.token"
  uv run python -c 'import secrets; print(secrets.token_urlsafe(32))' > "$mcp_work/upstream.token"
  uv run python -c 'import secrets,sys; sys.stdout.buffer.write(secrets.token_bytes(32))' \
    > "$as_work/keys/dpop-nonce.key"
  uv run python -c 'import secrets,sys; sys.stdout.buffer.write(secrets.token_bytes(32))' \
    > "$gateway_work/dpop/nonce.key"
  uv run python -c 'import secrets,sys; sys.stdout.buffer.write(secrets.token_bytes(32))' \
    > "$mcp_work/dpop/nonce.key"
  printf '{"servers": {"mock": ["lab_echo", "lab_add"]}, "tools": {"synthetic-gateway-subject-01": ["lab_echo"], "synthetic-gateway-subject-02": ["lab_echo", "lab_add"]}}' \
    > "$mcp_work/tool-policy.json"

  printf 'export repo=%q\nexport addresses=%q\nexport LAB_TLS_DIR=%q\nexport as_work=%q\nexport gateway_work=%q\nexport mcp_work=%q\n' \
    "$repo" "$addresses" "$kc_work/tls" "$as_work" "$gateway_work" "$mcp_work" > "$lab_home/lab.env"
  echo "Lab created. Paths saved in $lab_home/lab.env"
)
```

Every terminal from here on starts by loading those paths:

```sh
. "${LAB_HOME:-$HOME/secure-claude-lab}/other/lab.env"
```

## 2. Start Keycloak

Keycloak takes its address from two environment variables: the host and the port of
the file's `keycloak` entry. The `-p` name keeps this Keycloak apart from the
quickstart's, so both can run.

```sh
cd "$repo/components/oauth-lab"
LAB_KEYCLOAK_HOST=localhost LAB_KEYCLOAK_PORT=9080 docker compose -p secure-claude-lab-other up -d
curl --fail --silent --retry 40 --retry-delay 3 --retry-all-errors --max-time 5 \
  --cacert "$LAB_TLS_DIR/ca.pem" --output /dev/null \
  https://localhost:9080/realms/claude-security-lab/.well-known/openid-configuration \
  && echo "Keycloak is ready"
```

## 3. Start the five services

Each runs in the foreground, so use five terminals and load the paths in each. The
commands are the quickstart's and MCP mode's with `--addresses "$addresses"` added.
The mock model is the exception: it is given its port directly.

**Mock model**

```sh
cd "$repo/components/gateway"
MOCK_LLM_TOKEN="$(cat "$gateway_work/mock.token")" \
  uv run python -m uvicorn app.main:app --app-dir ../mock-llm \
  --host 127.0.0.1 --port 9765 --no-access-log
```

**Authorization server**

```sh
cd "$repo/components/oauth-as"
uv run python app.py serve \
  --addresses "$addresses" \
  --key-dir "$as_work/keys" \
  --upstream-ca "$LAB_TLS_DIR/ca.pem" \
  --tls-cert "$as_work/tls/server.pem" \
  --tls-key "$as_work/tls/server.key" \
  --exchange-policy "$as_work/exchange-policy.json" \
  --dpop-nonce-key "$as_work/keys/dpop-nonce.key"
```

**Model gateway**

```sh
cd "$repo/components/gateway"
GATEWAY_MOCK_TOKEN="$(cat "$gateway_work/mock.token")" \
  uv run python gateway.py \
  --addresses "$addresses" \
  --as-ca "$as_work/tls/ca.pem" \
  --tls-cert "$gateway_work/tls/server.pem" \
  --tls-key "$gateway_work/tls/server.key" \
  --dpop-nonce-key "$gateway_work/dpop/nonce.key" \
  --dpop-replay-dir "$gateway_work/dpop"
```

**Mock tool server**

```sh
cd "$repo/components/mock-mcp"
MOCK_MCP_TOKEN="$(cat "$mcp_work/upstream.token")" uv run python mock_mcp.py --addresses "$addresses"
```

**MCP gateway**

```sh
cd "$repo/components/gateway"
MCP_GATEWAY_UPSTREAM_TOKEN="$(cat "$mcp_work/upstream.token")" \
  uv run python mcp_gateway.py \
  --addresses "$addresses" \
  --as-ca "$as_work/tls/ca.pem" \
  --tls-cert "$mcp_work/tls/server.pem" \
  --tls-key "$mcp_work/tls/server.key" \
  --dpop-nonce-key "$mcp_work/dpop/nonce.key" \
  --dpop-replay-dir "$mcp_work/dpop" \
  --tool-policy "$mcp_work/tool-policy.json"
```

## 4. Check that everything is up

In another terminal with the paths loaded:

```sh
curl --fail --silent http://127.0.0.1:9765/health && echo
curl --fail --silent --cacert "$as_work/tls/ca.pem" \
  https://localhost:9081/.well-known/oauth-authorization-server && echo
curl --fail --silent --cacert "$gateway_work/tls/ca.pem" https://localhost:9082/health && echo
curl --fail --silent --cacert "$mcp_work/tls/ca.pem" \
  https://localhost:9083/.well-known/oauth-protected-resource/mcp && echo
```

The authorization server's metadata begins with `"issuer":"https://localhost:9081"`,
and the MCP gateway's with `"resource":"https://localhost:9083/mcp"`: the values
that go into tokens are the file's.

## 5. Run Claude Code through the broker

```sh
cd "$repo/components/broker"
uv run python broker.py "$as_work/exchanger" \
  --addresses "$addresses" \
  --keycloak-ca "$LAB_TLS_DIR/ca.pem" \
  --as-ca "$as_work/tls/ca.pem" \
  --gateway-ca "$gateway_work/tls/ca.pem" \
  --mcp-gateway-ca "$mcp_work/tls/ca.pem"
```

The browser opens Keycloak's sign-in page at `https://localhost:9080`. It warns
about the certificate, as in the quickstart. Sign in as `synthetic-employee` with
the password `synthetic-local-only`. The run ends with:

```text
MCP tools: mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

## With the Secure Enclave signer

The [signer](../components/broker/native/README.md) signs only for addresses that
are compiled into it, so build one for this file:

```sh
cd "$repo/components/broker"
mkdir -p .env.native
uv run python native/build_signer.py --addresses "$addresses" -o .env.native/secure-signer-other
```

Then run the broker command of step 5 with one more option:

```sh
--secure-signer "$PWD/.env.native/secure-signer-other"
```

A signer built for other addresses is refused before the sign-in, with a line that
names this build command.

## What a wrong file looks like

Every program checks the file as it starts and stops with one line that names the
entry, for example:

```text
addresses: mock_tools: a mock must be on 127.0.0.1; only its port can change
```

A program started without the option starts normally, on the quickstart's
addresses. Here nothing else is there, so a broker without the option stops and
says that Keycloak gave no answer, and a service without it is never reached. Next to a running
quickstart lab it would talk to that lab instead. Give every program the same file.

## Stop

Press Ctrl-C in each service's terminal, then stop Keycloak:

```sh
cd "$repo/components/oauth-lab"
docker compose -p secure-claude-lab-other down
```
