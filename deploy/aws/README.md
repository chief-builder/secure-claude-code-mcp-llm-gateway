# The lab's servers on AWS

This folder puts the whole server side of the lab on two short-lived AWS hosts.
The **identity host** runs Keycloak and the authorization server and holds the
token signing key. The **gateway host** runs the model gateway, the MCP gateway,
the mock model and the mock tool server, and is the only one with the AWS role
that may call Bedrock
([decision 0007](../../workflow/decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)).
The Mac then runs only Claude Code, the broker and the signer, and reaches the
services through SSH tunnels.

No component code changes. Every service listens on its host's own `127.0.0.1`,
and the tunnels make the same addresses and ports work on the Mac. The Mac's SSH
key can open those tunnels and do nothing else on either host.
[What moves to AWS and what stays](../../docs/concepts/servers-on-aws.md) explains
the idea with a diagram.

> **This costs money and creates real AWS resources.** Expect about 10 cents an
> hour while the two hosts run. Each turns itself off after 3 hours, but a host
> that is off still costs a few cents a day for its disk. Only
> [deleting the stack](#6-delete-everything) removes them. Do that step every time.
>
> **One sitting for each pair of hosts.** A host that has turned itself off is
> not started again: the lab's AWS user may not start it, and Keycloak would not
> come back. Plan to do every step, and anything optional, before the three
> hours are up, counted from the identity host's first start, and make new hosts
> for the next sitting.

> **The steps for two hosts have not been run on AWS yet.** Until release 0.19.0
> this guide made one host, and that is what was last run, on 2026-12-19; the
> [guide as it was then](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/blob/v0.19.0/deploy/aws/README.md)
> is the one to follow for steps known to work. What is proven of the two hosts:
> their set-up, together, in containers, and a
> [trial on AWS](../../workflow/releases/0.20.0/two-host-stack/trial/README.md#result)
> of the way one host hands its public pieces to the next.
> [When each part was last run](#when-each-part-was-last-run) has every date and
> its record.

The steps, in order:

1. [Make the session's keys on the Mac](#1-make-the-sessions-keys-on-the-mac).
2. [Create the hosts](#2-create-the-hosts). Expect about twenty minutes; it has not been timed.
3. [Check the hosts' identities](#3-check-the-hosts-identities).
4. [Open the tunnels](#4-open-the-tunnels).
5. [Run Claude Code through the broker](#5-run-claude-code-through-the-broker).
6. [Delete everything](#6-delete-everything). Do this every time.

The gateway host's MCP gateway stands in front of the mock tool server only.
GitHub's tool server, which the local lab can add, is not set up there.

Optional parts have pages of their own, and each needs something done early:

| Page | What it adds | What it needs early |
|---|---|---|
| [A user made for the lab](lab-user.md) | An AWS user with only the permissions these steps need | Done once, before step 1 |
| [A second Mac](second-mac.md), or [a Windows laptop](README-windows.md) | A second person on the same hosts | Its public values, before step 2 |
| [A real model on Amazon Bedrock](bedrock.md) | Bedrock in place of the mock model, tool calls, and changing the models | The administrator's key from step 1; done between steps 5 and 6 |

[Changing the host scripts](maintaining.md) is for whoever changes a file in
this folder.

| File | What it is |
|---|---|
| [`template.yaml`](template.yaml) | The CloudFormation template: the two hosts, a firewall rule for each, the gateway host's AWS role, the place where the identity host's message arrives, and a key pair only when an administrator's key is given |
| [`host-setup.sh`](host-setup.sh) | What each host runs once at first start to create its keys and start its services, in one of [two roles](#the-two-roles-of-the-set-up-script). With no role it sets up everything on one host, which no stack uses any more |
| [`use-bedrock.sh`](use-bedrock.sh) | Run on the gateway host to switch the model gateway from the mock model to Amazon Bedrock, with or without tool use |
| [`operator-policy.json`](operator-policy.json) | The AWS permissions the person running these steps needs |
| [`host-boundary.json`](host-boundary.json) | The most the gateway host's AWS role may ever do, whatever its own policy says |
| [`rehearse.sh`](rehearse.sh), [`rehearse-checks.sh`](rehearse-checks.sh), [`rehearse-pair-checks.sh`](rehearse-pair-checks.sh) | A rehearsal of the set-up in local containers, with the rules it must keep: one host, and the two roles together |

## Before you start

You need what the [quickstart](../../docs/quickstart.md) needs on the Mac, except
Docker, plus:

- The AWS CLI, signed in as someone allowed to create the stack, with a Region
  set, in its profile or in the variable `AWS_REGION`. The hosts are made in
  that Region, and step 2 builds the gateway host's model permissions from it. Every
  run whose record names its Region was in `us-east-1`; no other is known to
  have been tried. The model in the examples is reached through an
  inference profile whose name starts with `us.`, which exists only in Regions
  in the United States; elsewhere, name a model your Region offers.
  [A user made for the lab](lab-user.md) keeps this apart from
  anything else in the account. The default network (VPC) of the Region must
  exist, with its default subnets: both hosts are made in one of them.
- The commit you want to run pushed to the public repository. Each host clones it.
- Ports 8080 to 8083, 8090 and 8091 free on the Mac. Stop the local lab if it is running.
- The quickstart's first step done once: `uv sync` in the repository root.

Run every block from the repository root unless it says otherwise.

## 1. Make the session's keys on the Mac

Two key pairs are made here, and only their public halves ever leave the Mac: an
SSH key for the tunnels, and the broker's client key. The SSH key can forward
three loopback ports on each host. It cannot run a command there or open a shell.

```sh
(
  set -eu
  repo="$PWD"
  lab_home="${LAB_HOME:-$HOME/secure-claude-lab}"
  mkdir -p -m 700 "$lab_home"
  aws_work="$(mktemp -d "$lab_home/aws.XXXXXX")"
  ssh-keygen -q -t ed25519 -N '' -C secure-claude-lab-tunnel -f "$aws_work/tunnel"
  mkdir "$aws_work/as-public" "$aws_work/ca"
  cd components/oauth-as
  uv run python lab_exchange.py init-client "$aws_work/exchanger" "$aws_work/as-public"
  printf 'export repo=%q\nexport aws_work=%q\n' "$repo" "$aws_work" > "$lab_home/aws.env"
  echo "Session keys created. Paths saved in $lab_home/aws.env"
)
```

In this terminal, and in every new one you open for the steps below, load the paths:

```sh
. "${LAB_HOME:-$HOME/secure-claude-lab}/aws.env"
```

By default nobody can sign in to either host as an administrator, which is what
you want for an ordinary run. Three things need one: [looking at a
host](#look-at-a-host), [the switch to Bedrock](bedrock.md) and
[reading why a creation failed](#if-creation-fails). Only if you plan one of them,
make a second key now. Its public half is then given to both hosts as well, and
whoever holds this key controls both:

```sh
ssh-keygen -q -t ed25519 -N '' -C secure-claude-lab-admin -f "$aws_work/admin"
```

## 2. Create the hosts

Name the Bedrock model the gateway host's role may call. In these steps the mock model
answers, so Bedrock is not called. Naming the model now makes the role ready for
[the switch to Bedrock](bedrock.md) later. Use the
ARNs of a model your account can use, separated by commas, for example an inference
profile and the model behind it. A model the Bedrock console lists is not always
one your account may call: AWS holds some models back from an account. Send the
model one word in the console first; if it answers there, it can be named here
([three that did not](../../workflow/releases/0.18.0/real-model-long-session/outcome.md#findings)).

```sh
region="${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region)}}"
account="$(aws sts get-caller-identity --query Account --output text)"
model_arns="arn:aws:bedrock:$region:$account:inference-profile/us.anthropic.claude-haiku-4-5-20251001-v1:0,arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku-4-5-20251001-v1:0"
echo "Model permissions are for Region: ${region:-NONE SET, stop here}"
```

The Region matters because an inference profile belongs to one Region, and the
gateway host asks for the profile of the Region it runs in. A role that names the
profile of another Region lets no request through. The line must print the
Region the hosts will be made in; without one, the block that writes the
parameters refuses.

Find the current Amazon Linux 2023 image:

```sh
image_id="$(aws ec2 describe-images --owners amazon \
  --filters 'Name=name,Values=al2023-ami-2023.*-kernel-6.1-x86_64' 'Name=state,Values=available' \
  --query 'sort_by(Images, &CreationDate)[-1].ImageId' --output text)"
echo "Image: $image_id"
```

Find the subnet both hosts are made in, and work out the address the gateway
host will have inside it. The identity host is made first and dials the gateway
host for the tunnel between the two, so it must be told that address before the
gateway host exists. The block takes the first default subnet and the 200th
address of its range:

```sh
subnet_id="$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true \
  --query 'sort_by(Subnets, &AvailabilityZone)[0].SubnetId' --output text)"
subnet_range="$(aws ec2 describe-subnets --subnet-ids "$subnet_id" \
  --query 'Subnets[0].CidrBlock' --output text)"
gateway_address="$(python3 -c 'import ipaddress, sys; print(ipaddress.ip_network(sys.argv[1])[200])' "$subnet_range")"
echo "Subnet: $subnet_id ($subnet_range) - the gateway host's address inside it: $gateway_address"
```

The line must show a subnet (`subnet-…`), its range and an address inside that
range. If something else in the account already has that address, the stack
fails when it makes the gateway host and removes what it made.

Write the parameters. All of them are public: your address, the public keys, the
commit, the model, the image, the subnet and the gateway host's address in it.

```sh
cd "$repo"
uv run python - "$aws_work" "$(curl --silent --fail https://checkip.amazonaws.com)" \
  "$(git rev-parse HEAD)" "$model_arns" "$image_id" "$subnet_id" "$gateway_address" <<'PY'
import base64
import json
import re
import sys
from pathlib import Path

work, address, commit, models = Path(sys.argv[1]), sys.argv[2].strip(), sys.argv[3], sys.argv[4]
(work / "parameters.json").unlink(missing_ok=True)
if not all(re.fullmatch(r"arn:aws:bedrock:[a-z0-9*-]+:(:foundation-model|[0-9]{12}:[a-z-]+)/[\w.:-]+", part) for part in models.split(",")):
    raise SystemExit("Not a list of Bedrock ARNs with a Region and an account: run the block that sets model_arns")
values = {
    "OwnerAddress": f"{address}/32",
    "TunnelPublicKey": (work / "tunnel.pub").read_text().strip(),
    "AdminPublicKey": (work / "admin.pub").read_text().strip() if (work / "admin.pub").exists() else "",
    "ClientPublicKey": base64.b64encode((work / "as-public" / "exchange-client-jwks.json").read_bytes()).decode(),
    "SecondAddress": "", "SecondTunnelPublicKey": "", "SecondClientPublicKey": "",
    "Commit": commit,
    "ModelArns": models,
    "ImageId": sys.argv[5],
    "SubnetId": sys.argv[6],
    "GatewayAddress": sys.argv[7],
}
if not re.fullmatch(r"subnet-[0-9a-f]+", values["SubnetId"]) or not re.fullmatch(r"([0-9]{1,3}\.){3}[0-9]{1,3}", values["GatewayAddress"]):
    raise SystemExit("No subnet or no address for the gateway host: run the block that sets subnet_id")
second = work / "second"
if second.exists():
    values["SecondAddress"] = (second / "address").read_text().strip() + "/32"
    values["SecondTunnelPublicKey"] = (second / "tunnel.pub").read_text().strip()
    values["SecondClientPublicKey"] = base64.b64encode((second / "exchange-client-jwks.json").read_bytes()).decode()
(work / "parameters.json").write_text(json.dumps(
    [{"ParameterKey": key, "ParameterValue": value} for key, value in values.items()]))
print("Allowed address:", values["OwnerAddress"], "- commit:", commit,
      "- administrator's key:", "given" if values["AdminPublicKey"] else "none",
      "- second Mac:", values["SecondAddress"] or "none",
      "- gateway host's address:", values["GatewayAddress"])
PY
```

Check that AWS accepts the template. This creates nothing.

```sh
aws cloudformation validate-template --template-body file://deploy/aws/template.yaml \
  --query Description --output text
```

Create the stack and wait. Expect about twenty minutes; two hosts have not been
timed on AWS. The stack makes the identity host first and waits while it sets
itself up: Keycloak, the authorization server and a small server that hands out
the host's public files. That host then sends the stack its two public pieces,
and only then does the stack make the gateway host, which starts the two
gateways, the mock model, the mock tool server and its own small server for
public files. The stack is complete only when the gateway host has fetched the
authorization server's public keys through the tunnel between the two hosts.

```sh
aws cloudformation create-stack --stack-name secure-claude-lab \
  --template-body file://deploy/aws/template.yaml \
  --parameters "file://$aws_work/parameters.json" \
  --capabilities CAPABILITY_IAM \
  --tags Key=project,Value=secure-claude-lab
aws cloudformation wait stack-create-complete --stack-name secure-claude-lab \
  && echo "Stack created"
```

If the wait fails, the stack removes what it made. See
[If creation fails](#if-creation-fails).

## 3. Check the hosts' identities

Read each host's address, and the SSH fingerprint AWS recorded from that host's
own console as it started:

```sh
output() {
  aws cloudformation describe-stacks --stack-name secure-claude-lab \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}
identity_host="$(output IdentityPublicAddress)"
gateway_host="$(output GatewayPublicAddress)"
echo "The identity host, $identity_host:"
aws ec2 get-console-output --instance-id "$(output IdentityInstanceId)" --latest --output text \
  | grep ED25519 | head -n 3
echo "The gateway host, $gateway_host:"
aws ec2 get-console-output --instance-id "$(output GatewayInstanceId)" --latest --output text \
  | grep ED25519 | head -n 3
printf 'export identity_host=%q\nexport gateway_host=%q\n' "$identity_host" "$gateway_host" \
  >> "${LAB_HOME:-$HOME/secure-claude-lab}/aws.env"
```

Now ask the hosts themselves, over the network, and print what each answers:

```sh
ssh-keyscan -t ed25519 "$identity_host" "$gateway_host" 2>/dev/null > "$aws_work/known_hosts"
ssh-keygen -l -f "$aws_work/known_hosts"
```

It prints one line for each host, with the host's address in it. Each line's
`SHA256:` value must be the one the first block printed for that host. If one is
not, stop: something other than your host answered. If the first block printed
no line with `SHA256:` in it for a host, that host's console output is not
complete yet; wait a minute and run it again.

## 4. Open the tunnels

Two tunnels, one to each host, each in its own terminal after loading the
paths. Each prints nothing and stays in the foreground; stop it with Ctrl-C when
you are done. Each signs in as `lab-tunnel`, the user that can only forward that
host's three ports.

To the identity host, for Keycloak (8080), the authorization server (8081) and
the host's public files (8090):

```sh
ssh -N -i "$aws_work/tunnel" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
  -L 127.0.0.1:8080:127.0.0.1:8080 -L 127.0.0.1:8081:127.0.0.1:8081 \
  -L 127.0.0.1:8090:127.0.0.1:8090 \
  "lab-tunnel@$identity_host"
```

To the gateway host, for the model gateway (8082), the MCP gateway (8083) and
that host's public files. Both hosts serve their public files on their own port
8090, so the Mac reaches the gateway host's at its port 8091:

```sh
ssh -N -i "$aws_work/tunnel" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
  -L 127.0.0.1:8082:127.0.0.1:8082 -L 127.0.0.1:8083:127.0.0.1:8083 \
  -L 127.0.0.1:8091:127.0.0.1:8090 \
  "lab-tunnel@$gateway_host"
```

In a third terminal, fetch the four public certificate-authority files through
the tunnels. A small service on each host hands out that host's public folder:
its certificate-authority files, and a marker saying when set-up finished. The
requests are plain HTTP, but each travels inside the SSH connection to a host
whose identity you checked in step 3, and the files are public.

```sh
. "${LAB_HOME:-$HOME/secure-claude-lab}/aws.env"
for name in keycloak as; do
  curl --fail --silent --output "$aws_work/ca/$name-ca.pem" "http://127.0.0.1:8090/$name-ca.pem"
done
for name in gateway mcp; do
  curl --fail --silent --output "$aws_work/ca/$name-ca.pem" "http://127.0.0.1:8091/$name-ca.pem"
done
ls "$aws_work/ca"
```

Then the same health checks as the local lab, now answered from AWS:

```sh
curl --fail --silent --output /dev/null --cacert "$aws_work/ca/keycloak-ca.pem" \
  https://127.0.0.1:8080/realms/claude-security-lab/.well-known/openid-configuration \
  && echo "Keycloak is ready"
curl --fail --silent --cacert "$aws_work/ca/as-ca.pem" \
  https://127.0.0.1:8081/.well-known/oauth-authorization-server && echo
curl --fail --silent --cacert "$aws_work/ca/gateway-ca.pem" https://127.0.0.1:8082/health && echo
curl --fail --silent --cacert "$aws_work/ca/mcp-ca.pem" https://127.0.0.1:8083/health && echo
```

## 5. Run Claude Code through the broker

The broker command is the one from the
[MCP gateway's README](../../components/gateway/README-mcp.md), pointed at this
session's files. Sign in as `synthetic-employee` with password
`synthetic-local-only` when the browser opens. The second user,
`synthetic-analyst`, has the same password and one more tool
([what differs](../../docs/concepts/two-users.md)).

```sh
cd "$repo/components/broker"
uv run python broker.py "$aws_work/exchanger" \
  --keycloak-ca "$aws_work/ca/keycloak-ca.pem" \
  --as-ca "$aws_work/ca/as-ca.pem" \
  --gateway-ca "$aws_work/ca/gateway-ca.pem" \
  --mcp-gateway-ca "$aws_work/ca/mcp-ca.pem"
```

After the broker's log lines, it ends with:

```text
MCP tools: mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

Claude Code on the Mac listed and called a tool whose gateway and tool server are
on one AWS host and whose token issuer and sign-in page are on another. Add `--secure-signer` as the
[signer's README](../../components/broker/native/README.md) describes to sign every
proof in the Secure Enclave.

### Look at a host

This needs the administrator's key from step 1. Each service runs as its own user
and listens only on its host's loopback. On the gateway host; for the identity
host, write `$identity_host` in place of `$gateway_host`:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$gateway_host" 'sudo ss -ltnp | grep -E ":(22|80[0-9][0-9]|87[0-9][0-9]) "; ps -eo user:14,args | grep "[.]venv/bin/python" | cut -c1-70'
```

A service's log, here the MCP gateway's:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$gateway_host" 'sudo journalctl -u lab-mcp --no-pager | tail -n 20'
```

The units on the gateway host are `lab-gateway`, `lab-mcp`, `lab-model` and
`lab-tools`; on the identity host `lab-as`, and `lab-link`, which keeps the
tunnel to the gateway host open. Both hosts have `lab-public` for the public
files and `lab-role-guard`, which puts back the firewall rule on the address
where AWS hands out start-up data and credentials, and the 3-hour power-off, at
each start.

Before deleting, this is the moment for [a real model on Amazon Bedrock](bedrock.md),
if you want one.

## 6. Delete everything

Stop both tunnels with Ctrl-C, then:

```sh
aws cloudformation delete-stack --stack-name secure-claude-lab
aws cloudformation wait stack-delete-complete --stack-name secure-claude-lab \
  && echo "Stack deleted"
```

Check that nothing is left. Each command must print nothing:

```sh
aws ec2 describe-instances --filters Name=tag:project,Values=secure-claude-lab \
  Name=instance-state-name,Values=pending,running,stopping,stopped \
  --query 'Reservations[].Instances[].InstanceId' --output text
aws ec2 describe-volumes --filters Name=tag:project,Values=secure-claude-lab \
  --query 'Volumes[].VolumeId' --output text
aws ec2 describe-security-groups --filters Name=tag:project,Values=secure-claude-lab \
  --query 'SecurityGroups[].GroupId' --output text
aws ec2 describe-key-pairs --filters Name=tag:project,Values=secure-claude-lab \
  --query 'KeyPairs[].KeyName' --output text
aws iam list-roles --query "Roles[?starts_with(RoleName, 'secure-claude-lab-')].RoleName" --output text
aws ec2 describe-launch-templates --filters Name=tag:project,Values=secure-claude-lab \
  --query 'LaunchTemplates[].LaunchTemplateId' --output text
aws iam list-instance-profiles \
  --query "InstanceProfiles[?starts_with(InstanceProfileName, 'secure-claude-lab-')].InstanceProfileName" --output text
```

Then remove the session's files from the Mac:

```sh
rm -rf "$aws_work" "${LAB_HOME:-$HOME/secure-claude-lab}/aws.env"
```

## If creation fails

The stack's events say which step failed:

```sh
aws cloudformation describe-stack-events --stack-name secure-claude-lab \
  --query "StackEvents[?contains(ResourceStatus, 'FAILED')].[LogicalResourceId, ResourceStatusReason]" \
  --output text
```

A failure of `Pieces` means the identity host started but its set-up did not
finish: it reported a failure, or sent nothing for 20 minutes. A failure of
`GatewayInstance` that mentions a signal means the same of the gateway host; one
that mentions the address means something else in the subnet already has the
address worked out in step 2. To read why a set-up failed, make the
administrator's key from step 1, write the parameters again, create the stack
again with `--disable-rollback` added to the `create-stack` command, and read
the host's set-up log. A stack whose creation failed may not show its outputs,
so this block finds the host by the name the stack gave it. It is written for
the identity host; for the gateway host, write `gateway` in place of `identity`
in its first line:

```sh
failed_host="$(aws ec2 describe-instances \
  --filters Name=tag:Name,Values=secure-claude-lab-identity Name=instance-state-name,Values=running \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)"
ssh-keyscan -t ed25519 "$failed_host" 2>/dev/null > "$aws_work/known_hosts"
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$failed_host" 'sudo tail -n 40 /var/log/cloud-init-output.log'
```

This takes the host's SSH key as it answers, without the comparison of step 3.
Nothing secret is sent to it: the block only reads a log.

A stack kept this way does not remove itself. Delete it with step 6 before trying
again.

If SSH stops answering part way through a session, your public address has probably
changed. The simple fix is to delete the stack and create it again. To keep the
hosts, change only the allowed address and leave every other value as it is:

```sh
aws cloudformation update-stack --stack-name secure-claude-lab \
  --use-previous-template --capabilities CAPABILITY_IAM --parameters \
  "ParameterKey=OwnerAddress,ParameterValue=$(curl --silent --fail https://checkip.amazonaws.com)/32" \
  ParameterKey=TunnelPublicKey,UsePreviousValue=true \
  ParameterKey=AdminPublicKey,UsePreviousValue=true \
  ParameterKey=ClientPublicKey,UsePreviousValue=true \
  ParameterKey=Commit,UsePreviousValue=true \
  ParameterKey=ModelArns,UsePreviousValue=true \
  ParameterKey=ImageId,UsePreviousValue=true \
  ParameterKey=SecondAddress,UsePreviousValue=true \
  ParameterKey=SecondTunnelPublicKey,UsePreviousValue=true \
  ParameterKey=SecondClientPublicKey,UsePreviousValue=true \
  ParameterKey=Repository,UsePreviousValue=true \
  ParameterKey=InstanceType,UsePreviousValue=true \
  ParameterKey=SubnetId,UsePreviousValue=true \
  ParameterKey=GatewayAddress,UsePreviousValue=true
```

If it is the second Mac's address that changed, write that Mac's new address,
ending in `/32`, as the value of `SecondAddress`, and give `OwnerAddress`
`UsePreviousValue=true` instead of a value. The keys
cannot be changed this way: a host reads them once, when it is created.

The change decides who may open a new connection. A connection that is already
open, from the old address, keeps working until it ends: AWS's firewall does not
cut it.

## When each part was last run

Each run on AWS, oldest first. The latest row that names a part is when that part
was last run. Every run of the steps was with one host, as this guide was until
release 0.19.0; the steps as they are now, with two hosts, have not been run.

| When | What was run on AWS | Record |
|---|---|---|
| 2026-12-04 | The switch to Bedrock, and the change of the owner's own address | [record](../../workflow/releases/0.6.0/aws-hardening-live-run/outcome.md) |
| 2026-12-06 | Steps 1 to 6 with [a second Mac](second-mac.md) and the change of the second Mac's address, as [the lab's AWS user](lab-user.md) | [record](../../workflow/releases/0.7.0/two-mac-live-run/outcome.md) |
| 2026-12-07 | The switch with tool use, followed by [a tool call by a real model](bedrock.md#a-tool-call-by-a-real-model) | [record](../../workflow/releases/0.9.0/real-model-tool-call/outcome.md) |
| 2026-12-08 | The switch with tool use and the tool call again, with [a session a person types in](bedrock.md#a-tool-call-by-a-real-model) for both users | [record](../../workflow/releases/0.10.0/broker-interactive-session/outcome.md) |
| 2026-12-10 | Steps 1 to 6 with the switch to Bedrock with tool use, and a session a person types in that was renewed three times | [record](../../workflow/releases/0.11.0/release-record.md) |
| 2026-12-19 | Steps 1 to 6 twice, as the lab's AWS user, with the switch to Bedrock with tool use for Claude Haiku 4.5 and for Claude Sonnet 4.6, and a session a person types in with each: 53 minutes with 17 renewals, and 28 minutes with 9 | [record](../../workflow/releases/0.18.0/real-model-long-session/outcome.md) |
| 2026-12-26 | A trial with two bare hosts and nothing of the lab on them: the first handed two public pieces to the second through the stack, the second was given an address fixed in advance, and the first reached it on the SSH port | [record](../../workflow/releases/0.20.0/two-host-stack/trial/README.md#result) |

Never run: the steps of this page with two hosts; a failed creation kept for reading; a host in a Region other than
`us-east-1`; and [the change of models](bedrock.md#change-which-models-the-host-may-call)
as its page gives it. That change was made twice on 2026-12-19 with the
values written on the command line, not read from a file. The 3-hour power-off was met once,
on 2026-12-19: the first host of that day no longer answered after its three
hours. Nobody watched it happen.

## What this does and does not protect

- **One way in.** Each host accepts SSH from one address, or from two when a
  second Mac is named. The gateway host also accepts SSH from the identity
  host, which opens the tunnel between the two. Nothing else is open. No
  service has a public port, and there is no password sign-in.
- **The Mac's key can only forward.** It signs in as `lab-tunnel`, a user with no
  shell, and may open three loopback ports on each host: that host's two
  services and its public certificate files. It cannot run a command, open a terminal, reach any
  other port, or open a port back toward the Mac. Those limits are set in two
  places: on the key and in the SSH server's settings. The rehearsal shows that
  either place alone refuses every one of them, even with a shell given back to
  the user. The server's settings also stop one smaller thing that the key's
  options do not: the key's holder making a socket file in a folder that user
  can write. Nothing on a host listens for such a file. In short, whoever
  controls the Mac during a session can use the services, as any program on the
  Mac can, but cannot read a host's keys.
- **A key belongs to a Mac, not to a person.** With [a second Mac](second-mac.md)
  each host holds two tunnel keys, each with the same limits, and the authorization
  server two client keys. Neither says who is signed in: either Mac's keys work
  for either synthetic user, if that user signs in to Keycloak on that Mac. What
  is personal is the token. It carries the identity of whoever signed in, and it
  works only with the key of the broker it was issued to. The services do not
  record which Mac's key a request came through. The SSH server's own log does
  name the key that opened each connection.
- **The limits are in force before the key is.** Set-up puts the server's settings
  in place, checks that the server will really apply them to that user, and only
  then writes the key. It stops if the server would not apply them.
- **No administrator's key unless you ask.** With none given, the stack makes no
  key pair and `ec2-user` accepts no key at all, on either host. Nobody can sign
  in to change a host or read its keys. If you do give one, whoever holds it
  controls both hosts; keep it off the Mac when you are not using it.
- **Private keys stay where they are made.** The token signing key and every
  server key are created on the host that uses them, each by the user that reads
  it, and never leave. The broker's client key and the DPoP key are created on
  the Mac and never leave. Only public halves and public certificates cross.
- **Between the hosts, two public pieces, one way.** The identity host sends the
  stack its tunnel key's public half and the authorization server's certificate
  authority, and the stack gives them to the gateway host. Nothing private
  passes, and nothing passes the other way: the gateway host holds nothing that
  opens the identity host.
  [The two roles of the set-up script](#the-two-roles-of-the-set-up-script) has
  the whole path.
- **One user per service.** A service cannot read another's keys. On the gateway
  host only the model gateway's user, and root, can ask AWS for the host's role;
  the others are refused by a firewall rule on the host. The identity host has
  no role, and there only root can reach the address where AWS hands out a
  host's start-up data. The rule is put back at every start of a host.
- **Not supported: a host that was restarted.** After a restart the firewall rule
  and the 3-hour power-off come back, but Keycloak does not start again and the
  restart has not been tried on a live host. Delete the stack and create a new
  one.
- **Two hosts keep two things apart.** The token signing key and the sign-in
  service are on the identity host, and the AWS role is on the gateway host.
  Whoever becomes root on the gateway host, where the code that reads requests
  and model replies runs, is not on the machine with the signing key or
  Keycloak's users; whoever becomes root on the identity host has no role to
  call Bedrock with
  ([decision 0007](../../workflow/decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)).
  Root on the identity host can still issue tokens the gateways accept, and
  root on the gateway host can still call Bedrock. The signing key stays a file
  ([decision 0002](../../workflow/decisions/0002-token-signing-key-stays-a-file.md)).
- **Not protected: against the AWS user that makes the stack.** That user makes
  both hosts and writes what they run. The two public pieces also pass through
  the stack, so that user could put others in their place and have the gateways
  trust a different authorization server.
- **Not protected: the administrator account, when it has a key.** `ec2-user` can
  become root, and it owns Keycloak's certificate key because Keycloak's container
  runs under that account's number.
- **Not protected: your AWS account's own access.** Anyone who can act in the AWS
  account can still get at a host in other ways, for example by replacing it.
  The lab's AWS user can do that while its key is active, and its profile is on
  the Mac: a host could be replaced by one that accepts an administrator's
  key. The old host's keys are destroyed with it, not handed over. That user is
  [limited in several ways](lab-user.md): its roles sit under a
  ceiling, and it cannot delete or re-open what the lab did not make.
  It can still run hosts of its own design in the account's networks, call
  Bedrock, and leave a Bedrock-only role behind.
- **Two services of Amazon's image are removed.** The image ships EC2 Instance
  Connect, which makes the SSH server ask a program for extra keys for every
  user, and the Systems Manager agent, which runs as root and takes commands
  from AWS. The lab uses neither. Set-up removes both before the tunnel user
  exists, and stops if either is still installed or the SSH server would still
  ask a program for keys. The removal is held by the rehearsal and was seen on
  a live host on 2026-12-06: neither package installed, no agent running, and
  the SSH server asking no program for keys.
- **Synthetic identities only**, as everywhere in this lab.

## The two roles of the set-up script

Until release 0.19.0 the steps on this page made one host, which held the token
signing key, the sign-in service and the AWS role together.
[Decision 0007](../../workflow/decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)
splits it in two. The stack now makes the two hosts and calls the set-up script
once on each, with a role. The rehearsal runs the two together in containers;
the two have not yet run on AWS.

| Command | The host it sets up | What it is given |
|---|---|---|
| `host-setup.sh identity` | Keycloak, the authorization server and the signing key. Made first | Each laptop's two public keys, and the private address the gateway host will have |
| `host-setup.sh gateway` | The two gateways and the two mocks, with the AWS role. Made second | Each laptop's tunnel key, and the identity host's message with its two public pieces |
| `host-setup.sh` | Everything on one host, as the steps used it until 0.19.0. No stack calls it now; the rehearsal still runs it | Each laptop's two public keys |

The gateways need one thing from the identity host: the authorization server's
public keys, which they fetch from `https://127.0.0.1:8081`. Between two hosts
that fetch goes through an SSH tunnel, and the hosts come to trust each other
without anyone signing in to either:

- The identity host makes an SSH key of its own, as a user called `lab-link`.
  The private half never leaves that user's folder.
- Two public pieces go to the gateway host: that key's public half, and the
  certificate authority for the authorization server's certificate. Nothing
  goes the other way, and nothing private goes either way.
- The stack carries them. When the identity host has set itself up, it sends
  the stack one message with the two pieces, or a failure. The place in the
  stack that waits for it is a
  [wait condition](../../docs/glossary.md#wait-condition); sending to it needs
  no AWS role, only a web address that the stack wrote into the identity
  host's start-up data, which on that host only root can read. The stack makes
  the gateway host only after a success, and writes the message into its
  start-up data as base64, so that no character of the message can end a
  quotation in the start-up script and run as a command.
- The gateway host takes the message only in its exact form, before it makes
  anything: one name, two pieces of plain text with one bar between them. Then
  each piece only in its own form: one plain SSH public key, and one
  certificate that signs itself.
- The gateway host accepts the key for one thing: a listener on its loopback
  port 8081. The key cannot open another port, forward anywhere, run a command
  or get a terminal. As for a laptop's key, the limits are set on the key and
  in the SSH server's settings, and either alone refuses all of it, with the
  same one exception: only the server's settings stop the key's holder making
  a socket file in a folder that user can write. Nothing listens for such a file.
- The identity host dials out and offers its own port 8081 through that
  listener. The gateways still check the authorization server's certificate
  inside the tunnel, so something else that took the port could stop the fetch
  but could not pass off its own keys.
- The gateway host holds nothing that opens the identity host.

Two limits are known. The pieces pass through AWS's control plane, so the AWS
user that makes the stack could change them on the way; that user already
makes both hosts and writes what they run. And the identity host is made first,
so it cannot be told the
gateway host's SSH key; it records the key at the first contact and refuses a
different one afterwards. A machine that answered at the gateway host's address
before the real one would be offered the authorization server's port, the port
a laptop's tunnel key already reaches. It would get no key and no token.

The stack tells the identity host where the gateway host will be before it
exists: one private address in the subnet, worked out in
[step 2](#2-create-the-hosts) and given to both. Three things were tried on AWS
on 2026-12-26, with two bare hosts: a message of this size carried through the
stack, the address fixed in advance, and the first host reaching the second on
the SSH port
([the trial](../../workflow/releases/0.20.0/two-host-stack/trial/README.md#result)).
Not tried there: the lab's own set-up, a failure sent to the stack, and a host
that takes part of its settings from a launch template.

The rehearsal holds the rest with two containers on a network of their own: the
message handed over in the stack's form, and refused in any other;
what each host has and does not have, each limit of the link key with the other
removed, the gateways answering a made-up token with "invalid" (401) while the
tunnel is up and "cannot check tokens now" (503, `trust_unavailable`) once it
is down and the keys they kept have run out, and the tunnel refused when the
gateway host's SSH key changes. Keycloak cannot run in a container, so a
stand-in answers the two questions the authorization server asks it at start.
[The picture](../../docs/concepts/servers-on-aws.md#two-hosts-joined-by-one-tunnel)
is on the concept page.
