#!/bin/bash
# The checks of rehearse.sh that need the two hosts together. Runs inside the
# gateway host's container, as root, after rehearse-checks.sh has passed there.
# rehearse.sh starts and stops the tunnel from the identity host's container and
# calls this with one word, saying what must be true at that moment:
#
#   up      the tunnel is up: the gateways can fetch the authorization server's keys
#   down    the tunnel is down and the kept keys have run out: they cannot
#   apart   nothing secret of the identity host is on this one
#   closed  the tunnel was refused: nothing listens on its port
#
# Every line it prints starts with "ok" or "FAILED".
set -uo pipefail
LAB=/opt/lab
work=/root/rehearsal
FAILED=0
ok() { echo "ok      $1"; }
bad() { echo "FAILED  $1"; FAILED=$((FAILED + 1)); }
check() {
  local what="$1"
  shift
  if "$@" > /dev/null 2>&1; then ok "$what"; else bad "$what"; fi
}
refuse() {
  local what="$1"
  shift
  if "$@" > /dev/null 2>&1; then bad "$what"; else ok "$what"; fi
}

# A token nobody issued: the right shape, a key ID the authorization server never
# had, and no signature worth the name. A gateway reads its key ID and asks for
# that key before it looks at anything else, so its answer tells whether the
# keys could be fetched: "not a valid token" (401) if they could, "cannot check
# tokens now" (503) if they could not.
url64() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
TOKEN="$(printf '{"alg":"RS256","typ":"at+jwt","kid":"nobody-issued-this"}' | url64).$(printf '{}' | url64).AAAA"
# answer NAME URL: the status a gateway gives the made-up token.
answer() {
  curl --silent --max-time 10 --cacert "$LAB/public/$1-ca.pem" --output /dev/null --write-out '%{http_code}' \
    -X POST -H "Authorization: DPoP $TOKEN" -H 'Content-Type: application/json' --data '{}' "$2"
}
# How many times a gateway's log names the event.
logged() { grep -c "event=$2 " "$work/$1.log"; }
listening() { ss -ltnH | grep -q '127.0.0.1:8081 '; }
gateways="gateway:https://127.0.0.1:8082/v1/messages mcp:https://127.0.0.1:8083/mcp"

case "${1:-}" in
  up)
    check "something listens on 127.0.0.1:8081, the tunnel's end on this host" listening
    check "the SSH server holds that port, for the link user" sh -c \
      "ss -ltneH | grep '127.0.0.1:8081 ' | grep -q 'uid:$(id -u lab-link)'"
    check "through it, the authorization server answers under the certificate authority this host was given" \
      curl --fail --silent --max-time 5 --cacert "$LAB/public/as-ca.pem" \
      https://127.0.0.1:8081/.well-known/oauth-authorization-server
    refuse "and under no other: this host's own gateway certificate authority does not vouch for it" \
      curl --fail --silent --max-time 5 --cacert "$LAB/public/gateway-ca.pem" \
      https://127.0.0.1:8081/.well-known/oauth-authorization-server
    # A gateway that has just failed to fetch the keys waits five seconds before
    # it tries again (REFRESH_INTERVAL in components/gateway/gateway.py).
    sleep 6
    for pair in $gateways; do
      name="${pair%%:*}"
      before="$(logged "$name" authentication_failed)"
      check "the $name service fetched the keys and calls the made-up token invalid (401)" test "$(answer "$name" "${pair#*:}")" = 401
      check "and logs it as a failed authentication" test "$(logged "$name" authentication_failed)" = "$((before + 1))"
    done
    ;;
  down)
    refuse "nothing listens on 127.0.0.1:8081" listening
    for pair in $gateways; do
      name="${pair%%:*}"
      before="$(logged "$name" trust_unavailable)"
      check "the $name service cannot fetch the keys and says so (503)" test "$(answer "$name" "${pair#*:}")" = 503
      check "and logs trust_unavailable" test "$(logged "$name" trust_unavailable)" = "$((before + 1))"
    done
    ;;
  apart)
    # The identity host's secrets, as checksums, were put in this file by rehearse.sh.
    check "there are the identity host's five secrets to look for" test "$(wc -l < "$work/identity-sums")" = 5
    find / -xdev \( -path /proc -o -path /sys -o -path "$LAB/repo" -o -path "$LAB/python" \) -prune \
      -o -type f -size -64k -print0 2> /dev/null | xargs -0 sha256sum 2> /dev/null \
      | grep -F -f "$work/identity-sums" > "$work/identity-copies"
    refuse "none of them is anywhere on this host" test -s "$work/identity-copies"
    # The same search must be able to find something: one of this host's own secrets.
    sha256sum < "$LAB/gateway/dpop/nonce.key" | cut -d' ' -f1 > "$work/own-sum"
    check "control: the same search finds one of this host's own secrets" sh -c \
      "find '$LAB' -xdev -path '$LAB/repo' -prune -o -type f -size -64k -print0 | xargs -0 sha256sum | grep -q -F -f '$work/own-sum'"
    ;;
  closed)
    refuse "nothing listens on 127.0.0.1:8081" listening
    ;;
  *)
    echo "Usage: bash rehearse-pair-checks.sh up|down|apart|closed" >&2
    exit 1
    ;;
esac
if [ "$FAILED" -ne 0 ]; then
  echo "REHEARSAL FAILED: $FAILED check(s)"
  exit 1
fi
