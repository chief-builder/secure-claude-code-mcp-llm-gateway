#!/bin/bash
# Set up the lab's server side on one Amazon Linux 2023 host. Run once, as root,
# from the cloned repository, by the start-up script in template.yaml.
#
#   bash deploy/aws/host-setup.sh            everything
#   (CLIENT_PUBLIC_KEY and TUNNEL_PUBLIC_KEY must be set; both are public keys.
#   CLIENT_PUBLIC_KEY_2 and TUNNEL_PUBLIC_KEY_2 are a second Mac's: both or neither)
#   bash deploy/aws/host-setup.sh prepare    only the steps that need no AWS, no
#                                            Docker daemon and no systemd, for a
#                                            rehearsal in a container
#
# Rules this script keeps:
# - A private key is created by the user that will read it, in a folder only that
#   user can open, and is never moved or copied.
# - Nothing secret is printed. The start-up log is readable through the AWS console.
# - Every service listens on 127.0.0.1 only, with the same command as its README.
set -euo pipefail
umask 077

LAB=/opt/lab
REPO="$LAB/repo"
PUBLIC="$LAB/public"
PYTHON="$REPO/.venv/bin/python"
# No word, or the one word this script knows. Anything else is a mistake, and a
# mistaken word must not run the whole set-up.
case "$#:${1:-}" in
  0:) MODE=all ;;
  1:prepare) MODE=prepare ;;
  *) echo "Usage, as root: bash host-setup.sh [prepare]" >&2; exit 1 ;;
esac

# Pinned downloads, each checked against the checksum its publisher lists.
UV_VERSION=0.12.5
COMPOSE_VERSION=v5.8.1
case "$(uname -m)" in
  x86_64)
    UV_FILE=uv-x86_64-unknown-linux-gnu
    UV_SHA256=68a509da24b06b4223a1c0175fb5eb5bc79342b76cbeff0cfe51ac3f5b17b6b2
    COMPOSE_FILE=docker-compose-linux-x86_64
    COMPOSE_SHA256=cf2713394ca63900da5d00e0be12045634cea93a504e1ab2f2ae24eed7f2d359 ;;
  aarch64)
    UV_FILE=uv-aarch64-unknown-linux-gnu
    UV_SHA256=9bf43b4d1a07665bf64d4c4e710930b382321a785e0eb10aac07f46471f86a31
    COMPOSE_FILE=docker-compose-linux-aarch64
    COMPOSE_SHA256=e169103deb35aa6633a78eca0a2a0658275d573dd689a33c839c71badfa00cce ;;
  *) echo "Unsupported machine type" >&2; exit 1 ;;
esac

# The two synthetic users, as in docs/quickstart.md: each one's ID in Keycloak and
# the identity the gateways see for them.
KEYCLOAK_SUBJECT=9ae7b8d8-cb6a-49f3-924c-2d73c8bd5b95
GATEWAY_SUBJECT=synthetic-gateway-subject-01
KEYCLOAK_SUBJECT_2=4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70
GATEWAY_SUBJECT_2=synthetic-gateway-subject-02

# One user per service. Keycloak runs in a container and is handled separately.
SERVICES="as gateway mcp model tools"

say() { echo "host-setup: $*"; }

# Run a command as a service's user, in a folder of the repository.
as_user() {
  local user="lab-$1" folder="$2"
  shift 2
  # shellcheck disable=SC2016  # the inner shell expands these, on purpose
  runuser -u "$user" -- env -i HOME="$LAB/${user#lab-}" PATH=/usr/bin:/bin \
    PYTHONDONTWRITEBYTECODE=1 sh -c 'cd "$1" && shift && umask 077 && exec "$@"' sh "$folder" "$@"
}

fetch_checked() {
  local url="$1" sha="$2" target="$3"
  curl --fail --silent --show-error --location --max-time 120 --output "$target" "$url"
  echo "$sha  $target" | sha256sum --check --quiet
}

install_software() {
  say "installing packages"
  dnf install -y -q docker git openssl tar gzip shadow-utils util-linux iptables-nft openssh-server
  local work
  work="$(mktemp -d)"
  fetch_checked "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$UV_FILE.tar.gz" \
    "$UV_SHA256" "$work/uv.tar.gz"
  tar -xzf "$work/uv.tar.gz" -C "$work"
  install -m 755 "$work/$UV_FILE/uv" /usr/local/bin/uv
  fetch_checked "https://github.com/docker/compose/releases/download/$COMPOSE_VERSION/$COMPOSE_FILE" \
    "$COMPOSE_SHA256" "$work/docker-compose"
  install -D -m 755 "$work/docker-compose" /usr/local/lib/docker/cli-plugins/docker-compose
  rm -rf "$work"

  say "installing the lab's Python environment from the lock file"
  # Python and the environment go where every service user can read them. They hold no secret.
  export UV_PYTHON_INSTALL_DIR="$LAB/python" UV_CACHE_DIR="$LAB/uv-cache"
  (cd "$REPO" && umask 022 && uv sync --locked --no-dev --python 3.12 --quiet)
  rm -rf "$LAB/uv-cache"
  chmod -R go+rX "$LAB/python" "$REPO"
  chmod 755 "$LAB"
}

# Two services of Amazon's image that the lab does not use. Each is a way in from
# the AWS side: EC2 Instance Connect makes the SSH server ask a program for extra
# keys, and the Systems Manager agent takes commands from AWS as root. Removed, not
# switched off, so that no setting can bring them back.
remove_unused_services() {
  say "removing EC2 Instance Connect and the Systems Manager agent"
  local package
  for package in ec2-instance-connect-selinux ec2-instance-connect amazon-ssm-agent; do
    if rpm -q "$package" > /dev/null 2>&1; then
      # Only what is named: without the option, dnf also takes packages that came
      # in as someone's dependency and now look unused, which may be ones the lab needs.
      dnf remove -y -q --noautoremove "$package" > /dev/null
    fi
  done
  for package in ec2-instance-connect amazon-ssm-agent; do
    if rpm -q "$package" > /dev/null 2>&1; then
      echo "$package is still installed" >&2
      exit 1
    fi
  done
  # Removing the package does not always stop the agent that is already running.
  local agent='(^|/)(amazon-ssm-agent|ssm-agent-worker)( |$)'
  pkill -f "$agent" || true
  sleep 2
  pkill -KILL -f "$agent" || true
  sleep 1
  if pgrep -f "$agent" > /dev/null; then
    echo "The Systems Manager agent is still running" >&2
    exit 1
  fi
}

create_users() {
  say "creating one user per service"
  local name
  for name in $SERVICES; do
    useradd --system --home-dir "$LAB/$name" --create-home --shell /sbin/nologin "lab-$name"
    chmod 700 "$LAB/$name"
  done
  install -d -m 755 "$PUBLIC"
  # Serves the public folder to the Mac through the tunnel. It owns nothing.
  useradd --system --no-create-home --home-dir "$PUBLIC" --shell /sbin/nologin lab-public
}

# The Mac's way in: a user that can forward the lab's loopback ports and do nothing
# else. The limits are set twice, on the key and in the SSH server's settings, so
# that one mistake in either does not open a shell or a way to other ports.
TUNNEL_PORTS="8080 8081 8082 8083 8090"

create_tunnel_user() {
  say "creating the tunnel-only user"
  useradd --system --home-dir "$LAB/tunnel" --create-home --shell /sbin/nologin lab-tunnel
  chmod 700 "$LAB/tunnel"
  # On the key: no terminal, no agent, no command but one that does nothing, local
  # forwards to the listed ports only, and listening allowed only on a port this
  # user cannot take, which is how a key says "no forwarding back".
  local port options='restrict,port-forwarding,command="/sbin/nologin",permitlisten="127.0.0.1:1"' allowed=""
  for port in $TUNNEL_PORTS; do
    options="$options,permitopen=\"127.0.0.1:$port\""
    allowed="$allowed 127.0.0.1:$port"
  done
  install -d -m 755 /etc/ssh/sshd_config.d
  cat > /etc/ssh/sshd_config.d/60-lab-tunnel.conf <<CONF
# Written by deploy/aws/host-setup.sh. The tunnel user may forward to the lab's
# loopback ports and nothing else.
Match User lab-tunnel
    AuthenticationMethods publickey
    AllowTcpForwarding local
    PermitOpen$allowed
    PermitListen none
    PermitTTY no
    PermitTunnel no
    X11Forwarding no
    AllowAgentForwarding no
    AllowStreamLocalForwarding no
    ForceCommand /sbin/nologin
CONF
  chmod 644 /etc/ssh/sshd_config.d/60-lab-tunnel.conf
  # A mistake here could stop the SSH server from starting. Check before it is used.
  sshd -t
  # And check that the server really applies these to the user: a settings file it
  # does not read, or one that an earlier file overrides, would pass the check above.
  local effective wanted
  effective="$(sshd -T -C user=lab-tunnel,host=localhost,addr=127.0.0.1)"
  for wanted in "allowtcpforwarding local" "permitopen$allowed" "permitlisten none" "permittty no" \
      "allowstreamlocalforwarding no" "allowagentforwarding no" "forcecommand /sbin/nologin" \
      "authorizedkeyscommand none"; do
    if ! printf '%s\n' "$effective" | grep -qx "$wanted"; then
      echo "The SSH server would not apply '$wanted' to the tunnel user" >&2
      exit 1
    fi
  done
  # Nor may it ask a program for keys for anyone else: the administrator's account
  # must accept the key it was given, or none.
  # Read whole before it is searched: a search that stops at the first match can
  # end the command that feeds it, and the script would take that for a failure.
  local for_admin
  for_admin="$(sshd -T -C "user=$(id -nu 1000),host=localhost,addr=127.0.0.1")"
  if ! printf '%s\n' "$for_admin" | grep -qx "authorizedkeyscommand none"; then
    echo "The SSH server would still ask a program for keys" >&2
    exit 1
  fi
  # The server takes up the settings before the key exists, so the key never works
  # under the server's old settings. In a rehearsal there is no running server.
  if [ "$MODE" != prepare ]; then
    systemctl reload sshd
  fi
  install -d -m 700 -o lab-tunnel -g lab-tunnel "$LAB/tunnel/.ssh"
  install -m 600 -o lab-tunnel -g lab-tunnel /dev/null "$LAB/tunnel/.ssh/authorized_keys"
  # One line per Mac, each with every limit: a key without them would be held by
  # the server's settings alone.
  local key
  # shellcheck disable=SC2153  # set by the caller, checked at the bottom of this file
  for key in "$TUNNEL_PUBLIC_KEY" "$TUNNEL_PUBLIC_KEY_2"; do
    if [ -n "$key" ]; then
      printf '%s %s\n' "$options" "$key"
    fi
  done > "$LAB/tunnel/.ssh/authorized_keys"
}

random_secret() {
  "$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(32))'
}

# Write a secret into a file that only one user can read, without it reaching a log.
give_secret() {
  local name="$1" file="$2" variable="$3" value="$4"
  install -m 600 -o "lab-$name" -g "lab-$name" /dev/null "$LAB/$name/$file"
  printf '%s=%s\n' "$variable" "$value" > "$LAB/$name/$file"
}

create_keys_and_policies() {
  say "creating keys and certificates, each as the user that will read them"
  local name
  # Certificates for the three HTTPS services. make-lab-tls.sh deletes each CA's private key.
  for name in as gateway mcp; do
    as_user "$name" "$REPO" sh components/oauth-lab/make-lab-tls.sh "$LAB/$name/tls" 2>/dev/null
    install -m 644 "$LAB/$name/tls/ca.pem" "$PUBLIC/$name-ca.pem"
  done

  # Keycloak's container runs as numeric user 1000, which on this host is the
  # administrator account. That account can become root anyway, so it owns the
  # certificate the container must read.
  install -d -m 700 -o 1000 -g 1000 "$LAB/keycloak"
  # shellcheck disable=SC2016
  runuser -u "$(id -nu 1000)" -- sh -c 'umask 077 && sh "$1" "$2" 2>/dev/null' sh \
    "$REPO/components/oauth-lab/make-lab-tls.sh" "$LAB/keycloak/tls"
  install -m 644 "$LAB/keycloak/tls/ca.pem" "$PUBLIC/keycloak-ca.pem"

  # The authorization server: its signing key, each Mac's public client key, a
  # nonce key, and who may have which token.
  as_user as "$REPO/components/oauth-as" "$PYTHON" app.py init-keys "$LAB/as/keys"
  local given="$LAB/client-public-key.json"
  # shellcheck disable=SC2153  # set by the caller, checked at the bottom of this file
  printf '%s' "$CLIENT_PUBLIC_KEY" | base64 --decode > "$LAB/client-public-key.json"
  if [ -n "$CLIENT_PUBLIC_KEY_2" ]; then
    printf '%s' "$CLIENT_PUBLIC_KEY_2" | base64 --decode > "$LAB/client-public-key-2.json"
    given="$given $LAB/client-public-key-2.json"
  fi
  # shellcheck disable=SC2086  # one or two file names, on purpose
  "$PYTHON" - $given <<'PY'
import json
import sys

# Each file is a public key file and nothing else: one RSA key with only its public numbers.
keys = []
for path in sys.argv[1:]:
    found = json.load(open(path))["keys"]
    if len(found) != 1 or found[0].get("kty") != "RSA" or {"d", "p", "q", "dp", "dq", "qi"} & set(found[0]):
        raise SystemExit("A client key parameter is not one public RSA key")
    keys += found
# The authorization server tells the Macs' keys apart by their key ID.
if len({key.get("kid") for key in keys}) != len(keys) or len({key.get("n") for key in keys}) != len(keys):
    raise SystemExit("The two Macs' client keys are the same key, or have the same key ID")
# With one Mac the file stays exactly as it was given.
if len(keys) > 1:
    with open(sys.argv[1], "w") as merged:
        json.dump({"keys": keys}, merged)
PY
  install -m 600 -o lab-as -g lab-as "$LAB/client-public-key.json" "$LAB/as/keys/exchange-client-jwks.json"
  rm -f "$LAB/client-public-key.json" "$LAB/client-public-key-2.json"
  as_user as "$REPO/components/oauth-as" "$PYTHON" -c \
    'import secrets,sys; open(sys.argv[1], "xb").write(secrets.token_bytes(32))' "$LAB/as/keys/dpop-nonce.key"
  as_user as "$REPO/components/oauth-as" "$PYTHON" - "$LAB/as/exchange-policy.json" \
    "$KEYCLOAK_SUBJECT" "$GATEWAY_SUBJECT" "$KEYCLOAK_SUBJECT_2" "$GATEWAY_SUBJECT_2" <<'PY'
import json
import sys
from pathlib import Path

from foundation import EXCHANGE_CANDIDATE

Path(sys.argv[1]).write_text(json.dumps({
    "exchange_enabled": True,
    "issuance_enabled": True,
    "candidate": EXCHANGE_CANDIDATE,
    "subjects": dict(zip(sys.argv[2::2], sys.argv[3::2])),
    "mcp_subjects": sys.argv[2::2],
}))
PY

  # The two gateways: a nonce key and a folder for used proofs each.
  for name in gateway mcp; do
    as_user "$name" "$REPO" mkdir -m 700 "$LAB/$name/dpop"
    as_user "$name" "$REPO" "$PYTHON" -c \
      'import secrets,sys; open(sys.argv[1], "xb").write(secrets.token_bytes(32))' "$LAB/$name/dpop/nonce.key"
  done
  as_user mcp "$REPO" "$PYTHON" -c \
    'import json,sys; open(sys.argv[1], "x").write(json.dumps({"servers": {"mock": ["lab_echo", "lab_add"]}, "tools": {sys.argv[2]: ["lab_echo"], sys.argv[3]: ["lab_echo", "lab_add"]}}))' \
    "$LAB/mcp/tool-policy.json" "$GATEWAY_SUBJECT" "$GATEWAY_SUBJECT_2"

  # A shared secret between each gateway and the mock behind it. Root makes each
  # once and gives a copy to the two users that need it.
  local value
  value="$(random_secret)"
  give_secret gateway service.env GATEWAY_MOCK_TOKEN "$value"
  give_secret model service.env MOCK_LLM_TOKEN "$value"
  value="$(random_secret)"
  give_secret mcp service.env MCP_GATEWAY_UPSTREAM_TOKEN "$value"
  give_secret tools service.env MOCK_MCP_TOKEN "$value"
  unset value
}

# Only the model gateway's user, and root, may ask for the role's credentials. The
# rules live in a script of their own, so the same lines run now and at every boot:
# firewall rules made by hand do not survive a restart.
write_role_guard() {
  cat > "$LAB/role-guard.sh" <<'GUARD'
#!/bin/bash
# Keep the AWS role's credentials to the model gateway's user and root. Safe to run twice.
set -euo pipefail
METADATA=169.254.169.254
rule() { iptables -C "$@" 2>/dev/null || iptables -A "$@"; }
rule OUTPUT -d "$METADATA" -m owner --uid-owner 0 -j ACCEPT
rule OUTPUT -d "$METADATA" -m owner --uid-owner lab-gateway -j ACCEPT
rule OUTPUT -d "$METADATA" -j REJECT
# Containers are already kept out by the one-hop limit; this says so twice.
if iptables -L DOCKER-USER > /dev/null 2>&1; then
  iptables -C DOCKER-USER -d "$METADATA" -j REJECT 2>/dev/null || iptables -I DOCKER-USER -d "$METADATA" -j REJECT
fi
GUARD
  chmod 700 "$LAB/role-guard.sh"
  cat > /etc/systemd/system/lab-role-guard.service <<UNIT
[Unit]
Description=Secure Claude Code lab: keep the AWS role to the gateway, and power off after 3 hours
After=docker.service
Before=lab-as.service lab-gateway.service lab-mcp.service lab-model.service lab-tools.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/bash $LAB/role-guard.sh
ExecStart=/usr/sbin/shutdown -h +180

[Install]
WantedBy=multi-user.target
UNIT
}

restrict_role() {
  say "limiting who can ask for the AWS role's credentials"
  bash "$LAB/role-guard.sh"
  # Not started now: the rules are in place and the power-off is already scheduled.
  systemctl enable --quiet lab-role-guard
}

unit() {
  local name="$1" folder="$2"
  shift 2
  cat > "/etc/systemd/system/lab-$name.service" <<UNIT
[Unit]
Description=Secure Claude Code lab: $name
After=network-online.target docker.service

[Service]
User=lab-$name
WorkingDirectory=$folder
Environment=PYTHONDONTWRITEBYTECODE=1
EnvironmentFile=-$LAB/$name/service.env
ExecStart=$*
NoNewPrivileges=yes
PrivateTmp=yes
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT
}

# What to show when a service does not come up. The services log event names and
# request IDs only, and Keycloak logs no secret, so this is safe in the start-up log.
diagnose() {
  say "--- containers"
  docker ps --all --format '{{.Names}}: {{.Status}}' 2>&1 || true
  (cd "$REPO/components/oauth-lab" && LAB_TLS_DIR="$LAB/keycloak/tls" docker compose logs --no-color --tail 25 2>&1) || true
  say "--- service units"
  systemctl --no-pager --lines 0 status 'lab-*' 2>&1 | grep -E "lab-|Active:" || true
  journalctl --no-pager --lines 40 --unit 'lab-*' 2>&1 || true
  say "--- listening"
  ss -ltn 2>&1 || true
}

wait_for() {
  local what="$1"
  shift
  for _ in $(seq 1 100); do
    if "$@" > /dev/null 2>&1; then
      say "$what is up"
      return 0
    fi
    sleep 3
  done
  say "$what did not come up"
  diagnose
  return 1
}

fetch() { curl --fail --silent --max-time 5 "$@"; }

# One systemd unit per service, with the command its README gives.
write_units() {
  say "writing the service units"
  install -d -m 755 /etc/systemd/system
  local oauth="$REPO/components/oauth-as" gateway="$REPO/components/gateway"
  unit as "$oauth" "$PYTHON" app.py serve --key-dir "$LAB/as/keys" \
    --upstream-ca "$PUBLIC/keycloak-ca.pem" --tls-cert "$LAB/as/tls/server.pem" \
    --tls-key "$LAB/as/tls/server.key" --exchange-policy "$LAB/as/exchange-policy.json" \
    --dpop-nonce-key "$LAB/as/keys/dpop-nonce.key"
  unit model "$gateway" "$PYTHON" -m uvicorn app.main:app --app-dir ../mock-llm \
    --host 127.0.0.1 --port 8765 --no-access-log
  unit gateway "$gateway" "$PYTHON" gateway.py --as-ca "$PUBLIC/as-ca.pem" \
    --tls-cert "$LAB/gateway/tls/server.pem" --tls-key "$LAB/gateway/tls/server.key" \
    --dpop-nonce-key "$LAB/gateway/dpop/nonce.key" --dpop-replay-dir "$LAB/gateway/dpop"
  unit tools "$REPO/components/mock-mcp" "$PYTHON" mock_mcp.py
  unit mcp "$gateway" "$PYTHON" mcp_gateway.py --as-ca "$PUBLIC/as-ca.pem" \
    --tls-cert "$LAB/mcp/tls/server.pem" --tls-key "$LAB/mcp/tls/server.key" \
    --dpop-nonce-key "$LAB/mcp/dpop/nonce.key" --dpop-replay-dir "$LAB/mcp/dpop" \
    --tool-policy "$LAB/mcp/tool-policy.json"
  unit public "$PUBLIC" "$PYTHON" -m http.server 8090 --bind 127.0.0.1 --directory "$PUBLIC"
  write_role_guard
}

start_services() {
  say "starting Keycloak"
  systemctl enable --now --quiet docker
  restrict_role
  (cd "$REPO/components/oauth-lab" && LAB_TLS_DIR="$LAB/keycloak/tls" docker compose up --detach --quiet-pull)
  wait_for "Keycloak" fetch --cacert "$PUBLIC/keycloak-ca.pem" \
    https://127.0.0.1:8080/realms/claude-security-lab/.well-known/openid-configuration

  say "starting the six services"
  systemctl daemon-reload
  local name
  for name in as model gateway tools mcp public; do
    systemctl enable --now --quiet "lab-$name"
  done

  # The health checks of docs/quickstart.md and components/gateway/README-mcp.md.
  wait_for "the mock model" fetch http://127.0.0.1:8765/health
  wait_for "the authorization server" fetch --cacert "$PUBLIC/as-ca.pem" \
    https://127.0.0.1:8081/.well-known/oauth-authorization-server
  wait_for "the model gateway" fetch --cacert "$PUBLIC/gateway-ca.pem" https://127.0.0.1:8082/health
  wait_for "the MCP gateway" fetch --cacert "$PUBLIC/mcp-ca.pem" https://127.0.0.1:8083/health
  wait_for "the mock tool server" sh -c 'ss -ltn | grep -q "127.0.0.1:8767 "'
  wait_for "the public folder's server" fetch http://127.0.0.1:8090/as-ca.pem
  date --utc +%FT%TZ > "$PUBLIC/ready"
  chmod 644 "$PUBLIC/ready"
  say "Keycloak and the six services are up"
}

if [ "$(id -u)" != 0 ]; then
  echo "Run as root" >&2
  exit 1
fi
: "${CLIENT_PUBLIC_KEY:?Set CLIENT_PUBLIC_KEY to the base64 of the public client key file}"
: "${TUNNEL_PUBLIC_KEY:?Set TUNNEL_PUBLIC_KEY to the public SSH key for the tunnels}"
# It is written into a file the SSH server reads as options, so its form is held exactly.
# The whole value is matched, not each line: a second line would be a second key with no limits on it.
tunnel_key_form='^ssh-ed25519 [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$'
if ! [[ "$TUNNEL_PUBLIC_KEY" =~ $tunnel_key_form ]]; then
  echo "The tunnel key parameter is not one public SSH key" >&2
  exit 1
fi
# A first, quick refusal, before anything is installed or created. The fuller check
# is in create_keys_and_policies.
if printf '%s' "$CLIENT_PUBLIC_KEY" | base64 --decode 2> /dev/null | grep -Eq '"(d|p|q|dp|dq|qi)"[[:space:]]*:'; then
  echo "The client key parameter holds a private key" >&2
  exit 1
fi
# A second Mac is optional. It brings both of its keys or neither, each held to the
# same form as the first Mac's.
: "${TUNNEL_PUBLIC_KEY_2:=}" "${CLIENT_PUBLIC_KEY_2:=}"
if [ -n "$TUNNEL_PUBLIC_KEY_2$CLIENT_PUBLIC_KEY_2" ]; then
  if [ -z "$TUNNEL_PUBLIC_KEY_2" ] || [ -z "$CLIENT_PUBLIC_KEY_2" ]; then
    echo "A second Mac needs both its tunnel key and its client key" >&2
    exit 1
  fi
  if ! [[ "$TUNNEL_PUBLIC_KEY_2" =~ $tunnel_key_form ]]; then
    echo "The second tunnel key parameter is not one public SSH key" >&2
    exit 1
  fi
  first_key="${TUNNEL_PUBLIC_KEY#ssh-ed25519 }"
  second_key="${TUNNEL_PUBLIC_KEY_2#ssh-ed25519 }"
  if [ "${first_key%% *}" = "${second_key%% *}" ]; then
    echo "The two Macs' tunnel keys are the same key" >&2
    exit 1
  fi
  if printf '%s' "$CLIENT_PUBLIC_KEY_2" | base64 --decode 2> /dev/null | grep -Eq '"(d|p|q|dp|dq|qi)"[[:space:]]*:'; then
    echo "The second client key parameter holds a private key" >&2
    exit 1
  fi
  # Two Macs must not bring the same client key or the same key ID: the
  # authorization server tells them apart by it. Checked here with the system's
  # Python, before anything is made, and again when the keys are installed.
  python3 - "$CLIENT_PUBLIC_KEY" "$CLIENT_PUBLIC_KEY_2" <<'PY'
import base64
import json
import sys

keys = []
for value in sys.argv[1:]:
    try:
        # As text, so that a file the later check could not read is refused here.
        found = json.loads(base64.b64decode(value, validate=True).decode("ascii"))["keys"]
        key, = found
        public = (key["kty"] == "RSA" and not {"d", "p", "q", "dp", "dq", "qi"} & set(key)
                  and isinstance(key["kid"], str) and (key["use"], key["alg"]) == ("sig", "RS256"))
    except Exception:
        public = False
    if not public:
        raise SystemExit("A client key parameter is not one public RSA key")
    keys.append(key)
if len({key.get("kid") for key in keys}) != len(keys) or len({key.get("n") for key in keys}) != len(keys):
    raise SystemExit("The two Macs' client keys are the same key, or have the same key ID")
PY
fi
install_software
remove_unused_services
create_users
create_tunnel_user
create_keys_and_policies
write_units
if [ "$MODE" = prepare ]; then
  say "prepared; services not started"
  exit 0
fi
start_services
