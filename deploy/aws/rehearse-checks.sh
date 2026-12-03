#!/bin/bash
# The checks of rehearse.sh. Runs inside the container, as root, with the repository
# at /opt/lab/repo. Every line it prints starts with "ok" or "FAILED".
set -uo pipefail

LAB=/opt/lab
REPO="$LAB/repo"
FAILED=0
ok() { echo "ok      $1"; }
bad() { echo "FAILED  $1"; FAILED=$((FAILED + 1)); }
# check "what must be true" command...
check() {
  local what="$1"
  shift
  if "$@" > /dev/null 2>&1; then ok "$what"; else bad "$what"; fi
}
# The opposite: the command must fail.
refuse() {
  local what="$1"
  shift
  if "$@" > /dev/null 2>&1; then bad "$what"; else ok "$what"; fi
}

dnf install -y -q openssl shadow-utils util-linux findutils iproute procps-ng iptables-nft > /dev/null
# On the real host, numeric user 1000 is the administrator account.
useradd -u 1000 ec2-user

# A throwaway client key pair, made here. Only its public half is used.
work="$(mktemp -d)"
openssl genrsa -out "$work/client.pem" 2048 2> /dev/null
url64() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
hex="$(openssl rsa -in "$work/client.pem" -noout -modulus 2> /dev/null | cut -d= -f2)"
# The modulus as bytes, then as the unpadded URL-safe base64 a JWK uses.
modulus="$(printf '%b' "$(printf '%s' "$hex" | sed 's/../\\x&/g')" | url64)"
printf '{"keys":[{"kty":"RSA","n":"%s","e":"AQAB","kid":"rehearsal","alg":"RS256","use":"sig"}]}' "$modulus" \
  > "$work/public.json"
private_jwks='{"keys":[{"kty":"RSA","n":"AQAB","e":"AQAB","d":"AQAB"}]}'

cd "$REPO" || exit 1
echo "--- a private key given as the client key is refused"
if CLIENT_PUBLIC_KEY="$(printf '%s' "$private_jwks" | base64 -w0)" bash deploy/aws/host-setup.sh prepare > "$work/refused.log" 2>&1; then
  bad "set-up stops when the client key parameter holds a private key"
else
  ok "set-up stops when the client key parameter holds a private key"
fi
# Start again from nothing for the real rehearsal.
for name in as gateway mcp model tools; do userdel -r "lab-$name" > /dev/null 2>&1 || true; done
rm -rf "$LAB/as" "$LAB/gateway" "$LAB/mcp" "$LAB/model" "$LAB/tools" "$LAB/keycloak" "$LAB/public" \
  "$LAB/client-public-key.json" "$REPO/.venv" "$LAB/python"

echo "--- set-up, first half"
if CLIENT_PUBLIC_KEY="$(base64 -w0 "$work/public.json")" bash deploy/aws/host-setup.sh prepare > "$work/setup.log" 2>&1; then
  ok "host-setup.sh prepare finishes"
else
  bad "host-setup.sh prepare finishes"
  tail -n 20 "$work/setup.log"
  echo "FAILED  1 or more checks; stopping, the rest depend on the set-up"
  exit 1
fi

echo "--- nothing secret in the set-up log"
for name in gateway mcp; do
  value="$(cut -d= -f2 "$LAB/$name/service.env")"
  refuse "the $name shared secret is not in the log" grep -q -F -- "$value" "$work/setup.log"
done
refuse "no private key text is in the log" grep -q "PRIVATE KEY" "$work/setup.log"

echo "--- every private file belongs to its service's user, and only that user can read it"
private_files="$(find "$LAB" -not -path "$REPO/*" -not -path "$LAB/python/*" -type f \
  \( -name '*.key' -o -name 'service.env' -o -name '*.json' -o -name 'server.pem' \) | sort)"
count=0
for file in $private_files; do
  count=$((count + 1))
  folder="${file#"$LAB"/}"
  folder="${folder%%/*}"
  owner="lab-$folder"
  [ "$folder" = keycloak ] && owner=ec2-user
  mode="$(stat -c '%a %U' "$file")"
  [ "$mode" = "600 $owner" ] || bad "$file is '$mode', expected '600 $owner'"
done
if [ "$count" -ge 15 ]; then
  ok "$count private files checked for owner and mode"
else
  bad "only $count private files found"
fi
for name in as gateway mcp model tools keycloak; do
  owner="lab-$name"
  [ "$name" = keycloak ] && owner=ec2-user
  check "the $name folder is closed to others" test "$(stat -c '%a %U' "$LAB/$name")" = "700 $owner"
done
check "the signing key exists" test -s "$LAB/as/keys/signing.key"
refuse "no certificate authority private key was left behind" \
  sh -c "find '$LAB' -not -path '$REPO/*' -name 'ca.key' | grep -q ."

echo "--- no service user can open another's folder"
for a in as gateway mcp model tools; do
  for b in as gateway mcp model tools keycloak; do
    [ "$a" = "$b" ] && continue
    refuse "lab-$a cannot list $b" runuser -u "lab-$a" -- ls "$LAB/$b"
  done
done
for name in as gateway mcp model tools; do
  refuse "lab-$name cannot write to the repository" runuser -u "lab-$name" -- touch "$REPO/components/probe"
  refuse "lab-$name cannot write to the public folder" runuser -u "lab-$name" -- touch "$LAB/public/probe"
  refuse "lab-$name is not allowed sudo" sh -c "id -nG lab-$name | grep -qw wheel"
done

echo "--- the public folder holds the four certificate-authority files and nothing private"
check "exactly the four files" test "$(find "$LAB/public" -type f | sort | xargs -n1 basename | tr '\n' ' ')" \
  = "as-ca.pem gateway-ca.pem keycloak-ca.pem mcp-ca.pem "
refuse "no private key in the public folder" grep -rq "PRIVATE" "$LAB/public"

echo "--- the two shared secrets pair up and differ"
secret() { cut -d= -f2 "$LAB/$1/service.env"; }
check "gateway and model hold the same one" test "$(secret gateway)" = "$(secret model)"
check "MCP gateway and tool server hold the same one" test "$(secret mcp)" = "$(secret tools)"
refuse "the two secrets are different" test "$(secret gateway)" = "$(secret mcp)"

echo "--- the policies name the synthetic user only"
check "the exchange policy lists one subject, also for MCP" "$REPO/.venv/bin/python" -c "
import json
policy = json.load(open('$LAB/as/exchange-policy.json'))
assert list(policy['subjects'].values()) == ['synthetic-gateway-subject-01']
assert policy['mcp_subjects'] == list(policy['subjects'])"
check "the tool policy allows that user lab_echo only" test "$(cat "$LAB/mcp/tool-policy.json")" \
  = '{"tools": {"synthetic-gateway-subject-01": ["lab_echo"]}}'

echo "--- the units start each service as its own user, on loopback only"
for name in as gateway mcp model tools; do
  unit="/etc/systemd/system/lab-$name.service"
  check "lab-$name runs as lab-$name with no new privileges" sh -c \
    "grep -qx 'User=lab-$name' $unit && grep -qx 'NoNewPrivileges=yes' $unit"
done
start_from_unit() {
  local name="$1" file="$2" user folder command
  user="$(sed -n 's/^User=//p' "/etc/systemd/system/lab-$name.service")"
  folder="$(sed -n 's/^WorkingDirectory=//p' "/etc/systemd/system/lab-$name.service")"
  command="$(sed -n 's/^ExecStart=\(..*\)/\1/p' "$file" | tail -n 1)"
  runuser -u "$user" -- sh -c "cd '$folder' && set -a && . '$LAB/$name/service.env' && set +a && umask 077 && \
    PYTHONDONTWRITEBYTECODE=1 exec $command" > "$work/$name.log" 2>&1 &
}
for name in model gateway tools mcp; do start_from_unit "$name" "/etc/systemd/system/lab-$name.service"; done
up() { curl --fail --silent --max-time 3 "$@" > /dev/null; }
for _ in $(seq 1 20); do
  up --cacert "$LAB/public/mcp-ca.pem" https://127.0.0.1:8083/health && \
    up --cacert "$LAB/public/gateway-ca.pem" https://127.0.0.1:8082/health && up http://127.0.0.1:8765/health && break
  sleep 1
done
check "the mock model answers" up http://127.0.0.1:8765/health
check "the LLM gateway answers with its own certificate" up --cacert "$LAB/public/gateway-ca.pem" https://127.0.0.1:8082/health
check "the MCP gateway answers with its own certificate" up --cacert "$LAB/public/mcp-ca.pem" https://127.0.0.1:8083/health
check "listeners are exactly four, all on 127.0.0.1" test "$(ss -ltnH | awk '{print $4}' | sort | tr '\n' ' ')" \
  = "127.0.0.1:8082 127.0.0.1:8083 127.0.0.1:8765 127.0.0.1:8767 "
for pair in model:8765 gateway:8082 tools:8767 mcp:8083; do
  name="${pair%%:*}"
  # The socket's owner by number. In a container the socket tool cannot name the process.
  holder="$(ss -ltneH | grep "127.0.0.1:${pair##*:} " | grep -o 'uid:[0-9]*' | cut -d: -f2)"
  check "port ${pair##*:} is held by lab-$name" test "${holder:-0}" = "$(id -u "lab-$name")"
done

echo "--- the rule that keeps the AWS role to the gateway's user"
gateway_uid="$(id -u lab-gateway)"
expected="-A OUTPUT -d 169.254.169.254/32 -m owner --uid-owner 0 -j ACCEPT
-A OUTPUT -d 169.254.169.254/32 -m owner --uid-owner $gateway_uid -j ACCEPT
-A OUTPUT -d 169.254.169.254/32 -j REJECT --reject-with icmp-port-unreachable"
rules() { iptables -S OUTPUT | grep 169.254; }
check "the rule script runs" bash "$LAB/role-guard.sh"
check "three rules, in order: root, the gateway's user, then refuse" test "$(rules)" = "$expected"
iptables -N DOCKER-USER
bash "$LAB/role-guard.sh" && bash "$LAB/role-guard.sh"
check "running it again adds nothing" test "$(rules)" = "$expected"
check "containers are refused too" test "$(iptables -S DOCKER-USER | grep -c 169.254)" = 1
iptables -F OUTPUT
iptables -F DOCKER-USER
bash "$LAB/role-guard.sh"
check "after a restart's clean slate, one run restores them" test "$(rules)" = "$expected"
check "a boot-time unit runs it and schedules the power-off" sh -c \
  "grep -q 'ExecStart=/bin/bash $LAB/role-guard.sh' /etc/systemd/system/lab-role-guard.service && \
   grep -q 'ExecStart=/usr/sbin/shutdown -h +180' /etc/systemd/system/lab-role-guard.service && \
   grep -q 'Before=lab-as.service' /etc/systemd/system/lab-role-guard.service"

echo "--- the switch to Bedrock"
model="us.anthropic.claude-haiku-4-5-20251001-v1:0 anthropic.claude-haiku-4-5-20251001-v1:0"
routes="$LAB/gateway/bedrock-routes.json"
dropin=/etc/systemd/system/lab-gateway.service.d
# shellcheck disable=SC2086  # the two model words are separate arguments on purpose
{
  refuse "no identity document, no switch" bash deploy/aws/use-bedrock.sh prepare $model us-east-1
  refuse "a space in the model is refused" env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare 'bad id' x us-east-1
  refuse "a made-up account is refused" env LAB_ACCOUNT='not an account' LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare $model us-east-1
  refuse "a made-up Region is refused" env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare $model not-a-region
  refuse "none of those left a routes file or changed the unit" sh -c "test -e '$routes' || test -e '$dropin'"
  check "the documented case is accepted" env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare $model us-east-1 us-east-2 us-west-2
}
check "the routes file belongs to the gateway's user alone" test "$(stat -c '%a %U' "$routes")" = "600 lab-gateway"
check "it names the profile and the model in three Regions" test "$(grep -c 'arn:aws:bedrock' "$routes")" = 4
pkill -u lab-gateway -f gateway.py
sleep 1
start_from_unit gateway "$dropin/bedrock.conf"
for _ in $(seq 1 15); do up --cacert "$LAB/public/gateway-ca.pem" https://127.0.0.1:8082/health && break; sleep 1; done
check "the gateway starts with the Bedrock backend" up --cacert "$LAB/public/gateway-ca.pem" https://127.0.0.1:8082/health
check "its command line names the backend and the routes file" sh -c \
  "pgrep -u lab-gateway -af gateway.py | grep -q -- '--backend bedrock --bedrock-routes $routes'"

echo
echo "Not shown by a container, and proven only on a live host: Keycloak and the"
echo "authorization server starting, systemd running the units, the role's credentials"
echo "really being refused, the stack's success signal, and Bedrock itself."
echo
if [ "$FAILED" -eq 0 ]; then
  echo "REHEARSAL PASSED"
else
  echo "REHEARSAL FAILED: $FAILED check(s)"
  exit 1
fi
