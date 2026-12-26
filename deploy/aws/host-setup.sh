#!/bin/bash
# Set up the lab's server side on Amazon Linux 2023: all of it on one host, or one
# of the two roles of decision 0007 on a host of its own. Run once, as root, from
# the cloned repository, by the start-up script in template.yaml.
#
#   bash deploy/aws/host-setup.sh            everything on one host
#   (CLIENT_PUBLIC_KEY and TUNNEL_PUBLIC_KEY must be set; both are public keys.
#   CLIENT_PUBLIC_KEY_2 and TUNNEL_PUBLIC_KEY_2 are a second Mac's: both or neither)
#   bash deploy/aws/host-setup.sh identity   Keycloak and the authorization server,
#                                            with the signing key. Made first.
#   (the same keys, and GATEWAY_ADDRESS: the private address the gateway host will have)
#   bash deploy/aws/host-setup.sh gateway    the two gateways and the two mocks. Made second.
#   (TUNNEL_PUBLIC_KEY, a second Mac's TUNNEL_PUBLIC_KEY_2 if there is one, and
#   IDENTITY_PIECES: the identity host's message as the stack keeps it, in base64.
#   The message is {"pieces":"KEY|CA"}: the identity host's file link-key.pub, its
#   SSH key for the tunnel between the hosts, and the base64 of its file as-ca.pem)
#   A last word, prepare, runs only the steps that need no AWS, no Docker daemon
#   and no systemd, for a rehearsal in a container.
#
# Rules this script keeps:
# - A private key is created by the user that will read it, in a folder only that
#   user can open, and is never moved or copied.
# - Nothing secret is printed. The start-up log is readable through the AWS console.
# - Every service listens on 127.0.0.1 only, with the same command as its README.
# - Between two hosts only public pieces pass, and only from the identity host to
#   the gateway host. The gateway host holds nothing that opens the identity host.
set -euo pipefail
umask 077

LAB=/opt/lab
REPO="$LAB/repo"
PUBLIC="$LAB/public"
PYTHON="$REPO/.venv/bin/python"
# No word, or the words this script knows, in this order. Anything else is a
# mistake, and a mistaken word must not run the whole set-up.
case "$#:${1:-}:${2:-}" in
  0::) ROLE=all MODE=all ;;
  1:prepare:) ROLE=all MODE=prepare ;;
  1:identity:|1:gateway:) ROLE="$1" MODE=all ;;
  2:identity:prepare|2:gateway:prepare) ROLE="$1" MODE=prepare ;;
  *) echo "Usage, as root: bash host-setup.sh [identity|gateway] [prepare]" >&2; exit 1 ;;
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
# Which services this host runs, and which loopback ports a laptop's tunnel key
# may forward to, follow from the role.
case "$ROLE" in
  all) SERVICES="as gateway mcp model tools" TUNNEL_PORTS="8080 8081 8082 8083 8090" ;;
  identity) SERVICES="as" TUNNEL_PORTS="8080 8081 8090" ;;
  gateway) SERVICES="gateway mcp model tools" TUNNEL_PORTS="8082 8083 8090" ;;
esac
# has NAME: this host runs that service.
has() {
  case " $SERVICES " in
    *" $1 "*) return 0 ;;
    *) return 1 ;;
  esac
}
# The tunnel between the two hosts: the gateway host's SSH server listens on this
# loopback port, and what connects to it comes out at the authorization server.
LINK_PORT=8081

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
  local packages="git openssl tar gzip shadow-utils util-linux iptables-nft openssh-server"
  if has as; then
    packages="docker $packages"
  fi
  if [ "$ROLE" = identity ]; then
    packages="$packages openssh-clients"
  fi
  # shellcheck disable=SC2086  # a list of package names, on purpose
  dnf install -y -q $packages
  local work
  work="$(mktemp -d)"
  fetch_checked "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$UV_FILE.tar.gz" \
    "$UV_SHA256" "$work/uv.tar.gz"
  tar -xzf "$work/uv.tar.gz" -C "$work"
  install -m 755 "$work/$UV_FILE/uv" /usr/local/bin/uv
  if has as; then
    fetch_checked "https://github.com/docker/compose/releases/download/$COMPOSE_VERSION/$COMPOSE_FILE" \
      "$COMPOSE_SHA256" "$work/docker-compose"
    install -D -m 755 "$work/docker-compose" /usr/local/lib/docker/cli-plugins/docker-compose
  fi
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

# The tunnel between the two hosts, at the identity host's end. A user of its own
# makes an SSH key, and the private half stays in that user's folder. The public
# half goes to the public folder: it is one of the two pieces the gateway host is given.
create_link_key() {
  say "creating the key for the tunnel to the gateway host"
  useradd --system --home-dir "$LAB/link" --create-home --shell /sbin/nologin lab-link
  chmod 700 "$LAB/link"
  as_user link "$LAB/link" mkdir -m 700 .ssh
  as_user link "$LAB/link" ssh-keygen -q -t ed25519 -N "" -C lab-link -f .ssh/link.key
  install -m 644 "$LAB/link/.ssh/link.key.pub" "$PUBLIC/link-key.pub"
}

# The same tunnel at the gateway host's end: a user that accepts the identity host's
# key for one thing, a listener on one loopback port. As for a laptop's tunnel key,
# the limits are set twice, on the key and in the SSH server's settings.
create_link_user() {
  say "creating the user that accepts the tunnel from the identity host"
  useradd --system --home-dir "$LAB/link" --create-home --shell /sbin/nologin lab-link
  chmod 700 "$LAB/link"
  cat > /etc/ssh/sshd_config.d/61-lab-link.conf <<CONF
# Written by deploy/aws/host-setup.sh. The identity host's key may ask for one
# listener, on one loopback port, and nothing else.
Match User lab-link
    AuthenticationMethods publickey
    AllowTcpForwarding remote
    PermitListen 127.0.0.1:$LINK_PORT
    PermitOpen none
    GatewayPorts no
    PermitTTY no
    PermitTunnel no
    X11Forwarding no
    AllowAgentForwarding no
    AllowStreamLocalForwarding no
    ForceCommand /sbin/nologin
CONF
  chmod 644 /etc/ssh/sshd_config.d/61-lab-link.conf
  sshd -t
  # As for the tunnel user: what the server would really apply, before the key exists.
  local effective wanted
  effective="$(sshd -T -C user=lab-link,host=localhost,addr=127.0.0.1)"
  for wanted in "allowtcpforwarding remote" "permitlisten 127.0.0.1:$LINK_PORT" "permitopen none" \
      "gatewayports no" "permittty no" "allowstreamlocalforwarding no" "allowagentforwarding no" \
      "forcecommand /sbin/nologin" "authorizedkeyscommand none"; do
    if ! printf '%s\n' "$effective" | grep -qx "$wanted"; then
      echo "The SSH server would not apply '$wanted' to the link user" >&2
      exit 1
    fi
  done
  if [ "$MODE" != prepare ]; then
    systemctl reload sshd
  fi
  install -d -m 700 -o lab-link -g lab-link "$LAB/link/.ssh"
  install -m 600 -o lab-link -g lab-link /dev/null "$LAB/link/.ssh/authorized_keys"
  # On the key: no terminal, no agent, no command but one that does nothing, a
  # listener on the one port only, and forwarding allowed only to a port nothing
  # listens on, which is how a key says "no forwarding out".
  # shellcheck disable=SC2153  # set by the caller, checked at the bottom of this file
  printf '%s %s\n' \
    "restrict,port-forwarding,command=\"/sbin/nologin\",permitlisten=\"127.0.0.1:$LINK_PORT\",permitopen=\"127.0.0.1:1\"" \
    "$LINK_PUBLIC_KEY" > "$LAB/link/.ssh/authorized_keys"
}

# The other piece the gateway host is given: the certificate authority that the
# authorization server's certificate is checked against. Public, and put where the
# gateways' units name it.
install_as_ca() {
  # shellcheck disable=SC2153  # set by the caller, checked at the bottom of this file
  printf '%s' "$AS_CA" | base64 --decode > "$PUBLIC/as-ca.pem"
  chmod 644 "$PUBLIC/as-ca.pem"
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
  # Certificates for the HTTPS services here. make-lab-tls.sh deletes each CA's private key.
  for name in as gateway mcp; do
    if has "$name"; then
      as_user "$name" "$REPO" sh components/oauth-lab/make-lab-tls.sh "$LAB/$name/tls" 2>/dev/null
      install -m 644 "$LAB/$name/tls/ca.pem" "$PUBLIC/$name-ca.pem"
    fi
  done
  if has as; then
    create_identity_keys
  fi
  if has gateway; then
    create_gateway_keys
  fi
}

create_identity_keys() {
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
}

create_gateway_keys() {
  local name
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
# firewall rules made by hand do not survive a restart. A host without a model
# gateway has no role; there the same address, which also hands out the host's
# start-up data, is kept to root.
write_role_guard() {
  local purpose="keep the AWS role to the gateway" before="" name
  for name in $SERVICES; do
    before="$before lab-$name.service"
  done
  {
    echo '#!/bin/bash'
    if has gateway; then
      echo "# Keep the AWS role's credentials to the model gateway's user and root. Safe to run twice."
    else
      purpose="keep the metadata address to root"
      echo "# This host has no AWS role. Keep the address that would hand one out to root. Safe to run twice."
    fi
    cat <<'GUARD'
set -euo pipefail
METADATA=169.254.169.254
rule() { iptables -C "$@" 2>/dev/null || iptables -A "$@"; }
rule OUTPUT -d "$METADATA" -m owner --uid-owner 0 -j ACCEPT
GUARD
    if has gateway; then
      # shellcheck disable=SC2016  # written into the rule script as it stands
      echo 'rule OUTPUT -d "$METADATA" -m owner --uid-owner lab-gateway -j ACCEPT'
    fi
    cat <<'GUARD'
rule OUTPUT -d "$METADATA" -j REJECT
# Containers are already kept out by the one-hop limit; this says so twice.
if iptables -L DOCKER-USER > /dev/null 2>&1; then
  iptables -C DOCKER-USER -d "$METADATA" -j REJECT 2>/dev/null || iptables -I DOCKER-USER -d "$METADATA" -j REJECT
fi
GUARD
  } > "$LAB/role-guard.sh"
  chmod 700 "$LAB/role-guard.sh"
  cat > /etc/systemd/system/lab-role-guard.service <<UNIT
[Unit]
Description=Secure Claude Code lab: $purpose, and power off after 3 hours
After=docker.service
Before=${before# }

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

# The identity host's end of the tunnel, as a service that dials the gateway host
# and dials again whenever the connection ends: before the gateway host exists,
# and after any break. The gateway host's own SSH key is recorded at the first
# contact and a different one is refused after that; the identity host is made
# first and cannot be told it. See "The two roles of the set-up script" in README.md.
write_link_unit() {
  # shellcheck disable=SC2153  # set by the caller, checked at the bottom of this file
  cat > /etc/systemd/system/lab-link.service <<UNIT
[Unit]
Description=Secure Claude Code lab: the tunnel that offers the authorization server's port to the gateway host
After=network-online.target lab-as.service

[Service]
User=lab-link
ExecStart=/usr/bin/ssh -N -F none -i $LAB/link/.ssh/link.key -R 127.0.0.1:$LINK_PORT:127.0.0.1:$LINK_PORT -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ConnectTimeout=10 -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=$LAB/link/.ssh/known_hosts lab-link@$GATEWAY_ADDRESS
Restart=always
RestartSec=10
NoNewPrivileges=yes
PrivateTmp=yes
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT
}

# One systemd unit per service, with the command its README gives.
write_units() {
  say "writing the service units"
  install -d -m 755 /etc/systemd/system
  local oauth="$REPO/components/oauth-as" gateway="$REPO/components/gateway"
  if has as; then
    unit as "$oauth" "$PYTHON" app.py serve --key-dir "$LAB/as/keys" \
      --upstream-ca "$PUBLIC/keycloak-ca.pem" --tls-cert "$LAB/as/tls/server.pem" \
      --tls-key "$LAB/as/tls/server.key" --exchange-policy "$LAB/as/exchange-policy.json" \
      --dpop-nonce-key "$LAB/as/keys/dpop-nonce.key"
  fi
  if has gateway; then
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
  fi
  unit public "$PUBLIC" "$PYTHON" -m http.server 8090 --bind 127.0.0.1 --directory "$PUBLIC"
  if [ "$ROLE" = identity ]; then
    write_link_unit
  fi
  write_role_guard
}

start_keycloak() {
  (cd "$REPO/components/oauth-lab" && LAB_TLS_DIR="$LAB/keycloak/tls" docker compose up --detach --quiet-pull)
  wait_for "Keycloak" fetch --cacert "$PUBLIC/keycloak-ca.pem" \
    https://127.0.0.1:8080/realms/claude-security-lab/.well-known/openid-configuration
}

start_services() {
  # Docker first, where there is one: the rule script also closes Docker's own chain.
  if has as; then
    say "starting Keycloak"
    systemctl enable --now --quiet docker
  fi
  restrict_role
  if has as; then
    start_keycloak
  fi

  say "starting the lab's services"
  systemctl daemon-reload
  local name
  for name in as model gateway tools mcp; do
    if has "$name"; then
      systemctl enable --now --quiet "lab-$name"
    fi
  done
  systemctl enable --now --quiet lab-public
  if [ "$ROLE" = identity ]; then
    # Not waited for: the gateway host it dials does not exist yet.
    systemctl enable --now --quiet lab-link
  fi

  # The health checks of docs/quickstart.md and components/gateway/README-mcp.md.
  if has model; then
    wait_for "the mock model" fetch http://127.0.0.1:8765/health
  fi
  if has as; then
    wait_for "the authorization server" fetch --cacert "$PUBLIC/as-ca.pem" \
      https://127.0.0.1:8081/.well-known/oauth-authorization-server
  fi
  if [ "$ROLE" = gateway ]; then
    # The gateways are of no use until they can fetch the public keys, so this
    # host is not ready before one fetch through the tunnel has worked.
    wait_for "the authorization server, through the tunnel from the identity host" \
      fetch --cacert "$PUBLIC/as-ca.pem" https://127.0.0.1:$LINK_PORT/.well-known/oauth-authorization-server
  fi
  if has gateway; then
    wait_for "the model gateway" fetch --cacert "$PUBLIC/gateway-ca.pem" https://127.0.0.1:8082/health
    wait_for "the MCP gateway" fetch --cacert "$PUBLIC/mcp-ca.pem" https://127.0.0.1:8083/health
    wait_for "the mock tool server" sh -c 'ss -ltn | grep -q "127.0.0.1:8767 "'
  fi
  wait_for "the public folder's server" fetch http://127.0.0.1:8090/as-ca.pem
  date --utc +%FT%TZ > "$PUBLIC/ready"
  chmod 644 "$PUBLIC/ready"
  case "$ROLE" in
    all) say "Keycloak and the six services are up" ;;
    identity) say "Keycloak, the authorization server and the public folder's server are up" ;;
    gateway) say "the two gateways, the two mocks and the public folder's server are up, and the keys can be fetched" ;;
  esac
}

if [ "$(id -u)" != 0 ]; then
  echo "Run as root" >&2
  exit 1
fi
if has as; then
  : "${CLIENT_PUBLIC_KEY:?Set CLIENT_PUBLIC_KEY to the base64 of the public client key file}"
else
  # A gateway host registers no client key. One given by mistake is not looked at.
  CLIENT_PUBLIC_KEY="" CLIENT_PUBLIC_KEY_2=""
fi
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
if has as && printf '%s' "$CLIENT_PUBLIC_KEY" | base64 --decode 2> /dev/null | grep -Eq '"(d|p|q|dp|dq|qi)"[[:space:]]*:'; then
  echo "The client key parameter holds a private key" >&2
  exit 1
fi
# A second Mac is optional. It brings both of its keys or neither, each held to the
# same form as the first Mac's.
: "${TUNNEL_PUBLIC_KEY_2:=}" "${CLIENT_PUBLIC_KEY_2:=}"
if [ -n "$TUNNEL_PUBLIC_KEY_2$CLIENT_PUBLIC_KEY_2" ]; then
  if has as && { [ -z "$TUNNEL_PUBLIC_KEY_2" ] || [ -z "$CLIENT_PUBLIC_KEY_2" ]; }; then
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
fi
if [ -n "$CLIENT_PUBLIC_KEY_2" ]; then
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
# What a host of one role is given besides: each is written into a file a program
# reads, so its form is held exactly, before anything is installed or created.
if [ "$ROLE" = identity ]; then
  : "${GATEWAY_ADDRESS:?Set GATEWAY_ADDRESS to the private IPv4 address the gateway host will have}"
  octet='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
  address_form="^(10\\.$octet|172\\.(1[6-9]|2[0-9]|3[01])|192\\.168)\\.$octet\\.$octet\$"
  if ! [[ "$GATEWAY_ADDRESS" =~ $address_form ]]; then
    echo "The gateway address parameter is not one private IPv4 address" >&2
    exit 1
  fi
fi
if [ "$ROLE" = gateway ]; then
  : "${IDENTITY_PIECES:?Set IDENTITY_PIECES to the base64 of the message of the identity host}"
  # The message came from another machine, through the stack. It is base64 here so
  # that no character of it could act in the start-up script. Held to its exact
  # form: one name, and a value that is two pieces of plain text with one bar
  # between them. Each piece is then checked as what it must be.
  unpacked="$(python3 - "$IDENTITY_PIECES" <<'PY'
import base64
import json
import re
import sys


def once(pairs):
    names = [name for name, _ in pairs]
    if len(names) != len(set(names)):
        raise ValueError("a name twice")
    return dict(pairs)


try:
    given = json.loads(base64.b64decode(sys.argv[1], validate=True).decode("ascii"), object_pairs_hook=once)
    value = given["pieces"]
    key, ca = value.split("|")
    whole = (list(given) == ["pieces"] and len(value) <= 8000 and bool(key) and bool(ca)
             and re.fullmatch(r"[ -~]+", value) is not None)
except Exception:
    whole = False
if not whole:
    raise SystemExit("The identity pieces parameter is not the message of an identity host")
print(key)
print(ca)
PY
)"
  LINK_PUBLIC_KEY="${unpacked%%$'\n'*}"
  AS_CA="${unpacked#*$'\n'}"
  if ! [[ "$LINK_PUBLIC_KEY" =~ $tunnel_key_form ]]; then
    echo "The link key parameter is not one public SSH key" >&2
    exit 1
  fi
  # One certificate and nothing else: no second one, no key, no other text. What is
  # between its two marker lines must at least be one structure of the length it
  # states, as a certificate is. Then openssl reads it in full.
  python3 - "$AS_CA" <<'PY'
import base64
import re
import sys

try:
    text = base64.b64decode(sys.argv[1], validate=True).decode("ascii")
    inside = re.fullmatch(
        r"-----BEGIN CERTIFICATE-----\n((?:[A-Za-z0-9+/]{1,64}={0,2}\n)+)-----END CERTIFICATE-----\n", text)
    der = base64.b64decode(inside[1].replace("\n", ""), validate=True)
    one = der[:2] == b"\x30\x82" and int.from_bytes(der[2:4], "big") == len(der) - 4 and der[4] == 0x30
except Exception:
    one = False
if not one:
    raise SystemExit("The AS_CA parameter is not one certificate")
PY
  # A certificate authority of the lab signs itself, so it must vouch for itself:
  # that refuses a certificate request, a public key, a server's own certificate
  # and a certificate with a damaged byte, each of which has the right outline.
  # Its own signature is checked too, which openssl does not do unasked for a
  # certificate it was told to trust.
  # Amazon's image has openssl; where it is missing it is installed for this.
  command -v openssl > /dev/null || dnf install -y -q openssl
  given_ca="$(mktemp)"
  printf '%s' "$AS_CA" | base64 --decode > "$given_ca"
  if ! openssl verify -x509_strict -check_ss_sig -CAfile "$given_ca" "$given_ca" > /dev/null 2>&1; then
    rm -f "$given_ca"
    echo "The AS_CA parameter is not a certificate authority that signs itself" >&2
    exit 1
  fi
  rm -f "$given_ca"
fi
install_software
remove_unused_services
create_users
create_tunnel_user
if [ "$ROLE" = identity ]; then
  create_link_key
fi
if [ "$ROLE" = gateway ]; then
  create_link_user
  install_as_ca
fi
create_keys_and_policies
write_units
if [ "$MODE" = prepare ]; then
  say "prepared; services not started"
  exit 0
fi
start_services
