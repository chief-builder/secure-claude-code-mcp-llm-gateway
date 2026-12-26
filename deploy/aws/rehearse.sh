#!/bin/bash
# Rehearse the AWS hosts' set-up in local containers and check the rules it keeps.
# Needs Docker and git. Uses no AWS and creates nothing outside the containers.
#
#   bash deploy/aws/rehearse.sh
#
# It runs host-setup.sh and use-bedrock.sh in their "prepare" mode on Amazon Linux
# 2023, as root, exactly as a host would, and then rehearse-checks.sh looks at the
# result. What a container cannot show is listed at the end of the output.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# The tracked files as they are in the working tree, sent on standard input, so no
# folder has to be shared with Docker. The video is left out: nothing here needs it.
# A new file must be added to git first, and a tracked file that was deleted must be
# removed from git, or this stops with tar's message.
tree() { git ls-files -z | grep -zv '^docs/media/' | COPYFILE_DISABLE=1 tar --null -T - -cf -; }
# What a fresh container does with it.
UNPACK='set -euo pipefail
dnf install -y -q tar gzip > /dev/null
mkdir -p /opt/lab/repo
tar -xf - -C /opt/lab/repo 2>/dev/null'

# Everything on one host, twice, each in a fresh container: once as today's single
# Mac, where every generated file must be exactly the expected one, and once with a
# second Mac's keys.
for macs in 1 2; do
  echo "=== rehearsal with one host and $macs Mac(s)"
  tree | docker run --rm -i --cap-add NET_ADMIN -e REHEARSE_MACS="$macs" amazonlinux:2023 bash -c "$UNPACK"'
        exec bash /opt/lab/repo/deploy/aws/rehearse-checks.sh'
done

# The two hosts of decision 0007: two containers on a network of their own, one set
# up as each role, in the order a stack makes them. The identity host's two public
# pieces are carried to the gateway host, the tunnel between them is started from
# its unit's command, and the gateways fetch the authorization server's keys through it.
echo "=== rehearsal with two hosts: identity, then gateway"
NETWORK="lab-rehearsal-$$"
IDENTITY="lab-rehearsal-identity-$$"
GATEWAY="lab-rehearsal-gateway-$$"
CHECKS=/opt/lab/repo/deploy/aws
# Both containers end by themselves after an hour, and are removed when this
# script ends, however it ends.
remove() {
  docker rm --force "$IDENTITY" "$GATEWAY" > /dev/null || true
  docker network rm "$NETWORK" > /dev/null || true
}
trap remove EXIT
# Docker chooses the network's range, so two rehearsals on one machine do not
# collide. The gateway container exists before the identity host is set up, as an
# address does on AWS: the identity host is told where the gateway host will be.
docker network create "$NETWORK" > /dev/null
docker run --detach --name "$IDENTITY" --network "$NETWORK" --cap-add NET_ADMIN amazonlinux:2023 sleep 3600 > /dev/null
docker run --detach --name "$GATEWAY" --network "$NETWORK" --cap-add NET_ADMIN amazonlinux:2023 sleep 3600 > /dev/null
GATEWAY_ADDRESS="$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$GATEWAY")"
tree | docker exec -i "$IDENTITY" bash -c "$UNPACK"
tree | docker exec -i "$GATEWAY" bash -c "$UNPACK"
# must "what must be true" command...: a check made from out here. The first that fails ends the rehearsal.
must() {
  local what="$1"
  shift
  if "$@" > /dev/null 2>&1; then
    echo "ok      $what"
  else
    echo "FAILED  $what"
    echo "REHEARSAL FAILED"
    exit 1
  fi
}
on_gateway() { docker exec "$GATEWAY" bash "$CHECKS/rehearse-pair-checks.sh" "$1"; }

echo "--- the identity host, made first"
docker exec -e REHEARSE_ROLE=identity -e REHEARSE_GATEWAY_ADDRESS="$GATEWAY_ADDRESS" "$IDENTITY" \
  bash "$CHECKS/rehearse-checks.sh"

echo "--- the gateway host, made second and given the identity host's message"
# The identity host builds its message with the line its start-up script has in
# template.yaml (a test holds the two to the same text). The stack keeps the
# message as JSON under the name it was sent with, and hands that to the gateway
# host in base64.
# shellcheck disable=SC2016  # the identity container's shell expands these
MESSAGE_LINE='pieces="$(cat /opt/lab/public/link-key.pub)|$(base64 -w 0 /opt/lab/public/as-ca.pem)"'
PIECES="$(docker exec "$IDENTITY" bash -c "$MESSAGE_LINE"'; printf "%s" "$pieces"')"
IDENTITY_PIECES="$(printf '{"pieces":"%s"}' "$PIECES" | docker exec -i "$IDENTITY" base64 -w 0)"
# With a second laptop's tunnel key, and no client key for it: a gateway host registers none.
docker exec -e REHEARSE_ROLE=gateway -e REHEARSE_MACS=2 -e IDENTITY_PIECES="$IDENTITY_PIECES" \
  "$GATEWAY" bash "$CHECKS/rehearse-checks.sh"

echo "--- the two together: nothing secret crossed"
docker exec "$IDENTITY" cat /root/rehearsal/secret-sums | docker exec -i "$GATEWAY" sh -c 'cat > /root/rehearsal/identity-sums'
on_gateway apart

# The tunnel, as the identity host's unit starts it, and a way to end it.
LINK_COMMAND="$(docker exec "$IDENTITY" sed -n 's/^ExecStart=//p' /etc/systemd/system/lab-link.service)"
link_up() {
  docker exec --detach "$IDENTITY" runuser -u lab-link -- sh -c "umask 077 && exec $LINK_COMMAND"
  for _ in $(seq 1 15); do
    if docker exec "$GATEWAY" sh -c "ss -ltnH | grep -q '127.0.0.1:8081 '"; then return 0; fi
    sleep 1
  done
  return 1
}
link_down() {
  docker exec "$IDENTITY" pkill -u lab-link -x ssh
  sleep 2
}
dialling() { docker exec "$IDENTITY" pgrep -u lab-link -x ssh; }

echo "--- the two together: before the tunnel is up"
docker exec "$GATEWAY" /usr/sbin/sshd
on_gateway down
echo "--- the two together: the tunnel up"
must "the identity host's unit command opens the tunnel" link_up
on_gateway up
must "the identity host recorded the gateway host's SSH key at this first contact" \
  docker exec "$IDENTITY" test -s /opt/lab/link/.ssh/known_hosts
echo "--- the two together: the tunnel down, and 65 seconds for the keys the gateways kept to run out"
link_down
sleep 65
on_gateway down
echo "--- the two together: the tunnel up again"
must "the same command opens it again, to the host it recorded" link_up
on_gateway up
echo "--- the two together: another machine at the gateway host's address"
link_down
# The same address with a different SSH key is what an impostor would be.
docker exec "$GATEWAY" sh -c 'pkill -x sshd; sleep 1; rm /etc/ssh/ssh_host_*; ssh-keygen -A > /dev/null; /usr/sbin/sshd'
# First that the machine is there and would take the link key: the same command,
# made to forget the key it recorded, gets through. Without this, a server that
# never started would look like a refusal.
RECORDED="$LINK_COMMAND"
LINK_COMMAND="${RECORDED/UserKnownHostsFile=\/opt\/lab\/link\/.ssh\/known_hosts/UserKnownHostsFile=\/dev\/null}"
must "the forgetful command differs from the unit's" test "$LINK_COMMAND" != "$RECORDED"
must "control: forgetting the recorded key, the same command opens the tunnel to the new machine" link_up
link_down
LINK_COMMAND="$RECORDED"
if link_up; then
  echo "FAILED  the tunnel opened to a machine with a different SSH key"
  echo "REHEARSAL FAILED"
  exit 1
fi
echo "ok      the identity host does not open the tunnel to a machine with a different SSH key"
if dialling > /dev/null 2>&1; then
  echo "FAILED  the refused connection is still there"
  echo "REHEARSAL FAILED"
  exit 1
fi
echo "ok      and the connection it refused has ended"
on_gateway closed

echo
echo "Not shown by containers, and proven only on live hosts: Keycloak itself (a"
echo "stand-in answered for it), systemd running the units and starting the tunnel"
echo "again when it ends, the role's credentials really being refused, the stack"
echo "carrying the public pieces from one host to the other, and Bedrock itself."
echo
echo "REHEARSAL PASSED: one host, and the two hosts together"
