#!/bin/bash
# The checks of rehearse.sh. Runs inside the container, as root, with the repository
# at /opt/lab/repo. Every line it prints starts with "ok" or "FAILED".
# REHEARSE_MACS is 1 (the default) or 2: with 2, a second Mac's keys are given too.
set -uo pipefail
MACS="${REHEARSE_MACS:-1}"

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
# The command must fail and print nothing but its usage line: it stopped at its words.
# That it made nothing first is shown by the "none of those" check that follows each group.
usage_only() {
  local out
  if out="$("$@" 2>&1)"; then return 1; fi
  case "$out" in Usage*) [ "$(printf '%s\n' "$out" | wc -l)" = 1 ] ;; *) return 1 ;; esac
}

work="$(mktemp -d)"
dnf install -y -q openssl shadow-utils util-linux findutils iproute procps-ng iptables-nft diffutils \
  openssh-server openssh-clients > /dev/null
# The AWS image ships two services this container image does not. Installed here so
# that set-up has them to remove, as it will on the host.
dnf install -y -q ec2-instance-connect amazon-ssm-agent > /dev/null
# On the image, a package the lab needs may have arrived as another's dependency.
# Marked so here, so that a removal that also takes "unused dependencies" is seen.
dnf mark remove openssh-server > /dev/null
# The agent runs on the host from its first start, with a worker beside it. The real
# one does not stay up everywhere a container runs, so two stand-ins carry its
# names here: processes that do nothing, for set-up to find and stop.
mkdir "$work/standin"
for name in amazon-ssm-agent ssm-agent-worker; do
  printf '#!/bin/bash\nsleep 3600\n' > "$work/standin/$name"
  chmod 755 "$work/standin/$name"
  ("$work/standin/$name" > /dev/null 2>&1 &)
done
sleep 1
# The real host has its SSH host keys already; the set-up checks the server's settings against them.
ssh-keygen -A > /dev/null
EXPECTED="$REPO/deploy/aws/expected"
# same "what" generated-file expected-file: the two must be identical, and the difference is shown if not.
same() {
  if diff -u "$3" "$2" > "$work/diff" 2>&1; then
    ok "$1"
  else
    bad "$1"
    sed 's/^/        /' "$work/diff"
  fi
}
# On the real host, numeric user 1000 is the administrator account.
useradd -u 1000 ec2-user

# A throwaway client key pair, made here. Only its public half is used.
openssl genrsa -out "$work/client.pem" 2048 2> /dev/null
url64() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
hex="$(openssl rsa -in "$work/client.pem" -noout -modulus 2> /dev/null | cut -d= -f2)"
# The modulus as bytes, then as the unpadded URL-safe base64 a JWK uses.
modulus="$(printf '%b' "$(printf '%s' "$hex" | sed 's/../\\x&/g')" | url64)"
printf '{"keys":[{"kty":"RSA","n":"%s","e":"AQAB","kid":"rehearsal","alg":"RS256","use":"sig"}]}' "$modulus" \
  > "$work/public.json"

# Two throwaway SSH key pairs: the tunnel's, and a stranger's that the host was never given.
ssh-keygen -q -t ed25519 -N '' -C rehearsal-tunnel -f "$work/tunnel"
ssh-keygen -q -t ed25519 -N '' -C stranger -f "$work/stranger"
TUNNEL_PUBLIC_KEY="$(cat "$work/tunnel.pub")"
CLIENT="$(base64 -w0 "$work/public.json")"
export TUNNEL_PUBLIC_KEY
# A second Mac's two public keys, used only when rehearsing two Macs.
openssl genrsa -out "$work/client-2.pem" 2048 2> /dev/null
hex="$(openssl rsa -in "$work/client-2.pem" -noout -modulus 2> /dev/null | cut -d= -f2)"
modulus_2="$(printf '%b' "$(printf '%s' "$hex" | sed 's/../\\x&/g')" | url64)"
second_client() { printf '{"keys":[{"kty":"RSA","n":"%s","e":"AQAB","kid":"%s","alg":"RS256","use":"sig"}]}' "$1" "$2" | base64 -w0; }
CLIENT_2="$(second_client "$modulus_2" rehearsal-2)"
ssh-keygen -q -t ed25519 -N '' -C rehearsal-second -f "$work/second"
SECOND="$(cat "$work/second.pub")"
TUNNEL_PUBLIC_KEY_2=""
CLIENT_PUBLIC_KEY_2=""
if [ "$MACS" = 2 ]; then
  TUNNEL_PUBLIC_KEY_2="$SECOND"
  CLIENT_PUBLIC_KEY_2="$CLIENT_2"
fi
export TUNNEL_PUBLIC_KEY_2 CLIENT_PUBLIC_KEY_2

cd "$REPO" || exit 1
echo "--- a word the set-up does not know is refused, before anything is made"
check "a misspelt word" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh prepar
check "the word written as an option" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh --prepare
check "a second word" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh prepare prepare
check "an empty word" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh ""
check "a misspelt role" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh gateways prepare
check "the two words in the wrong order" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh prepare identity
check "a role given twice" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh identity identity
check "two roles" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh identity gateway
check "a third word" usage_only env CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh gateway prepare prepare
echo "--- a private key given as the client key is refused, before anything is made"
for field in d p q dp dq qi; do
  private="$(printf '{"keys":[{"kty":"RSA","n":"AQAB","e":"AQAB", "%s" : "AQAB"}]}' "$field" | base64 -w0)"
  refuse "a key file with the private field $field" env CLIENT_PUBLIC_KEY="$private" bash deploy/aws/host-setup.sh prepare
done
echo "--- a tunnel key that is not one plain public key is refused, before anything is made"
body="$(cut -d' ' -f2 "$work/tunnel.pub")"
refuse "no tunnel key at all" env -u TUNNEL_PUBLIC_KEY CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh prepare
refuse "a key with a quote in its comment" env TUNNEL_PUBLIC_KEY="ssh-ed25519 $body a\"b" CLIENT_PUBLIC_KEY="$CLIENT" \
  bash deploy/aws/host-setup.sh prepare
refuse "a key with options in front of it" env TUNNEL_PUBLIC_KEY="pty ssh-ed25519 $body" CLIENT_PUBLIC_KEY="$CLIENT" \
  bash deploy/aws/host-setup.sh prepare
refuse "two keys on two lines" env TUNNEL_PUBLIC_KEY="$(cat "$work/tunnel.pub" "$work/stranger.pub")" CLIENT_PUBLIC_KEY="$CLIENT" \
  bash deploy/aws/host-setup.sh prepare
refuse "a key of another kind" env TUNNEL_PUBLIC_KEY="ssh-rsa $body" CLIENT_PUBLIC_KEY="$CLIENT" \
  bash deploy/aws/host-setup.sh prepare
if [ "$MACS" = 2 ]; then
  echo "--- a second Mac's keys that are incomplete, repeated or not public are refused, before anything is made"
  two() { env CLIENT_PUBLIC_KEY="$CLIENT" TUNNEL_PUBLIC_KEY_2="$1" CLIENT_PUBLIC_KEY_2="$2" bash deploy/aws/host-setup.sh prepare; }
  refuse "a second tunnel key without a second client key" two "$SECOND" ""
  refuse "a second client key without a second tunnel key" two "" "$CLIENT_2"
  refuse "the first Mac's tunnel key given again, under another name" two "ssh-ed25519 $body other-name" "$CLIENT_2"
  refuse "a second tunnel key with options in front of it" two "pty $SECOND" "$CLIENT_2"
  refuse "a second tunnel key of another kind" two "ssh-rsa $(cut -d' ' -f2 "$work/second.pub")" "$CLIENT_2"
  refuse "two keys on two lines as the second tunnel key" two "$(cat "$work/second.pub" "$work/stranger.pub")" "$CLIENT_2"
  refuse "a second client key file holding a private field" two "$SECOND" \
    "$(printf '{"keys":[{"kty":"RSA","n":"AQAB","e":"AQAB","kid":"x", "d" : "AQAB"}]}' | base64 -w0)"
  refuse "a second client key file holding two keys" two "$SECOND" \
    "$(printf '{"keys":[{"kty":"RSA","n":"AQAB","e":"AQAB","kid":"x"},{"kty":"RSA","n":"AQAC","e":"AQAB","kid":"y"}]}' | base64 -w0)"
  refuse "a second client key that is not a key file" two "$SECOND" "$(printf 'not a key file' | base64 -w0)"
  refuse "a second client key file that starts with a byte-order mark" two "$SECOND" \
    "$( (printf '\357\273\277'; printf '%s' "$CLIENT_2" | base64 --decode) | base64 -w0)"
  refuse "a second client key the authorization server would skip, having no stated use" two "$SECOND" \
    "$(printf '{"keys":[{"kty":"RSA","n":"%s","e":"AQAB","kid":"rehearsal-2"}]}' "$modulus_2" | base64 -w0)"
  refuse "the first Mac's client key given again" two "$SECOND" "$CLIENT"
  refuse "a different client key under the first one's key ID" two "$SECOND" "$(second_client "$modulus_2" rehearsal)"
  refuse "the same client key under another key ID" two "$SECOND" "$(second_client "$modulus" rehearsal-2)"
fi
refuse "none of those created a user, a folder or an environment" sh -c \
  "id lab-as || id lab-tunnel || test -e '$LAB/as' || test -e '$LAB/tunnel' || test -e '$LAB/public' || test -e '$REPO/.venv'"

echo "--- as on the AWS image, before set-up: the two unused services are there"
check "EC2 Instance Connect and the Systems Manager agent are installed" rpm -q ec2-instance-connect amazon-ssm-agent
check "the SSH server asks Instance Connect's program for keys" sh -c \
  "sshd -T 2> /dev/null | grep -qx 'authorizedkeyscommand /opt/aws/bin/eic_run_authorized_keys %u %f'"
check "something runs under the agent's name" pgrep -f '(^|/)[a]mazon-ssm-agent( |$)'
check "and under its worker's" pgrep -f '(^|/)[s]sm-agent-worker( |$)'

echo "--- set-up, first half"
if CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh prepare > "$work/setup.log" 2>&1; then
  ok "host-setup.sh prepare finishes"
else
  bad "host-setup.sh prepare finishes"
  tail -n 20 "$work/setup.log"
  echo "FAILED  1 or more checks; stopping, the rest depend on the set-up"
  exit 1
fi

folders="as gateway mcp model tools keycloak tunnel"
owner_of() { if [ "$1" = keycloak ]; then echo ec2-user; else echo "lab-$1"; fi; }
# Every file the set-up made in a service's folder, apart from the shell's own dot files.
service_files="$(for name in $folders; do find "$LAB/$name" -type f -not -name '.bash*'; done | sort)"
# The ones that are secret: private keys, nonce keys and the shared secrets.
secret_files="$(printf '%s\n' "$service_files" | grep -E '\.key$|/service\.env$')"

echo "--- nothing secret in the set-up log"
for file in $secret_files; do
  # What to look for depends on the kind of secret. Never a short or empty pattern:
  # one byte of a random key would match almost any log.
  case "$file" in
    */service.env) cut -d= -f2- "$file" ;;
    *nonce.key) base64 -w0 "$file"; echo ;;
    *) grep -E '^.{40,}$' "$file"; base64 -w0 "$file"; echo ;;
  esac | grep -E '.{20,}' > "$work/patterns"
  check "there is something to look for in ${file#"$LAB"/}" test -s "$work/patterns"
  refuse "${file#"$LAB"/} is not in the log, plain or encoded" grep -q -F -f "$work/patterns" "$work/setup.log"
done
refuse "no private key text is in the log" grep -q "PRIVATE KEY" "$work/setup.log"

echo "--- every file in a service's folder belongs to that service's user, and only that user can read it"
count=0
for file in $service_files; do
  count=$((count + 1))
  folder="${file#"$LAB"/}"
  mode="$(stat -c '%a %U' "$file")"
  [ "$mode" = "600 $(owner_of "${folder%%/*}")" ] || bad "$file is '$mode', expected '600 $(owner_of "${folder%%/*}")'"
done
check "exactly the 25 expected files, each checked for owner and mode" test "$count" = 25
check "twelve of them are secret" test "$(printf '%s\n' "$secret_files" | wc -l)" = 12
for name in $folders; do
  check "the $name folder is closed to others" test "$(stat -c '%a %U' "$LAB/$name")" = "700 $(owner_of "$name")"
done
check "the signing key exists" test -s "$LAB/as/keys/signing.key"
refuse "no certificate authority private key was left behind" \
  sh -c "find / -xdev -name 'ca.key' -not -path '$REPO/*' | grep -q ."

echo "--- no copy of a secret anywhere else on the machine"
for file in $secret_files; do sha256sum < "$file" | cut -d' ' -f1; done > "$work/secret-sums"
find / -xdev \( -path /proc -o -path /sys -o -path "$REPO" -o -path "$LAB/python" -o -path "$work" \) -prune \
  -o -type f -size -64k -print0 2> /dev/null | xargs -0 sha256sum 2> /dev/null \
  | grep -F -f "$work/secret-sums" | awk '{print $2}' | sort > "$work/secret-copies"
check "each secret exists once, where it belongs" test "$(cat "$work/secret-copies")" = "$secret_files"

echo "--- nothing here can be changed by someone who should not"
# uv leaves two empty lock files open to all; nothing else may be.
check "nothing under /opt/lab or among the units is writable by everyone" test \
  "$(find "$LAB" /etc/systemd/system /etc/sudoers /etc/sudoers.d -xdev -not -type l -perm -002 2> /dev/null | sort | tr '\n' ' ')" \
  = "$LAB/python/.lock $REPO/.venv/.lock "
for name in as gateway mcp model tools tunnel public; do
  check "lab-$name has no login shell" test "$(getent passwd "lab-$name" | cut -d: -f7)" = /sbin/nologin
  refuse "lab-$name is named in no sudo rule and no privileged group" sh -c \
    "grep -rqs 'lab-' /etc/sudoers /etc/sudoers.d || id -nG lab-$name | grep -Eqw 'wheel|docker|root'"
done

echo "--- no service user can open another's folder"
for a in as gateway mcp model tools tunnel public; do
  # First that the probe works at all: each user can list and write in its own folder.
  # The public folder's user has none of its own.
  [ "$a" = public ] || check "lab-$a can list and write in its own folder" runuser -u "lab-$a" -- \
    sh -c "ls '$LAB/$a' && touch '$LAB/$a/probe' && rm '$LAB/$a/probe'"
  for b in as gateway mcp model tools keycloak tunnel; do
    [ "$a" = "$b" ] && continue
    refuse "lab-$a cannot list $b" runuser -u "lab-$a" -- ls "$LAB/$b"
  done
done
for name in as gateway mcp model tools tunnel public; do
  for place in "$REPO/components" "$REPO/deploy/aws" "$LAB/public" "$LAB" /etc/systemd/system /etc/ssh/sshd_config.d; do
    refuse "lab-$name cannot write to $place" runuser -u "lab-$name" -- touch "$place/probe"
  done
  refuse "lab-$name cannot change the rule script" runuser -u "lab-$name" -- sh -c "echo >> '$LAB/role-guard.sh'"
done

echo "--- the public folder holds the four certificate-authority files and nothing private"
check "exactly the four files" test "$(find "$LAB/public" -type f | sort | xargs -n1 basename | tr '\n' ' ')" \
  = "as-ca.pem gateway-ca.pem keycloak-ca.pem mcp-ca.pem "
refuse "no private key in the public folder" grep -rq "PRIVATE" "$LAB/public"
refuse "no link out of the public folder" sh -c "find '$LAB/public' -type l | grep -q ."

echo "--- the two shared secrets pair up and differ"
secret() { cut -d= -f2 "$LAB/$1/service.env"; }
check "gateway and model hold the same one" test "$(secret gateway)" = "$(secret model)"
check "MCP gateway and tool server hold the same one" test "$(secret mcp)" = "$(secret tools)"
refuse "the two secrets are different" test "$(secret gateway)" = "$(secret mcp)"
for name in gateway mcp; do
  check "the $name secret is 43 characters of random text" sh -c "printf '%s' '$(secret "$name")' | grep -Eqx '[A-Za-z0-9_-]{43}'"
done

echo "--- the policies are exactly the expected ones"
same "the exchange policy: the two synthetic subjects, the lab's one client and target" \
  "$LAB/as/exchange-policy.json" "$EXPECTED/exchange-policy.json"
check "the tool policy gives the mock both tools, and allows the first user lab_echo only and the second lab_add as well" \
  test "$(cat "$LAB/mcp/tool-policy.json")" \
  = '{"servers": {"mock": ["lab_echo", "lab_add"]}, "tools": {"synthetic-gateway-subject-01": ["lab_echo"], "synthetic-gateway-subject-02": ["lab_echo", "lab_add"]}}'

echo "--- the generated units and the rule script are exactly the expected ones"
# Any change to a service's command line, user or protections shows up here as a difference.
# To accept a change on purpose, change the file under deploy/aws/expected with it.
for name in as gateway mcp model tools public role-guard; do
  same "lab-$name.service" "/etc/systemd/system/lab-$name.service" "$EXPECTED/lab-$name.service"
done
same "role-guard.sh" "$LAB/role-guard.sh" "$EXPECTED/role-guard.sh"
check "no other lab unit and no drop-in exists" test \
  "$(find /etc/systemd/system -name 'lab-*' | sort | xargs -n1 basename | tr '\n' ' ')" \
  = "lab-as.service lab-gateway.service lab-mcp.service lab-model.service lab-public.service lab-role-guard.service lab-tools.service "

echo "--- the parts of set-up a container cannot run, read as text"
script="$REPO/deploy/aws/host-setup.sh"
line_of() { grep -n -- "$1" "$script" | head -n 1 | cut -d: -f1; }
check "start_services applies the rule before it starts Keycloak" test \
  "$(sed -n '/^start_services()/,/^}/p' "$script" | grep -n -E '^  restrict_role$|^    start_keycloak$' | cut -d: -f2 | tr -s ' \n' ' ')" \
  = " restrict_role start_keycloak "
check "and Keycloak is started nowhere else" test \
  "$(grep -c 'docker compose up' "$script"):$(sed -n '/^start_keycloak()/,/^}/p' "$script" | grep -c 'docker compose up')" = 1:1
check "restrict_role runs the rule script and enables it for every boot" sh -c \
  "sed -n '/^restrict_role()/,/^}/p' '$script' | grep -qx '  bash \"\$LAB/role-guard.sh\"' && \
   sed -n '/^restrict_role()/,/^}/p' '$script' | grep -qx '  systemctl enable --quiet lab-role-guard'"
check "every download is checked against its checksum before use" sh -c \
  "sed -n '/^fetch_checked()/,/^}/p' '$script' | grep -qx '  echo \"\$sha  \$target\" | sha256sum --check --quiet'"
# shellcheck disable=SC2016  # the dollar sign is part of the text looked for
check "set-up stops if the server would not apply a setting to the tunnel user" sh -c \
  "sed -n '/^create_tunnel_user()/,/^}/p' '$script' | grep -A2 -F 'if ! printf '\\''%s\\n'\\'' \"\$effective\" | grep -qx \"\$wanted\"; then' | grep -qx '      exit 1'"
# shellcheck disable=SC2016  # the dollar sign is part of the text looked for
check "the tunnel user's key is written only after the server has taken up its settings" test \
  "$(sed -n '/^create_tunnel_user()/,/^}/p' "$script" | grep -n -E 'sshd -t$|sshd -T -C user=lab-tunnel|systemctl reload sshd|> "\$LAB/tunnel/.ssh/authorized_keys"' | cut -d: -f2- | sed -E 's/^ +//; s/^(effective=.*sshd -T).*/sshd -T/; s/^done > .*/write the key/' | tr '\n' '|')" \
  = 'sshd -t|sshd -T|systemctl reload sshd|write the key|'
check "commands run as a service user start from an empty environment" sh -c \
  "sed -n '/^as_user()/,/^}/p' '$script' | grep -q 'runuser -u \"\$user\" -- env -i HOME='"

echo "--- the units start each service as its own user, on loopback only"
for name in as gateway mcp model tools public; do
  unit="/etc/systemd/system/lab-$name.service"
  check "lab-$name runs as lab-$name with no new privileges" sh -c \
    "grep -qx 'User=lab-$name' $unit && grep -qx 'NoNewPrivileges=yes' $unit"
done
start_from_unit() {
  local name="$1" file="$2" user folder command
  user="$(sed -n 's/^User=//p' "/etc/systemd/system/lab-$name.service")"
  folder="$(sed -n 's/^WorkingDirectory=//p' "/etc/systemd/system/lab-$name.service")"
  command="$(sed -n 's/^ExecStart=\(..*\)/\1/p' "$file" | tail -n 1)"
  # A unit's environment file is optional; the public folder's service has none.
  runuser -u "$user" -- sh -c "cd '$folder' && set -a && { [ ! -r '$LAB/$name/service.env' ] || . '$LAB/$name/service.env'; } && \
    set +a && umask 077 && PYTHONDONTWRITEBYTECODE=1 exec $command" > "$work/$name.log" 2>&1 &
}
for name in model gateway tools mcp public; do start_from_unit "$name" "/etc/systemd/system/lab-$name.service"; done
up() { curl --fail --silent --max-time 3 "$@" > /dev/null; }
for _ in $(seq 1 20); do
  up --cacert "$LAB/public/mcp-ca.pem" https://127.0.0.1:8083/health && \
    up --cacert "$LAB/public/gateway-ca.pem" https://127.0.0.1:8082/health && up http://127.0.0.1:8765/health && \
    up http://127.0.0.1:8767/health && up http://127.0.0.1:8090/as-ca.pem && break
  sleep 1
done
check "the mock model answers" up http://127.0.0.1:8765/health
check "the model gateway answers with its own certificate" up --cacert "$LAB/public/gateway-ca.pem" https://127.0.0.1:8082/health
check "the MCP gateway answers with its own certificate" up --cacert "$LAB/public/mcp-ca.pem" https://127.0.0.1:8083/health
check "listeners are exactly five, all on 127.0.0.1" test "$(ss -ltnH | awk '{print $4}' | sort | tr '\n' ' ')" \
  = "127.0.0.1:8082 127.0.0.1:8083 127.0.0.1:8090 127.0.0.1:8765 127.0.0.1:8767 "
for pair in model:8765 gateway:8082 tools:8767 mcp:8083 public:8090; do
  name="${pair%%:*}"
  # The socket's owner by number. In a container the socket tool cannot name the process.
  holder="$(ss -ltneH | grep "127.0.0.1:${pair##*:} " | grep -o 'uid:[0-9]*' | cut -d: -f2)"
  check "port ${pair##*:} is held by lab-$name" test "${holder:-0}" = "$(id -u "lab-$name")"
done

echo "--- the public folder's service hands out the four certificate files and nothing else"
for name in as gateway keycloak mcp; do
  check "it serves $name-ca.pem as it is on disk" sh -c \
    "curl --fail --silent --max-time 3 http://127.0.0.1:8090/$name-ca.pem | cmp -s - '$LAB/public/$name-ca.pem'"
done
check "its listing names exactly those four" test \
  "$(curl --silent --max-time 3 http://127.0.0.1:8090/ | grep -o 'href="[^"]*"' | sort | tr '\n' ' ')" \
  = 'href="as-ca.pem" href="gateway-ca.pem" href="keycloak-ca.pem" href="mcp-ca.pem" '
refuse "it does not reach outside its folder" curl --fail --silent --max-time 3 --path-as-is \
  http://127.0.0.1:8090/../as/keys/signing.key

echo "--- the tunnel user's key and the SSH server's settings are exactly the expected ones"
# One line per Mac, each exactly the expected line: the same limits on every key.
sed -e "s|$TUNNEL_PUBLIC_KEY|<the tunnel key>|" -e "s|${TUNNEL_PUBLIC_KEY_2:-no second key}|<the tunnel key>|" \
  "$LAB/tunnel/.ssh/authorized_keys" > "$work/authorized_keys"
for _ in $(seq "$MACS"); do cat "$EXPECTED/authorized_keys"; done > "$work/expected_keys"
same "the key's options, one line for each Mac" "$work/authorized_keys" "$work/expected_keys"
check "the key file holds each Mac's key once and no other" test \
  "$(cut -d' ' -f2- "$LAB/tunnel/.ssh/authorized_keys")" = "$(printf '%s\n' "$TUNNEL_PUBLIC_KEY" "$TUNNEL_PUBLIC_KEY_2" | sed '/^$/d')"
check "the authorization server holds each Mac's public client key and no other" test \
  "$("$REPO/.venv/bin/python" -c 'import json,sys; keys=json.load(open(sys.argv[1]))["keys"]; print(*[k["kid"] for k in keys], *sorted({f for k in keys for f in k}))' "$LAB/as/keys/exchange-client-jwks.json")" \
  = "$([ "$MACS" = 2 ] && echo 'rehearsal rehearsal-2' || echo rehearsal) alg e kid kty n use"
if [ "$MACS" = 2 ]; then
  check "and it holds the two keys that were given, in order" test \
    "$("$REPO/.venv/bin/python" -c 'import json,sys; print(*[k["n"] for k in json.load(open(sys.argv[1]))["keys"]])' "$LAB/as/keys/exchange-client-jwks.json")" \
    = "$modulus $modulus_2"
else
  check "with one Mac, the registered file is the given file, byte for byte" cmp "$LAB/as/keys/exchange-client-jwks.json" "$work/public.json"
fi
same "the SSH server's settings for the tunnel user" /etc/ssh/sshd_config.d/60-lab-tunnel.conf "$EXPECTED/60-lab-tunnel.conf"
check "the key file belongs to the tunnel user alone" test "$(stat -c '%a %U' "$LAB/tunnel/.ssh/authorized_keys")" = "600 lab-tunnel"
check "the settings can be changed by root alone" test "$(stat -c '%a %U' /etc/ssh/sshd_config.d/60-lab-tunnel.conf)" = "644 root"
refuse "the administrator account accepts no key" test -s /home/ec2-user/.ssh/authorized_keys

echo "--- the two unused services are gone"
refuse "EC2 Instance Connect is not installed" rpm -q ec2-instance-connect
refuse "nor its policy package" rpm -q ec2-instance-connect-selinux
refuse "the Systems Manager agent is not installed" rpm -q amazon-ssm-agent
refuse "Instance Connect's programs and user are gone" sh -c "ls /opt/aws/bin/eic_* || id ec2-instance-connect"
refuse "no file of the SSH server's names a program for keys" grep -rEqi '^[[:space:]]*AuthorizedKeysCommand[[:space:]]' /etc/ssh
for account in "" lab-tunnel ec2-user root; do
  check "the SSH server asks no program for keys${account:+, for $account}" sh -c \
    "sshd -T \${1:+-C user=\$1,host=localhost,addr=127.0.0.1} 2> /dev/null | grep -qx 'authorizedkeyscommand none'" sh "$account"
done
refuse "nothing runs under the agent's name or its worker's" pgrep -f '(^|/)([a]mazon-ssm-agent|[s]sm-agent-worker)( |$)'
check "the SSH server itself, marked as a dependency, was not taken with them" rpm -q openssh-server
# The two stops that the removal working makes unreachable here, held as text.
# shellcheck disable=SC2016  # the dollar signs are part of the text looked for
check "set-up stops if either package is still installed" sh -c \
  "sed -n '/^remove_unused_services()/,/^}/p' '$REPO/deploy/aws/host-setup.sh' | grep -A2 -F 'if rpm -q \"\$package\" > /dev/null 2>&1; then' | grep -c '      exit 1' | grep -qx 1"
# shellcheck disable=SC2016
check "and if the agent is still running" sh -c \
  "sed -n '/^remove_unused_services()/,/^}/p' '$REPO/deploy/aws/host-setup.sh' | grep -A2 -F 'if pgrep -f \"\$agent\" > /dev/null; then' | grep -qx '    exit 1'"
# shellcheck disable=SC2016
check "and if the server would ask a program for keys for the administrator, before the key is written" test \
  "$(sed -n '/^create_tunnel_user()/,/^}/p' "$REPO/deploy/aws/host-setup.sh" | grep -n -E 'grep -qx "authorizedkeyscommand none"; then|^    exit 1|systemctl reload sshd' | tail -n 3 | cut -d: -f2- | sed -E 's/^ +//; s/^if .*/the check/' | tr '\n' '|')" \
  = 'the check|exit 1|systemctl reload sshd|'

echo "--- the SSH server would apply the settings to the tunnel user"
effective="$(sshd -T -C user=lab-tunnel,host=localhost,addr=127.0.0.1 2> /dev/null)"
for wanted in "allowtcpforwarding local" "permitopen 127.0.0.1:8080 127.0.0.1:8081 127.0.0.1:8082 127.0.0.1:8083 127.0.0.1:8090" \
    "permitlisten none" "permittty no" "permittunnel no" "x11forwarding no" "allowagentforwarding no" \
    "allowstreamlocalforwarding no" "forcecommand /sbin/nologin" "authenticationmethods publickey" \
    "authorizedkeyscommand none"; do
  check "in effect: $wanted" sh -c "printf '%s\n' \"\$1\" | grep -qx \"\$2\"" sh "$effective" "$wanted"
done

echo "--- against a running SSH server: what the tunnel key can and cannot do"
# The key the probes use: the first Mac's, and in turn the second's when there is one.
KEY="$work/tunnel"
SSH_PORT=2222
PORT=19000
ssh_options=(-p "$SSH_PORT" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=no
  -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=5)
# Stop every SSH client and server, the per-connection processes included, so that
# nothing opened under one set of limits is still there under the next.
stop_ssh() {
  pkill -x ssh
  pkill -f 'sshd-session'
  pkill -f '^sshd: '
  pkill -x sshd
  sleep 1
  # The brackets keep each pattern from matching this check's own command line.
  refuse "no SSH client or connection is left over" sh -c "pgrep -x ssh || pgrep -f '[s]shd-session' || pgrep -f '^[s]shd: '"
}
start_sshd() {
  stop_ssh
  mkdir -p /run/sshd
  /usr/sbin/sshd -p "$SSH_PORT" -o ListenAddress=127.0.0.1 -E "$work/sshd.log"
  sleep 1
}
# reaches KEY TARGET-PORT [https]: open a forward with the key on a local port never
# used before, and say whether anything at all answered through it. Every target
# here answers when asked directly, so no answer means the forward was refused.
reaches() {
  local key="$1" target="$2" scheme="${3:-http}" code client
  PORT=$((PORT + 1))
  ssh -i "$key" "${ssh_options[@]}" -N -L "127.0.0.1:$PORT:127.0.0.1:$target" lab-tunnel@127.0.0.1 &
  client=$!
  sleep 2
  code="$(curl --silent --insecure --max-time 4 --output /dev/null --write-out '%{http_code}' "$scheme://127.0.0.1:$PORT/health")"
  kill "$client" 2> /dev/null
  wait "$client" 2> /dev/null
  [ "$code" != 000 ]
}
answers_directly() {
  [ "$(curl --silent --insecure --max-time 4 --output /dev/null --write-out '%{http_code}' "$1")" != 000 ]
}
# listens_back: ask for a forward back toward the Mac and say whether the server opened the port.
listens_back() {
  local client result
  PORT=$((PORT + 1))
  ssh -i "$KEY" "${ssh_options[@]}" -N -R "127.0.0.1:$PORT:127.0.0.1:8090" lab-tunnel@127.0.0.1 &
  client=$!
  sleep 2
  ss -ltnH | grep -q "127.0.0.1:$PORT "
  result=$?
  kill "$client" 2> /dev/null
  wait "$client" 2> /dev/null
  return "$result"
}
socket_back() {
  local client result
  PORT=$((PORT + 1))
  ssh -i "$KEY" "${ssh_options[@]}" -N -R "/tmp/back.$PORT.sock:127.0.0.1:8090" lab-tunnel@127.0.0.1 &
  client=$!
  sleep 2
  test -S "/tmp/back.$PORT.sock"
  result=$?
  kill "$client" 2> /dev/null
  wait "$client" 2> /dev/null
  return "$result"
}
# With a time limit: a key that is given a shell would otherwise leave these waiting for ever.
runs_command() { timeout 15 ssh -i "$KEY" "${ssh_options[@]}" lab-tunnel@127.0.0.1 id 2> /dev/null | grep -q 'uid='; }
gets_terminal() { echo id | timeout 15 ssh -i "$KEY" "${ssh_options[@]}" -tt lab-tunnel@127.0.0.1 2> /dev/null | grep -q 'uid='; }
reaches_ssh_server() {
  ssh -i "$KEY" "${ssh_options[@]}" -W "127.0.0.1:$SSH_PORT" lab-tunnel@127.0.0.1 < /dev/null 2> /dev/null | grep -q 'SSH-2'
}
check "asked directly, the mock model, the tool server and the public folder all answer" sh -c \
  "$(declare -f answers_directly); answers_directly http://127.0.0.1:8765/health && \
   answers_directly http://127.0.0.1:8767/health && answers_directly http://127.0.0.1:8090/health"

# The two limits, kept aside so that each can be taken away.
cp -p "$LAB/tunnel/.ssh/authorized_keys" "$work/key-with-options"
cp -p /etc/ssh/sshd_config.d/60-lab-tunnel.conf "$work/server-settings"
limits() {
  if [ "$1" = yes ]; then
    cp -p "$work/key-with-options" "$LAB/tunnel/.ssh/authorized_keys"
  else
    printf '%s\n' "$TUNNEL_PUBLIC_KEY" "$TUNNEL_PUBLIC_KEY_2" | sed '/^$/d' > "$LAB/tunnel/.ssh/authorized_keys"
  fi
  if [ "$2" = yes ]; then
    cp -p "$work/server-settings" /etc/ssh/sshd_config.d/60-lab-tunnel.conf
  else
    rm -f /etc/ssh/sshd_config.d/60-lab-tunnel.conf
  fi
  usermod -s "$3" lab-tunnel > /dev/null 2>&1
  start_sshd
}
tunnel_checks() {
  local with="$1"
  check "$with: the tunnel key forwards to the public folder's port" reaches "$KEY" 8090
  check "$with: and to the model gateway's" reaches "$KEY" 8082 https
  refuse "$with: no forward to the mock model, a port not on the list" reaches "$KEY" 8765
  refuse "$with: no forward to the tool server either" reaches "$KEY" 8767
  refuse "$with: no way through to the SSH server itself" reaches_ssh_server
  refuse "$with: no command" runs_command
  refuse "$with: no terminal" gets_terminal
  refuse "$with: no port opened back toward the Mac" listens_back
  refuse "$with: a key the host was never given gets nowhere" reaches "$work/stranger" 8090
  if [ "$MACS" = 2 ] && [ "$KEY" = "$work/tunnel" ]; then
    KEY="$work/second" tunnel_checks "$with, the second Mac's key"
  fi
}

limits yes yes /sbin/nologin
check "the SSH server accepts its settings and starts" sh -c "sshd -t && ss -ltnH | grep -q '127.0.0.1:$SSH_PORT '"
tunnel_checks "both limits"
refuse "both limits: no socket file made on the host" socket_back

# With neither limit, and a shell, the same probes must show the opposite. If they
# did not, the refusals above would prove nothing.
limits no no /bin/bash
check "control, no limits: the mock model is reachable" reaches "$KEY" 8765
if [ "$MACS" = 2 ]; then
  check "control, no limits: the second Mac's key reaches the mock model too" reaches "$work/second" 8765
else
  refuse "with one Mac, the second key was never installed and gets nowhere" reaches "$work/second" 8090
fi
check "control, no limits: the SSH server itself is reachable" reaches_ssh_server
check "control, no limits: a command runs" runs_command
check "control, no limits: a port is opened back toward the Mac" listens_back
check "control, no limits: a socket file is made on the host" socket_back

# Each limit on its own, and with the shell given back, so that the limit is what
# refuses and not the missing shell.
limits yes no /bin/bash
tunnel_checks "the key's options alone, and a shell"
limits no yes /bin/bash
tunnel_checks "the server's settings alone, and a shell"
refuse "the server's settings alone, and a shell: no socket file made on the host" socket_back
# One thing only the server's settings stop: see the README.
limits yes no /sbin/nologin
check "known: the key's options alone do not stop a socket file being made" socket_back

limits yes yes /sbin/nologin
stop_ssh
same "the key's options are back as set up" "$LAB/tunnel/.ssh/authorized_keys" "$work/key-with-options"
same "the server's settings are back as set up" /etc/ssh/sshd_config.d/60-lab-tunnel.conf "$work/server-settings"
check "the tunnel user has no shell again" test "$(getent passwd lab-tunnel | cut -d: -f7)" = /sbin/nologin
rm -f /tmp/back.*.sock

echo "--- the rule that keeps the AWS role to the gateway's user"
gateway_uid="$(id -u lab-gateway)"
expected="-A OUTPUT -d 169.254.169.254/32 -m owner --uid-owner 0 -j ACCEPT
-A OUTPUT -d 169.254.169.254/32 -m owner --uid-owner $gateway_uid -j ACCEPT
-A OUTPUT -d 169.254.169.254/32 -j REJECT --reject-with icmp-port-unreachable"
rules() { iptables -S OUTPUT | grep 169.254; }
# The whole rule set, so a rule that names no address cannot hide.
all_rules="-P INPUT ACCEPT
-P FORWARD ACCEPT
-P OUTPUT ACCEPT
-N DOCKER-USER
$expected
-A DOCKER-USER -d 169.254.169.254/32 -j REJECT --reject-with icmp-port-unreachable"
check "before the script runs there are no rules" test "$(iptables -S | tr '\n' ' ')" = "-P INPUT ACCEPT -P FORWARD ACCEPT -P OUTPUT ACCEPT "
check "the rule script runs" bash "$LAB/role-guard.sh"
check "three rules, in order: root, the gateway's user, then refuse" test "$(rules)" = "$expected"
iptables -N DOCKER-USER
bash "$LAB/role-guard.sh" && bash "$LAB/role-guard.sh"
check "run again with Docker's chain present: exactly these rules and no other" test "$(iptables -S)" = "$all_rules"
iptables -F OUTPUT
iptables -F DOCKER-USER
bash "$LAB/role-guard.sh"
check "after a restart's clean slate, one run restores exactly them" test "$(iptables -S)" = "$all_rules"

echo "--- the switch to Bedrock"
model="us.anthropic.claude-haiku-4-5-20251001-v1:0 anthropic.claude-haiku-4-5-20251001-v1:0"
routes="$LAB/gateway/bedrock-routes.json"
dropin=/etc/systemd/system/lab-gateway.service.d
# shellcheck disable=SC2086  # the two model words are separate arguments on purpose
{
  # Wherever the rehearsal runs, there must be no identity document to find: a
  # continuous-integration runner once had an address that served one.
  iptables -I OUTPUT 1 -d 169.254.169.254 -j REJECT
  refuse "no identity document, no switch" bash deploy/aws/use-bedrock.sh prepare $model us-east-1
  iptables -D OUTPUT -d 169.254.169.254 -j REJECT
  refuse "a space in the model is refused" env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare 'bad id' x us-east-1
  # Only the script's own character check stands between this one and the unit file.
  refuse "a shell character in the model is refused" env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare 'a;b' 'a;b' us-east-1
  refuse "a made-up Region for the host itself is refused" env LAB_ACCOUNT=000000000000 LAB_REGION=bogus \
    bash deploy/aws/use-bedrock.sh prepare $model us-east-1
  refuse "a made-up account is refused" env LAB_ACCOUNT='not an account' LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare $model us-east-1
  refuse "a made-up Region is refused" env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare $model not-a-region
  # A model called directly, so that the two words in the wrong order would read as a model and its one Region.
  check "the two words in the wrong order are refused" usage_only env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh tool-use prepare anthropic.claude-lab us-east-1
  check "a word given twice is refused" usage_only env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare tool-use tool-use anthropic.claude-lab us-east-1
  check "a word written as an option is refused" usage_only env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare --tool-use anthropic.claude-lab us-east-1
  check "a word where a Region belongs is refused" usage_only env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare $model prepare
  refuse "none of those left a routes file or changed the unit" sh -c "test -e '$routes' || test -e '$dropin'"
  check "the documented case is accepted" env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare $model us-east-1 us-east-2 us-west-2
}
check "the routes file belongs to the gateway's user alone" test "$(stat -c '%a %U' "$routes")" = "600 lab-gateway"
check "it names the profile and the model in three Regions" test "$(grep -c 'arn:aws:bedrock' "$routes")" = 4
refuse "without the word tool-use the route is text only" grep -q tool_use "$routes"
# shellcheck disable=SC2086  # the two model words are separate arguments on purpose
check "with the word tool-use the switch is accepted" env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
  bash deploy/aws/use-bedrock.sh prepare tool-use $model us-east-1 us-east-2 us-west-2
check "and the route can carry tool calls" grep -q '"tool_use"' "$routes"
check "the routes file still belongs to the gateway's user alone" test "$(stat -c '%a %U' "$routes")" = "600 lab-gateway"
check "the changed start command can be altered by root alone" test "$(stat -c '%a %U' "$dropin/bedrock.conf")" = "644 root"
same "the changed start command is the gateway's own, plus the backend and the routes file" \
  "$dropin/bedrock.conf" "$EXPECTED/bedrock.conf"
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
