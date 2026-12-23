#!/bin/bash
# Switch the model gateway on the lab's AWS host from the mock model to Amazon Bedrock.
# Run on the host, as root, after host-setup.sh has finished.
#
#   bash deploy/aws/use-bedrock.sh [tool-use] MODEL_ID FOUNDATION_MODEL REGION [REGION...]
#
# tool-use          let the route carry tool calls, which MCP mode needs; without
#                   this word the route is text only
# MODEL_ID          what the gateway asks Bedrock for: a model ID or an inference profile ID
# FOUNDATION_MODEL  the model behind it
# REGION...         every Region the request may be served from
#
# For a model called directly, give its ID twice and its one Region.
#
# Only the gateway changes: it gets a routes file, written as its own user, and is
# restarted with --backend bedrock. The host's role decides what it may really call;
# the routes file records what is intended.
set -euo pipefail
umask 077

LAB=/opt/lab
REPO="$LAB/repo"
ROUTES="$LAB/gateway/bedrock-routes.json"
UNIT=/etc/systemd/system/lab-gateway.service
MODE=all
if [ "${1:-}" = prepare ]; then
  # Write the files and stop: for a rehearsal where there is no systemd and no AWS.
  MODE=prepare
  shift
fi
TOOL_USE=no
if [ "${1:-}" = tool-use ]; then
  TOOL_USE=yes
  shift
fi

say() { echo "use-bedrock: $*"; }

usage() {
  echo "Usage, as root: bash use-bedrock.sh [tool-use] MODEL_ID FOUNDATION_MODEL REGION [REGION...]" >&2
  exit 1
}
if [ "$(id -u)" != 0 ] || [ "$#" -lt 3 ]; then
  usage
fi
# The two words come first and in that order. One found further on is a word out
# of place or given twice, and must not be taken for a model or a Region; nor must
# a word written as an option. A misspelt word cannot be told from a model's name.
for value in "$@"; do
  case "$value" in
    prepare|tool-use|-*) usage ;;
  esac
done
# On a host set up as an identity host there is no gateway to switch.
if ! id lab-gateway > /dev/null 2>&1; then
  echo "This host has no model gateway" >&2
  exit 1
fi
MODEL_ID="$1"
FOUNDATION_MODEL="$2"
shift 2
for value in "$MODEL_ID" "$FOUNDATION_MODEL" "$@"; do
  case "$value" in
    *[!A-Za-z0-9.:_-]*|"") echo "Unexpected character in: $value" >&2; exit 1 ;;
  esac
done

# Which account and Region this host is in, from the host's own identity document.
identity() {
  local token
  token="$(curl --fail --silent --max-time 4 -X PUT \
    -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' http://169.254.169.254/latest/api/token)"
  curl --fail --silent --max-time 4 -H "X-aws-ec2-metadata-token: $token" \
    http://169.254.169.254/latest/dynamic/instance-identity/document
}
if [ -z "${LAB_ACCOUNT:-}" ] || [ -z "${LAB_REGION:-}" ]; then
  document="$(identity)" || { echo "Could not read this host's identity document" >&2; exit 1; }
  LAB_ACCOUNT="$(printf '%s' "$document" | "$REPO/.venv/bin/python" -c 'import json,sys; print(json.load(sys.stdin)["accountId"])')"
  LAB_REGION="$(printf '%s' "$document" | "$REPO/.venv/bin/python" -c 'import json,sys; print(json.load(sys.stdin)["region"])')"
fi

say "writing the routes file as the gateway's user"
# The gateway's own loader checks the file, so a file it would refuse is never left in place.
# shellcheck disable=SC2016  # the inner shell expands these, on purpose
runuser -u lab-gateway -- env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 sh -c \
  'cd "$1" && umask 077 && exec "$2" - "$@"' sh "$REPO/components/gateway" "$REPO/.venv/bin/python" \
  "$ROUTES" "$TOOL_USE" "$LAB_ACCOUNT" "$LAB_REGION" "$MODEL_ID" "$FOUNDATION_MODEL" "$@" <<'PY'
import json
import os
import re
import sys
from pathlib import Path

from bedrock import validate_routes

# argv: "-", then the two the shell wrapper passes through, then ours.
routes_path, tool_use, account, region, model_id, foundation, *regions = sys.argv[3:]
place_form = re.compile(r"[a-z]{2}(-[a-z]+)+-[0-9]+")
if not re.fullmatch(r"[0-9]{12}", account) or not all(place_form.fullmatch(place) for place in [region, *regions]):
    raise SystemExit("use-bedrock: not an account number, or not a Region name")
arns = [f"arn:aws:bedrock:{place}::foundation-model/{foundation}" for place in regions]
if model_id != foundation:
    arns.insert(0, f"arn:aws:bedrock:{region}:{account}:inference-profile/{model_id}")
routes = {"lab-claude-text": {
    "region": region,
    "model_id": model_id,
    "resource_arns": arns,
    "capabilities": ["text_input", "text_output", "converse", "converse_stream"] + ["tool_use"] * (tool_use == "yes"),
    "max_output_tokens": 10000,
    "allowed_parameters": ["max_tokens", "stop_sequences"],
    "route_version": "lab-route-1",
}}
validate_routes(routes)
temporary = Path(routes_path + ".new")
temporary.write_text(json.dumps(routes, indent=2) + "\n")
os.replace(temporary, routes_path)
print("use-bedrock: route lab-claude-text ->", model_id, "in", region,
      "with tool use" if tool_use == "yes" else "text only")
PY

say "changing the gateway's start command"
command="$(sed -n 's/^ExecStart=//p' "$UNIT")"
case "$command" in
  *gateway.py*) ;;
  *) echo "The gateway's unit is not as host-setup.sh wrote it" >&2; exit 1 ;;
esac
install -d -m 755 "$UNIT.d"
cat > "$UNIT.d/bedrock.conf" <<CONF
[Service]
ExecStart=
ExecStart=$command --backend bedrock --bedrock-routes $ROUTES
CONF
chmod 644 "$UNIT.d/bedrock.conf"

if [ "$MODE" = prepare ]; then
  say "prepared; the gateway was not restarted"
  exit 0
fi

systemctl daemon-reload
systemctl restart lab-gateway
for _ in $(seq 1 20); do
  if curl --fail --silent --max-time 5 --cacert "$LAB/public/gateway-ca.pem" \
      https://127.0.0.1:8082/health > /dev/null 2>&1; then
    say "the gateway is up with the Bedrock backend"
    exit 0
  fi
  sleep 2
done
say "the gateway did not come up; its log follows"
journalctl --no-pager --lines 30 --unit lab-gateway || true
exit 1
