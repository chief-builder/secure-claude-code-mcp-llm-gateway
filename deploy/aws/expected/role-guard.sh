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
