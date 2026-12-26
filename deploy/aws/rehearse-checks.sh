#!/bin/bash
# The checks of rehearse.sh. Runs inside the container, as root, with the repository
# at /opt/lab/repo. Every line it prints starts with "ok" or "FAILED".
# REHEARSE_MACS is 1 (the default) or 2: with 2, a second Mac's keys are given too.
# REHEARSE_ROLE is all (the default: everything on one host), identity or gateway.
# With a role, the caller gives what a host of that role is given: for identity,
# REHEARSE_GATEWAY_ADDRESS; for gateway, IDENTITY_PIECES, the message of an
# identity host as the stack hands it over. rehearse.sh does this for the two
# hosts together.
set -uo pipefail
MACS="${REHEARSE_MACS:-1}"
ROLE="${REHEARSE_ROLE:-all}"
# What differs between the three: the services, the files in the service folders
# and how many are secret, the public files, the ports a laptop's key may reach,
# and two ports for the probes: an HTTPS service on the list, and what answers off it.
case "$ROLE" in
  all)
    WORDS="" SERVICES="as gateway mcp model tools" folders="as gateway mcp model tools keycloak tunnel"
    FILES=25 SECRETS=12 PUBLIC_FILES="as-ca.pem gateway-ca.pem keycloak-ca.pem mcp-ca.pem"
    TUNNEL_PORTS="8080 8081 8082 8083 8090" TLS_PORT=8082 OFF_LIST="8765 8767" ;;
  identity)
    WORDS=identity SERVICES="as" folders="as keycloak tunnel link"
    FILES=14 SECRETS=5 PUBLIC_FILES="as-ca.pem keycloak-ca.pem link-key.pub"
    TUNNEL_PORTS="8080 8081 8090" TLS_PORT=8081 OFF_LIST="8765" ;;
  gateway)
    WORDS=gateway SERVICES="gateway mcp model tools" folders="gateway mcp model tools tunnel link"
    FILES=15 SECRETS=8 PUBLIC_FILES="as-ca.pem gateway-ca.pem mcp-ca.pem"
    TUNNEL_PORTS="8082 8083 8090" TLS_PORT=8082 OFF_LIST="8765 8767" ;;
  *) echo "REHEARSE_ROLE is all, identity or gateway" >&2; exit 1 ;;
esac
has() {
  case " $SERVICES " in
    *" $1 "*) return 0 ;;
    *) return 1 ;;
  esac
}
# Every user the set-up makes here, and every unit.
USERS="$SERVICES tunnel public"
UNITS="$SERVICES public role-guard"
if [ "$ROLE" != all ]; then
  USERS="$USERS link"
fi
if [ "$ROLE" = identity ]; then
  UNITS="$UNITS link"
fi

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

# A fixed place, so that the checks of the two hosts together find this run's logs.
work=/root/rehearsal
mkdir -m 700 "$work" || exit 1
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
# A role's expected file where it has one of its own, and the one host's where the two are the same.
expected_for() {
  if [ -e "$EXPECTED/$ROLE/$1" ]; then echo "$EXPECTED/$ROLE/$1"; else echo "$EXPECTED/$1"; fi
}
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
if [ "$ROLE" = all ]; then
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
fi
if [ "$ROLE" = identity ]; then
  GATEWAY_ADDRESS="${REHEARSE_GATEWAY_ADDRESS:-10.89.250.3}"
  export GATEWAY_ADDRESS
  echo "--- a gateway address that is not one private IPv4 address is refused, before anything is made"
  identity() { env CLIENT_PUBLIC_KEY="$CLIENT" GATEWAY_ADDRESS="$1" bash deploy/aws/host-setup.sh identity prepare; }
  refuse "no gateway address at all" identity ""
  refuse "a public address" identity 8.8.8.8
  refuse "a name" identity gateway.internal
  refuse "an address with a number over 255" identity 10.0.0.256
  refuse "an address with a leading zero, which is a name to the SSH client" identity 10.08.1.1
  refuse "an address with an SSH option after it" identity "10.0.0.5 -oProxyCommand=id"
  refuse "an address with a user in front of it" identity "root@10.0.0.5"
  refuse "two addresses on two lines" identity "$(printf '10.0.0.5\n10.0.0.6')"
  refuse "none of those created a user, a folder or an environment" sh -c \
    "id lab-as || id lab-link || id lab-tunnel || test -e '$LAB/as' || test -e '$LAB/link' || test -e '$LAB/public' || test -e '$REPO/.venv'"
fi
if [ "$ROLE" = gateway ]; then
  : "${IDENTITY_PIECES:?Give IDENTITY_PIECES, the base64 of the message of an identity host}"
  export IDENTITY_PIECES
  # The two pieces in it, for these checks to compare with. Set-up unpacks its own.
  piece() { printf '%s' "$IDENTITY_PIECES" | base64 --decode | python3 -c 'import json, sys; print(json.load(sys.stdin)["pieces"].split("|")[int(sys.argv[1])])' "$1"; }
  LINK_PUBLIC_KEY="$(piece 0)"
  AS_CA="$(piece 1)"
  # message TEXT: the base64 of that text, which is how the stack hands a message over.
  message() { printf '%s' "$1" | base64 -w0; }
  # packed KEY CA: a well-formed message with these two pieces, whatever they hold.
  packed() { python3 -c 'import base64, json, sys; print(base64.b64encode(json.dumps({"pieces": sys.argv[1] + "|" + sys.argv[2]}, separators=(",", ":")).encode()).decode())' "$1" "$2"; }
  given() { env IDENTITY_PIECES="$1" bash deploy/aws/host-setup.sh gateway prepare; }
  echo "--- a message of the wrong form is refused, before anything is made"
  good="$LINK_PUBLIC_KEY|$AS_CA"
  check "control: the pieces packed here are the message that was given" test "$(packed "$LINK_PUBLIC_KEY" "$AS_CA")" = "$IDENTITY_PIECES"
  # Refused, and as a message of the wrong form: the last line it prints is that
  # refusal's. A later check would refuse most of these too, so a plain refusal
  # would not show that this one is there.
  not_a_message() {
    local out
    if out="$(given "$1" 2>&1)"; then return 1; fi
    [ "$(printf '%s\n' "$out" | tail -n 1)" = "The identity pieces parameter is not the message of an identity host" ]
  }
  refuse "no message at all" given ""
  check "a message that is not base64" not_a_message "{\"pieces\":\"$good\"}"
  check "base64 with a line break in it" not_a_message "$(printf '%s' "$IDENTITY_PIECES" | fold -w 76)"
  check "base64 of text that is not JSON" not_a_message "$(message "$good")"
  check "the pieces under another name" not_a_message "$(message "{\"parts\":\"$good\"}")"
  check "a second name beside the pieces" not_a_message "$(message "{\"pieces\":\"$good\",\"more\":\"x\"}")"
  check "the pieces twice" not_a_message "$(message "{\"pieces\":\"x|y\",\"pieces\":\"$good\"}")"
  check "a list in place of the text" not_a_message "$(message "{\"pieces\":[\"$LINK_PUBLIC_KEY\",\"$AS_CA\"]}")"
  check "the message inside a list" not_a_message "$(message "[{\"pieces\":\"$good\"}]")"
  check "no bar between the pieces" not_a_message "$(message "{\"pieces\":\"$LINK_PUBLIC_KEY $AS_CA\"}")"
  check "a third piece" not_a_message "$(message "{\"pieces\":\"$good|$AS_CA\"}")"
  check "a third piece that is empty" not_a_message "$(message "{\"pieces\":\"$good|\"}")"
  check "nothing before the bar" not_a_message "$(message "{\"pieces\":\"|$AS_CA\"}")"
  check "nothing after the bar" not_a_message "$(message "{\"pieces\":\"$LINK_PUBLIC_KEY|\"}")"
  check "a message of more than 8,000 characters" not_a_message "$(packed "$LINK_PUBLIC_KEY" "$AS_CA$(head -c 8000 /dev/zero | tr '\0' A)")"
  check "a line break inside the pieces" not_a_message "$(packed "$LINK_PUBLIC_KEY" "$(printf '%s\nx' "$AS_CA")")"
  check "a tab after the key" not_a_message "$(packed "$(printf '%s\t' "$LINK_PUBLIC_KEY")" "$AS_CA")"
  echo "--- a link key or a certificate authority of the wrong form is refused, before anything is made"
  # A throwaway certificate and key, for what must not be taken as the certificate authority.
  openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=throwaway -keyout "$work/throwaway.key" \
    -out "$work/throwaway.pem" 2> /dev/null
  gateway() { given "$(packed "$1" "$2")"; }
  link_body="$(printf '%s' "$LINK_PUBLIC_KEY" | cut -d' ' -f2)"
  refuse "no link key at all" gateway "" "$AS_CA"
  refuse "a link key with a quote in its comment" gateway "ssh-ed25519 $link_body a\"b" "$AS_CA"
  refuse "a link key with options in front of it" gateway "pty $LINK_PUBLIC_KEY" "$AS_CA"
  refuse "two link keys on two lines" gateway "$(printf '%s\n' "$LINK_PUBLIC_KEY"; cat "$work/stranger.pub")" "$AS_CA"
  refuse "a link key of another kind" gateway "ssh-rsa $link_body" "$AS_CA"
  refuse "no certificate authority at all" gateway "$LINK_PUBLIC_KEY" ""
  refuse "one that is not base64" gateway "$LINK_PUBLIC_KEY" "not base64!"
  refuse "text that is not a certificate" gateway "$LINK_PUBLIC_KEY" "$(printf 'not a certificate\n' | base64 -w0)"
  refuse "two certificates" gateway "$LINK_PUBLIC_KEY" "$(cat "$work/throwaway.pem" "$work/throwaway.pem" | base64 -w0)"
  refuse "a certificate followed by a private key" gateway "$LINK_PUBLIC_KEY" \
    "$(cat "$work/throwaway.pem" "$work/throwaway.key" | base64 -w0)"
  refuse "a private key alone" gateway "$LINK_PUBLIC_KEY" "$(base64 -w0 "$work/throwaway.key")"
  refuse "a certificate with a line of text before it" gateway "$LINK_PUBLIC_KEY" \
    "$( (echo "a line"; cat "$work/throwaway.pem") | base64 -w0)"
  refuse "a certificate whose inside is not one" gateway "$LINK_PUBLIC_KEY" \
    "$(printf -- '-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n' | base64 -w0)"
  refuse "a certificate cut short" gateway "$LINK_PUBLIC_KEY" \
    "$( (head -n 5 "$work/throwaway.pem"; echo '-----END CERTIFICATE-----') | base64 -w0)"
  # Four things with a certificate's outline that are not a certificate authority.
  relabelled() { sed -e '1s/.*/-----BEGIN CERTIFICATE-----/' -e '$s/.*/-----END CERTIFICATE-----/' "$1" | base64 -w0; }
  openssl req -new -key "$work/throwaway.key" -subj /CN=throwaway -out "$work/throwaway.csr" 2> /dev/null
  openssl rsa -in "$work/throwaway.key" -pubout -out "$work/throwaway.pub.pem" 2> /dev/null
  # A key of its own and the authority's name: only the signature tells it from one that signs itself.
  openssl req -new -newkey rsa:2048 -nodes -keyout "$work/throwaway-leaf.key" -subj /CN=throwaway \
    -out "$work/throwaway-leaf.csr" 2> /dev/null
  openssl x509 -req -in "$work/throwaway-leaf.csr" -CA "$work/throwaway.pem" -CAkey "$work/throwaway.key" \
    -CAcreateserial -days 1 -out "$work/throwaway-leaf.pem" 2> /dev/null
  # The same certificate with one letter of its fourth line changed.
  awk 'NR == 4 { c = substr($0, 10, 1); $0 = substr($0, 1, 9) (c == "A" ? "B" : "A") substr($0, 11) } { print }' \
    "$work/throwaway.pem" > "$work/throwaway-damaged.pem"
  check "the four are made, and the damaged one differs from the good one" sh -c \
    "test -s '$work/throwaway.csr' -a -s '$work/throwaway.pub.pem' -a -s '$work/throwaway-leaf.pem' && ! cmp -s '$work/throwaway.pem' '$work/throwaway-damaged.pem'"
  refuse "a certificate request called a certificate" gateway "$LINK_PUBLIC_KEY" "$(relabelled "$work/throwaway.csr")"
  refuse "a public key called a certificate" gateway "$LINK_PUBLIC_KEY" "$(relabelled "$work/throwaway.pub.pem")"
  refuse "a certificate that another one signed, as a server's is" gateway "$LINK_PUBLIC_KEY" "$(base64 -w0 "$work/throwaway-leaf.pem")"
  refuse "a certificate with one damaged letter" gateway "$LINK_PUBLIC_KEY" "$(base64 -w0 "$work/throwaway-damaged.pem")"
  refuse "none of those created a user, a folder or an environment" sh -c \
    "id lab-gateway || id lab-link || id lab-tunnel || test -e '$LAB/gateway' || test -e '$LAB/link' || test -e '$LAB/public' || test -e '$REPO/.venv'"
fi

echo "--- as on the AWS image, before set-up: the two unused services are there"
check "EC2 Instance Connect and the Systems Manager agent are installed" rpm -q ec2-instance-connect amazon-ssm-agent
check "the SSH server asks Instance Connect's program for keys" sh -c \
  "sshd -T 2> /dev/null | grep -qx 'authorizedkeyscommand /opt/aws/bin/eic_run_authorized_keys %u %f'"
check "something runs under the agent's name" pgrep -f '(^|/)[a]mazon-ssm-agent( |$)'
check "and under its worker's" pgrep -f '(^|/)[s]sm-agent-worker( |$)'

echo "--- set-up, first half"
# shellcheck disable=SC2086  # no word or one word, on purpose
if CLIENT_PUBLIC_KEY="$CLIENT" bash deploy/aws/host-setup.sh $WORDS prepare > "$work/setup.log" 2>&1; then
  ok "host-setup.sh ${WORDS:+$WORDS }prepare finishes"
else
  bad "host-setup.sh ${WORDS:+$WORDS }prepare finishes"
  tail -n 20 "$work/setup.log"
  echo "FAILED  1 or more checks; stopping, the rest depend on the set-up"
  exit 1
fi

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
check "exactly the $FILES expected files, each checked for owner and mode" test "$count" = "$FILES"
check "$SECRETS of them are secret" test "$(printf '%s\n' "$secret_files" | wc -l)" = "$SECRETS"
for name in $folders; do
  check "the $name folder is closed to others" test "$(stat -c '%a %U' "$LAB/$name")" = "700 $(owner_of "$name")"
done
if has as; then
  check "the signing key exists" test -s "$LAB/as/keys/signing.key"
fi
if [ "$ROLE" = identity ]; then
  echo "--- an identity host has no gateway, no mock and nothing of theirs"
  for name in gateway mcp model tools; do
    refuse "no user, folder or unit for $name" sh -c \
      "id lab-$name || test -e '$LAB/$name' || test -e /etc/systemd/system/lab-$name.service"
  done
  check "the link's private key is there, and its public half beside it" test -s "$LAB/link/.ssh/link.key" -a -s "$LAB/link/.ssh/link.key.pub"
  refuse "the link has recorded no host yet" test -e "$LAB/link/.ssh/known_hosts"
fi
if [ "$ROLE" = gateway ]; then
  echo "--- a gateway host has no authorization server, no Keycloak, no Docker and no signing key"
  refuse "no user, folder or unit for the authorization server" sh -c \
    "id lab-as || test -e '$LAB/as' || test -e /etc/systemd/system/lab-as.service"
  refuse "no folder for Keycloak" test -e "$LAB/keycloak"
  refuse "Docker is not installed, nor its compose plugin" sh -c \
    "rpm -q docker || test -e /usr/local/lib/docker/cli-plugins/docker-compose"
  refuse "no signing key and no client key file anywhere" sh -c \
    "find / -xdev \\( -name signing.key -o -name exchange-client-jwks.json \\) -not -path '$REPO/*' | grep -q ."
  refuse "no private key for the link: this host only accepts it" sh -c "find '$LAB/link' -name '*.key' | grep -q ."
fi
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
for name in $USERS; do
  check "lab-$name has no login shell" test "$(getent passwd "lab-$name" | cut -d: -f7)" = /sbin/nologin
  refuse "lab-$name is named in no sudo rule and no privileged group" sh -c \
    "grep -rqs 'lab-' /etc/sudoers /etc/sudoers.d || id -nG lab-$name | grep -Eqw 'wheel|docker|root'"
done

echo "--- no service user can open another's folder"
for a in $USERS; do
  # First that the probe works at all: each user can list and write in its own folder.
  # The public folder's user has none of its own.
  [ "$a" = public ] || check "lab-$a can list and write in its own folder" runuser -u "lab-$a" -- \
    sh -c "ls '$LAB/$a' && touch '$LAB/$a/probe' && rm '$LAB/$a/probe'"
  for b in $folders; do
    [ "$a" = "$b" ] && continue
    refuse "lab-$a cannot list $b" runuser -u "lab-$a" -- ls "$LAB/$b"
  done
done
for name in $USERS; do
  for place in "$REPO/components" "$REPO/deploy/aws" "$LAB/public" "$LAB" /etc/systemd/system /etc/ssh/sshd_config.d; do
    refuse "lab-$name cannot write to $place" runuser -u "lab-$name" -- touch "$place/probe"
  done
  refuse "lab-$name cannot change the rule script" runuser -u "lab-$name" -- sh -c "echo >> '$LAB/role-guard.sh'"
done

echo "--- the public folder holds its public files and nothing private"
check "exactly these: $PUBLIC_FILES" test "$(find "$LAB/public" -type f | sort | xargs -n1 basename | tr '\n' ' ')" \
  = "$PUBLIC_FILES "
if [ "$ROLE" = identity ]; then
  check "link-key.pub is the public half of the link's key" cmp "$LAB/public/link-key.pub" "$LAB/link/.ssh/link.key.pub"
  check "and is one plain public SSH key" grep -Eqx 'ssh-ed25519 [A-Za-z0-9+/=]+ lab-link' "$LAB/public/link-key.pub"
  check "and is the only line of the file" test "$(wc -l < "$LAB/public/link-key.pub")" = 1
fi
if [ "$ROLE" = gateway ]; then
  check "as-ca.pem is the certificate authority that was given, byte for byte" sh -c \
    "printf '%s' '$AS_CA' | base64 --decode | cmp -s - '$LAB/public/as-ca.pem'"
  check "and everyone may read it, as the gateways' two users must" test "$(stat -c '%a %U' "$LAB/public/as-ca.pem")" = "644 root"
fi
refuse "no private key in the public folder" grep -rq "PRIVATE" "$LAB/public"
refuse "no link out of the public folder" sh -c "find '$LAB/public' -type l | grep -q ."

if has gateway; then
  echo "--- the two shared secrets pair up and differ"
  secret() { cut -d= -f2 "$LAB/$1/service.env"; }
  check "gateway and model hold the same one" test "$(secret gateway)" = "$(secret model)"
  check "MCP gateway and tool server hold the same one" test "$(secret mcp)" = "$(secret tools)"
  refuse "the two secrets are different" test "$(secret gateway)" = "$(secret mcp)"
  for name in gateway mcp; do
    check "the $name secret is 43 characters of random text" sh -c "printf '%s' '$(secret "$name")' | grep -Eqx '[A-Za-z0-9_-]{43}'"
  done
fi

echo "--- the policies are exactly the expected ones"
if has as; then
  same "the exchange policy: the two synthetic subjects, the lab's one client and target" \
    "$LAB/as/exchange-policy.json" "$EXPECTED/exchange-policy.json"
fi
if has mcp; then
  check "the tool policy gives the mock both tools, and allows the first user lab_echo only and the second lab_add as well" \
    test "$(cat "$LAB/mcp/tool-policy.json")" \
    = '{"servers": {"mock": ["lab_echo", "lab_add"]}, "tools": {"synthetic-gateway-subject-01": ["lab_echo"], "synthetic-gateway-subject-02": ["lab_echo", "lab_add"]}}'
fi

echo "--- the generated units and the rule script are exactly the expected ones"
# Any change to a service's command line, user or protections shows up here as a difference.
# To accept a change on purpose, change the file under deploy/aws/expected with it.
for name in $UNITS; do
  generated="/etc/systemd/system/lab-$name.service"
  if [ "$name" = link ]; then
    # The one thing in a unit that differs from run to run: the address the tunnel dials.
    check "the tunnel's unit dials the address that was given, and it is the last word of its command" test \
      "$(sed -n 's/^ExecStart=//p' "$generated" | awk '{print $NF}')" = "lab-link@$GATEWAY_ADDRESS"
    sed "s|lab-link@$GATEWAY_ADDRESS\$|lab-link@<the gateway address>|" "$generated" > "$work/lab-link.service"
    generated="$work/lab-link.service"
  fi
  same "lab-$name.service" "$generated" "$(expected_for "lab-$name.service")"
done
same "role-guard.sh" "$LAB/role-guard.sh" "$(expected_for role-guard.sh)"
check "no other lab unit and no drop-in exists" test \
  "$(find /etc/systemd/system -name 'lab-*' | sort | xargs -n1 basename | tr '\n' ' ')" \
  = "$(for name in $UNITS; do echo "lab-$name.service"; done | sort | tr '\n' ' ')"

if [ "$ROLE" = all ]; then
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
fi

echo "--- the units start each service as its own user, on loopback only"
for name in $UNITS; do
  [ "$name" = role-guard ] && continue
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
up() { curl --fail --silent --max-time 3 "$@" > /dev/null; }
if has gateway; then
  for name in model gateway tools mcp; do start_from_unit "$name" "/etc/systemd/system/lab-$name.service"; done
fi
start_from_unit public /etc/systemd/system/lab-public.service
if [ "$ROLE" = identity ]; then
  # The authorization server asks Keycloak for its description and its public keys
  # as it starts, and Keycloak cannot run in this container. A stand-in answers
  # those two questions, under the certificate the set-up made for Keycloak and as
  # the user that owns it, with a throwaway key.
  openssl genrsa -out "$work/standin.pem" 2048 2> /dev/null
  hex="$(openssl rsa -in "$work/standin.pem" -noout -modulus 2> /dev/null | cut -d= -f2)"
  modulus_3="$(printf '%b' "$(printf '%s' "$hex" | sed 's/../\\x&/g')" | url64)"
  runuser -u ec2-user -- "$REPO/.venv/bin/python" - "$LAB/keycloak/tls/server.pem" "$LAB/keycloak/tls/server.key" \
    "$modulus_3" > "$work/keycloak-standin.log" 2>&1 <<'PY' &
import http.server
import json
import ssl
import sys
from urllib.parse import urlsplit

import lab_addresses

base = lab_addresses.KEYCLOAK
pages = {
    urlsplit(base).path + "/.well-known/openid-configuration":
        {"issuer": base, "jwks_uri": base + "/protocol/openid-connect/certs"},
    urlsplit(base).path + "/protocol/openid-connect/certs":
        {"keys": [{"kty": "RSA", "n": sys.argv[3], "e": "AQAB", "kid": "stand-in", "alg": "RS256", "use": "sig"}]},
}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        page = pages.get(self.path)
        body = json.dumps(page).encode() if page else b""
        self.send_response(200 if page else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


server = http.server.HTTPServer((urlsplit(base).hostname, urlsplit(base).port), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(sys.argv[1], sys.argv[2])
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
PY
  keycloak="https://127.0.0.1:8080/realms/claude-security-lab"
  for _ in $(seq 1 20); do
    up --cacert "$LAB/public/keycloak-ca.pem" "$keycloak/.well-known/openid-configuration" && break
    sleep 1
  done
  check "the stand-in for Keycloak answers under Keycloak's certificate" up --cacert "$LAB/public/keycloak-ca.pem" \
    "$keycloak/protocol/openid-connect/certs"
  start_from_unit as /etc/systemd/system/lab-as.service
fi
ready() {
  up http://127.0.0.1:8090/as-ca.pem || return 1
  if has as && [ "$ROLE" != all ]; then
    up --cacert "$LAB/public/as-ca.pem" https://127.0.0.1:8081/.well-known/oauth-authorization-server || return 1
  fi
  if has gateway; then
    up --cacert "$LAB/public/mcp-ca.pem" https://127.0.0.1:8083/health && \
      up --cacert "$LAB/public/gateway-ca.pem" https://127.0.0.1:8082/health && up http://127.0.0.1:8765/health && \
      up http://127.0.0.1:8767/health || return 1
  fi
}
for _ in $(seq 1 20); do
  ready && break
  sleep 1
done
case "$ROLE" in
  identity) listeners="127.0.0.1:8080 127.0.0.1:8081 127.0.0.1:8090 " holders="as:8081 public:8090" ;;
  *) listeners="127.0.0.1:8082 127.0.0.1:8083 127.0.0.1:8090 127.0.0.1:8765 127.0.0.1:8767 "
     holders="model:8765 gateway:8082 tools:8767 mcp:8083 public:8090" ;;
esac
if has gateway; then
  check "the mock model answers" up http://127.0.0.1:8765/health
  check "the model gateway answers with its own certificate" up --cacert "$LAB/public/gateway-ca.pem" https://127.0.0.1:8082/health
  check "the MCP gateway answers with its own certificate" up --cacert "$LAB/public/mcp-ca.pem" https://127.0.0.1:8083/health
fi
if [ "$ROLE" = identity ]; then
  check "the authorization server starts from its unit's command and answers with its own certificate" \
    up --cacert "$LAB/public/as-ca.pem" https://127.0.0.1:8081/.well-known/oauth-authorization-server
  check "and names itself as the issuer the gateways expect" sh -c \
    "curl --silent --max-time 3 --cacert '$LAB/public/as-ca.pem' https://127.0.0.1:8081/.well-known/oauth-authorization-server | grep -q '\"issuer\": *\"https://127.0.0.1:8081\"'"
fi
# On a network of its own, Docker gives a container a name service at 127.0.0.11.
# It is Docker's, not the host's, and is left out.
check "listeners are exactly these, all on 127.0.0.1: $listeners" test \
  "$(ss -ltnH | awk '{print $4}' | grep -v '^127\.0\.0\.11:' | sort | tr '\n' ' ')" = "$listeners"
for pair in $holders; do
  name="${pair%%:*}"
  # The socket's owner by number. In a container the socket tool cannot name the process.
  holder="$(ss -ltneH | grep "127.0.0.1:${pair##*:} " | grep -o 'uid:[0-9]*' | cut -d: -f2)"
  check "port ${pair##*:} is held by lab-$name" test "${holder:-0}" = "$(id -u "lab-$name")"
done

echo "--- the public folder's service hands out the public files and nothing else"
for name in $PUBLIC_FILES; do
  check "it serves $name as it is on disk" sh -c \
    "curl --fail --silent --max-time 3 http://127.0.0.1:8090/$name | cmp -s - '$LAB/public/$name'"
done
check "its listing names exactly those" test \
  "$(curl --silent --max-time 3 http://127.0.0.1:8090/ | grep -o 'href="[^"]*"' | sort | tr '\n' ' ')" \
  = "$(for name in $PUBLIC_FILES; do echo "href=\"$name\""; done | sort | tr '\n' ' ')"
refuse "it does not reach outside its folder" curl --fail --silent --max-time 3 --path-as-is \
  http://127.0.0.1:8090/../tunnel/.ssh/authorized_keys

echo "--- the tunnel user's key and the SSH server's settings are exactly the expected ones"
# One line per Mac, each exactly the expected line: the same limits on every key.
sed -e "s|$TUNNEL_PUBLIC_KEY|<the tunnel key>|" -e "s|${TUNNEL_PUBLIC_KEY_2:-no second key}|<the tunnel key>|" \
  "$LAB/tunnel/.ssh/authorized_keys" > "$work/authorized_keys"
for _ in $(seq "$MACS"); do cat "$(expected_for authorized_keys)"; done > "$work/expected_keys"
same "the key's options, one line for each Mac" "$work/authorized_keys" "$work/expected_keys"
check "the key file holds each Mac's key once and no other" test \
  "$(cut -d' ' -f2- "$LAB/tunnel/.ssh/authorized_keys")" = "$(printf '%s\n' "$TUNNEL_PUBLIC_KEY" "$TUNNEL_PUBLIC_KEY_2" | sed '/^$/d')"
if has as; then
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
fi
same "the SSH server's settings for the tunnel user" /etc/ssh/sshd_config.d/60-lab-tunnel.conf "$(expected_for 60-lab-tunnel.conf)"
check "the key file belongs to the tunnel user alone" test "$(stat -c '%a %U' "$LAB/tunnel/.ssh/authorized_keys")" = "600 lab-tunnel"
check "the settings can be changed by root alone" test "$(stat -c '%a %U' /etc/ssh/sshd_config.d/60-lab-tunnel.conf)" = "644 root"
refuse "the administrator account accepts no key" test -s /home/ec2-user/.ssh/authorized_keys

echo "--- the two unused services are gone"
refuse "EC2 Instance Connect is not installed" rpm -q ec2-instance-connect
refuse "nor its policy package" rpm -q ec2-instance-connect-selinux
refuse "the Systems Manager agent is not installed" rpm -q amazon-ssm-agent
refuse "Instance Connect's programs and user are gone" sh -c "ls /opt/aws/bin/eic_* || id ec2-instance-connect"
refuse "no file of the SSH server's names a program for keys" grep -rEqi '^[[:space:]]*AuthorizedKeysCommand[[:space:]]' /etc/ssh
for account in "" lab-tunnel ec2-user root $([ "$ROLE" = all ] || echo lab-link); do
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
for wanted in "allowtcpforwarding local" "permitopen$(for port in $TUNNEL_PORTS; do printf ' 127.0.0.1:%s' "$port"; done)" \
    "permitlisten none" "permittty no" "permittunnel no" "x11forwarding no" "allowagentforwarding no" \
    "allowstreamlocalforwarding no" "forcecommand /sbin/nologin" "authenticationmethods publickey" \
    "authorizedkeyscommand none"; do
  check "in effect: $wanted" sh -c "printf '%s\n' \"\$1\" | grep -qx \"\$2\"" sh "$effective" "$wanted"
done

echo "--- against a running SSH server: what the tunnel key can and cannot do"
# The key the probes use: the first Mac's, and in turn the second's when there is one.
KEY="$work/tunnel"
# The user the probes sign in as.
WHO=lab-tunnel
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
  ssh -i "$key" "${ssh_options[@]}" -N -L "127.0.0.1:$PORT:127.0.0.1:$target" "$WHO@127.0.0.1" &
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
  ssh -i "$KEY" "${ssh_options[@]}" -N -R "127.0.0.1:$PORT:127.0.0.1:8090" "$WHO@127.0.0.1" &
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
  ssh -i "$KEY" "${ssh_options[@]}" -N -R "/tmp/back.$PORT.sock:127.0.0.1:8090" "$WHO@127.0.0.1" &
  client=$!
  sleep 2
  test -S "/tmp/back.$PORT.sock"
  result=$?
  kill "$client" 2> /dev/null
  wait "$client" 2> /dev/null
  return "$result"
}
# With a time limit: a key that is given a shell would otherwise leave these waiting for ever.
runs_command() { timeout 15 ssh -i "$KEY" "${ssh_options[@]}" "$WHO@127.0.0.1" id 2> /dev/null | grep -q 'uid='; }
gets_terminal() { echo id | timeout 15 ssh -i "$KEY" "${ssh_options[@]}" -tt "$WHO@127.0.0.1" 2> /dev/null | grep -q 'uid='; }
reaches_ssh_server() {
  ssh -i "$KEY" "${ssh_options[@]}" -W "127.0.0.1:$SSH_PORT" "$WHO@127.0.0.1" < /dev/null 2> /dev/null | grep -q 'SSH-2'
}
if [ "$ROLE" = identity ]; then
  # An identity host has nothing listening off the list. Something is put there,
  # so that "no forward to a port off the list" is tried against a port that answers.
  runuser -u nobody -- "$REPO/.venv/bin/python" -m http.server 8765 --bind 127.0.0.1 --directory /usr/share/licenses \
    > /dev/null 2>&1 &
  sleep 2
fi
for port in $OFF_LIST 8090; do
  check "asked directly, port $port answers" answers_directly "http://127.0.0.1:$port/health"
done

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
  local with="$1" port
  check "$with: the tunnel key forwards to the public folder's port" reaches "$KEY" 8090
  check "$with: and to port $TLS_PORT, an HTTPS service on the list" reaches "$KEY" "$TLS_PORT" https
  for port in $OFF_LIST; do
    refuse "$with: no forward to port $port, which answers and is not on the list" reaches "$KEY" "$port"
  done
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
check "control, no limits: port 8765, off the list, is reachable" reaches "$KEY" 8765
if [ "$MACS" = 2 ]; then
  check "control, no limits: the second Mac's key reaches port 8765 too" reaches "$work/second" 8765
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

if [ "$ROLE" = gateway ]; then
  echo "--- the link user's key and the SSH server's settings are exactly the expected ones"
  link_keys="$LAB/link/.ssh/authorized_keys"
  link_settings=/etc/ssh/sshd_config.d/61-lab-link.conf
  sed "s|$LINK_PUBLIC_KEY|<the link key>|" "$link_keys" > "$work/link_keys"
  same "the link key's options" "$work/link_keys" "$(expected_for link-authorized_keys)"
  check "the key file holds the identity host's key once and no other" test "$(cut -d' ' -f2- "$link_keys")" = "$LINK_PUBLIC_KEY"
  same "the SSH server's settings for the link user" "$link_settings" "$(expected_for 61-lab-link.conf)"
  check "the key file belongs to the link user alone" test "$(stat -c '%a %U' "$link_keys")" = "600 lab-link"
  check "the settings can be changed by root alone" test "$(stat -c '%a %U' "$link_settings")" = "644 root"
  effective="$(sshd -T -C user=lab-link,host=localhost,addr=127.0.0.1 2> /dev/null)"
  for wanted in "allowtcpforwarding remote" "permitlisten 127.0.0.1:8081" "permitopen none" "gatewayports no" \
      "permittty no" "permittunnel no" "x11forwarding no" "allowagentforwarding no" "allowstreamlocalforwarding no" \
      "forcecommand /sbin/nologin" "authenticationmethods publickey" "authorizedkeyscommand none"; do
    check "in effect for the link user: $wanted" sh -c "printf '%s\n' \"\$1\" | grep -qx \"\$2\"" sh "$effective" "$wanted"
  done
  # shellcheck disable=SC2016  # the dollar signs are part of the text looked for
  check "set-up stops if the server would not apply a setting to the link user, before the key is written" test \
    "$(sed -n '/^create_link_user()/,/^}/p' "$REPO/deploy/aws/host-setup.sh" | grep -n -E 'grep -qx "\$wanted"; then|^      exit 1|systemctl reload sshd|> "\$LAB/link/.ssh/authorized_keys"' | cut -d: -f2- | sed -E 's/^ +//; s/^if .*/the check/; s/.*> .*/write the key/' | tr '\n' '|')" \
    = 'the check|exit 1|systemctl reload sshd|write the key|'

  echo "--- against a running SSH server: what the link key can and cannot do"
  # The identity host's private key is not on this host, and must not be. The probes
  # use a throwaway key, put in the identity host's place under the same options.
  ssh-keygen -q -t ed25519 -N '' -C rehearsal-link -f "$work/link"
  cp -p "$link_keys" "$work/link-as-set-up"
  cp -p "$link_settings" "$work/link-settings"
  link_options="$(cut -d' ' -f1 "$work/link-as-set-up")"
  WHO=lab-link
  KEY="$work/link"
  link_limits() {
    if [ "$1" = yes ]; then
      printf '%s %s\n' "$link_options" "$(cat "$work/link.pub")" > "$link_keys"
    else
      cat "$work/link.pub" > "$link_keys"
    fi
    if [ "$2" = yes ]; then
      cp -p "$work/link-settings" "$link_settings"
    else
      rm -f "$link_settings"
    fi
    usermod -s "$3" lab-link > /dev/null 2>&1
    start_sshd
  }
  # opens LISTEN PORT: ask the server for a listener, written as LISTEN, that leads
  # to the public folder's port, and say whether anything then listens on PORT.
  opens() {
    local client result
    ssh -i "$KEY" "${ssh_options[@]}" -N -R "$1:127.0.0.1:8090" "$WHO@127.0.0.1" &
    client=$!
    sleep 2
    ss -ltnH | awk '{print $4}' | grep -q ":$2\$"
    result=$?
    kill "$client" 2> /dev/null
    wait "$client" 2> /dev/null
    return "$result"
  }
  # carries: through that listener, what is at the far end answers.
  carries() {
    local client result
    ssh -i "$KEY" "${ssh_options[@]}" -N -R "127.0.0.1:8081:127.0.0.1:8090" "$WHO@127.0.0.1" &
    client=$!
    sleep 2
    curl --fail --silent --max-time 4 http://127.0.0.1:8081/as-ca.pem | cmp -s - "$LAB/public/as-ca.pem"
    result=$?
    kill "$client" 2> /dev/null
    wait "$client" 2> /dev/null
    return "$result"
  }
  on_loopback_only() {
    local client found
    ssh -i "$KEY" "${ssh_options[@]}" -N -R "127.0.0.1:8081:127.0.0.1:8090" "$WHO@127.0.0.1" &
    client=$!
    sleep 2
    found="$(ss -ltnH | awk '{print $4}' | grep ':8081$' | tr '\n' ' ')"
    kill "$client" 2> /dev/null
    wait "$client" 2> /dev/null
    [ "$found" = "127.0.0.1:8081 " ]
  }
  opens_as_stranger() { KEY="$work/stranger" opens 127.0.0.1:8081 8081; }
  opens_as_laptop() { WHO=lab-tunnel KEY="$work/tunnel" opens 127.0.0.1:8081 8081; }
  link_checks() {
    local with="$1"
    check "$with: the link key opens a listener on 127.0.0.1:8081" opens 127.0.0.1:8081 8081
    check "$with: on loopback only" on_loopback_only
    check "$with: and what connects there comes out at the far end" carries
    refuse "$with: no listener on another port" opens 127.0.0.1:8085 8085
    refuse "$with: none when the port is asked for on every address" opens 0.0.0.0:8081 8081
    refuse "$with: none when it is asked for by name" opens localhost:8081 8081
    refuse "$with: none when it is asked for with no address" opens 8081 8081
    refuse "$with: no forward out to the public folder's port" reaches "$KEY" 8090
    refuse "$with: nor to the model gateway" reaches "$KEY" 8082 https
    refuse "$with: nor to the mock model" reaches "$KEY" 8765
    refuse "$with: no way through to the SSH server itself" reaches_ssh_server
    refuse "$with: no command" runs_command
    refuse "$with: no terminal" gets_terminal
    refuse "$with: a key the host was never given gets nowhere" opens_as_stranger
  }
  PORT=19500

  link_limits yes yes /sbin/nologin
  check "the SSH server accepts both users' settings and starts" sh -c "sshd -t && ss -ltnH | grep -q '127.0.0.1:$SSH_PORT '"
  link_checks "both limits"
  refuse "both limits: no socket file made on the host" socket_back
  refuse "both limits: a laptop's tunnel key cannot open the link's listener" opens_as_laptop

  # With neither limit, and a shell, the same probes must show the opposite.
  link_limits no no /bin/bash
  check "control, no limits: a listener on another port opens" opens 127.0.0.1:8085 8085
  check "control, no limits: one asked for by name opens" opens localhost:8081 8081
  check "control, no limits: a forward out reaches the public folder's port" reaches "$KEY" 8090
  check "control, no limits: and the mock model" reaches "$KEY" 8765
  check "control, no limits: the SSH server itself is reachable" reaches_ssh_server
  check "control, no limits: a command runs" runs_command
  check "control, no limits: a socket file is made on the host" socket_back

  # Each limit on its own, with the shell given back, so that the limit is what refuses.
  link_limits yes no /bin/bash
  link_checks "the key's options alone, and a shell"
  link_limits no yes /bin/bash
  link_checks "the server's settings alone, and a shell"
  refuse "the server's settings alone, and a shell: no socket file made on the host" socket_back
  # One thing only the server's settings stop, as for a laptop's key: see the README.
  link_limits yes no /sbin/nologin
  check "known: the link key's options alone do not stop a socket file being made" socket_back

  link_limits yes yes /sbin/nologin
  stop_ssh
  cp -p "$work/link-as-set-up" "$link_keys"
  same "the link key's options are back as set up, with the identity host's key" "$link_keys" "$work/link-as-set-up"
  same "the server's settings are back as set up" "$link_settings" "$work/link-settings"
  check "the link user has no shell again" test "$(getent passwd lab-link | cut -d: -f7)" = /sbin/nologin
  rm -f /tmp/back.*.sock
fi

echo "--- the rule that keeps the AWS role to the gateway's user"
expected="-A OUTPUT -d 169.254.169.254/32 -m owner --uid-owner 0 -j ACCEPT"
in_order="three rules, in order: root, the gateway's user, then refuse"
if has gateway; then
  expected="$expected
-A OUTPUT -d 169.254.169.254/32 -m owner --uid-owner $(id -u lab-gateway) -j ACCEPT"
else
  # No gateway, no role: the address is root's alone.
  in_order="two rules, in order: root, then refuse"
fi
expected="$expected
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
check "$in_order" test "$(rules)" = "$expected"
iptables -N DOCKER-USER
bash "$LAB/role-guard.sh" && bash "$LAB/role-guard.sh"
check "run again with Docker's chain present: exactly these rules and no other" test "$(iptables -S)" = "$all_rules"
iptables -F OUTPUT
iptables -F DOCKER-USER
bash "$LAB/role-guard.sh"
check "after a restart's clean slate, one run restores exactly them" test "$(iptables -S)" = "$all_rules"

if has gateway; then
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
fi
if [ "$ROLE" = identity ]; then
  echo "--- no switch to Bedrock on a host without a model gateway"
  check "the switch says so and stops" test "$(env LAB_ACCOUNT=000000000000 LAB_REGION=us-east-1 \
    bash deploy/aws/use-bedrock.sh prepare anthropic.claude-lab anthropic.claude-lab us-east-1 2>&1)" \
    = "This host has no model gateway"
  refuse "and makes nothing" sh -c "test -e '$LAB/gateway' || test -e /etc/systemd/system/lab-gateway.service.d"
fi

echo
if [ "$ROLE" = all ]; then
  echo "Not shown by a container, and proven only on a live host: Keycloak and the"
  echo "authorization server starting, systemd running the units, the role's credentials"
  echo "really being refused, the stack's success signal, and Bedrock itself."
  echo
fi
# With a role, this is one host of two: rehearse.sh says when the whole has passed.
if [ "$FAILED" -eq 0 ]; then
  if [ "$ROLE" = all ]; then echo "REHEARSAL PASSED"; else echo "PASSED: the $ROLE host alone"; fi
else
  echo "REHEARSAL FAILED: $FAILED check(s)"
  exit 1
fi
