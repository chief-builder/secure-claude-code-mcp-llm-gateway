#!/bin/bash
# Rehearse the AWS host's set-up in a local container and check the rules it keeps.
# Needs Docker and git. Uses no AWS and creates nothing outside the container.
#
#   bash deploy/aws/rehearse.sh
#
# It runs host-setup.sh and use-bedrock.sh in their "prepare" mode on Amazon Linux
# 2023, as root, exactly as the host would, and then rehearse-checks.sh looks at the
# result. What a container cannot show is listed at the end of the output.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# The tracked files as they are in the working tree, sent on standard input, so no
# folder has to be shared with Docker. The video is left out: nothing here needs it.
# A new file must be added to git first, and a tracked file that was deleted must be
# removed from git, or this stops with tar's message.
# Twice, each in a fresh container: once as today's single Mac, where every
# generated file must be exactly the expected one, and once with a second Mac's keys.
for macs in 1 2; do
  echo "=== rehearsal with $macs Mac(s)"
  git ls-files -z | grep -zv '^docs/media/' | COPYFILE_DISABLE=1 tar --null -T - -cf - \
    | docker run --rm -i --cap-add NET_ADMIN -e REHEARSE_MACS="$macs" amazonlinux:2023 bash -c '
        set -euo pipefail
        dnf install -y -q tar gzip > /dev/null
        mkdir -p /opt/lab/repo
        tar -xf - -C /opt/lab/repo 2>/dev/null
        exec bash /opt/lab/repo/deploy/aws/rehearse-checks.sh'
done
