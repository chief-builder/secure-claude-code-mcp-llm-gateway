# The lab's servers on one AWS host

This folder puts the whole server side of the lab on one short-lived AWS host:
Keycloak, the authorization server, the model gateway, the MCP gateway, the mock model
and the mock tool server. The Mac then runs only Claude Code, the broker and the
signer, and reaches the services through SSH tunnels.

No component code changes. Every service listens on the host's own `127.0.0.1`,
and the tunnels make the same addresses and ports work on the Mac. The Mac's SSH
key can open those tunnels and do nothing else on the host.
[What moves to AWS and what stays](../../docs/concepts/servers-on-aws.md) explains
the idea with a diagram.

> **This costs money and creates real AWS resources.** Expect about 5 cents an
> hour while the host runs. The host turns itself off after 3 hours, but a host
> that is off still costs a few cents a day for its disk. Only
> [deleting the stack](#6-delete-everything) removes it. Do that step every time.
>
> **One sitting for each host.** A host that has turned itself off is not
> started again: the lab's AWS user may not start it, and Keycloak would not
> come back. Plan to do every step, and anything optional, before the three
> hours are up, counted from the host's first start, and make a new host for
> the next sitting.

> **Last run on AWS on 2026-12-19**: steps 1 to 6, with the switch to Bedrock
> with tool use, for two models.
> [When each part was last run](#when-each-part-was-last-run) has every date and
> its record.

The steps, in order:

1. [Make the session's keys on the Mac](#1-make-the-sessions-keys-on-the-mac).
2. [Create the host](#2-create-the-host). This takes about ten minutes.
3. [Check the host's identity](#3-check-the-hosts-identity).
4. [Open the tunnels](#4-open-the-tunnels).
5. [Run Claude Code through the broker](#5-run-claude-code-through-the-broker).
6. [Delete everything](#6-delete-everything). Do this every time.

The host's MCP gateway stands in front of the mock tool server only. GitHub's
tool server, which the local lab can add, is not set up on the host.

Optional parts have pages of their own, and each needs something done early:

| Page | What it adds | What it needs early |
|---|---|---|
| [A user made for the lab](lab-user.md) | An AWS user with only the permissions these steps need | Done once, before step 1 |
| [A second Mac](second-mac.md), or [a Windows laptop](README-windows.md) | A second person on the same host | Its public values, before step 2 |
| [A real model on Amazon Bedrock](bedrock.md) | Bedrock in place of the mock model, tool calls, and changing the models | The administrator's key from step 1; done between steps 5 and 6 |

[Changing the host scripts](maintaining.md) is for whoever changes a file in
this folder.

| File | What it is |
|---|---|
| [`template.yaml`](template.yaml) | The CloudFormation template: the host, its firewall rule, its AWS role, and a key pair only when an administrator's key is given |
| [`host-setup.sh`](host-setup.sh) | What the host runs once at first start to create its keys and start the services. It can also set up one of [two roles](#the-two-roles-of-the-set-up-script), which no stack uses yet |
| [`use-bedrock.sh`](use-bedrock.sh) | Run on the host to switch the model gateway from the mock model to Amazon Bedrock, with or without tool use |
| [`operator-policy.json`](operator-policy.json) | The AWS permissions the person running these steps needs |
| [`host-boundary.json`](host-boundary.json) | The most the host's AWS role may ever do, whatever its own policy says |
| [`rehearse.sh`](rehearse.sh), [`rehearse-checks.sh`](rehearse-checks.sh), [`rehearse-pair-checks.sh`](rehearse-pair-checks.sh) | A rehearsal of the host's set-up in local containers, with the rules it must keep: one host, and the two roles together |

## Before you start

You need what the [quickstart](../../docs/quickstart.md) needs on the Mac, except
Docker, plus:

- The AWS CLI, signed in as someone allowed to create the stack, with a Region
  set, in its profile or in the variable `AWS_REGION`. The host is made in
  that Region, and step 2 builds the host's model permissions from it. Every
  run whose record names its Region was in `us-east-1`; no other is known to
  have been tried. The model in the examples is reached through an
  inference profile whose name starts with `us.`, which exists only in Regions
  in the United States; elsewhere, name a model your Region offers.
  [A user made for the lab](lab-user.md) keeps this apart from
  anything else in the account. The default network (VPC) of the Region must
  exist.
- The commit you want to run pushed to the public repository. The host clones it.
- Ports 8080 to 8083 and 8090 free on the Mac. Stop the local lab if it is running.
- The quickstart's first step done once: `uv sync` in the repository root.

Run every block from the repository root unless it says otherwise.

## 1. Make the session's keys on the Mac

Two key pairs are made here, and only their public halves ever leave the Mac: an
SSH key for the tunnels, and the broker's client key. The SSH key can forward five
loopback ports on the host. It cannot run a command there or open a shell.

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

By default nobody can sign in to the host as an administrator, which is what you
want for an ordinary run. Three things need one: [looking at the
host](#look-at-the-host), [the switch to Bedrock](bedrock.md) and
[reading why a creation failed](#if-creation-fails). Only if you plan one of them,
make a second key now. Its public half is then given to the host as well, and
whoever holds this key controls the host:

```sh
ssh-keygen -q -t ed25519 -N '' -C secure-claude-lab-admin -f "$aws_work/admin"
```

## 2. Create the host

Name the Bedrock model the host's role may call. In these steps the mock model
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
host asks for the profile of the Region it runs in. A role that names the
profile of another Region lets no request through. The line must print the
Region the host will be made in; without one, the block that writes the
parameters refuses.

Find the current Amazon Linux 2023 image:

```sh
image_id="$(aws ec2 describe-images --owners amazon \
  --filters 'Name=name,Values=al2023-ami-2023.*-kernel-6.1-x86_64' 'Name=state,Values=available' \
  --query 'sort_by(Images, &CreationDate)[-1].ImageId' --output text)"
echo "Image: $image_id"
```

Write the parameters. All of them are public: your address, the public keys, the
commit, the model and the image.

```sh
cd "$repo"
uv run python - "$aws_work" "$(curl --silent --fail https://checkip.amazonaws.com)" \
  "$(git rev-parse HEAD)" "$model_arns" "$image_id" <<'PY'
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
}
second = work / "second"
if second.exists():
    values["SecondAddress"] = (second / "address").read_text().strip() + "/32"
    values["SecondTunnelPublicKey"] = (second / "tunnel.pub").read_text().strip()
    values["SecondClientPublicKey"] = base64.b64encode((second / "exchange-client-jwks.json").read_bytes()).decode()
(work / "parameters.json").write_text(json.dumps(
    [{"ParameterKey": key, "ParameterValue": value} for key, value in values.items()]))
print("Allowed address:", values["OwnerAddress"], "- commit:", commit,
      "- administrator's key:", "given" if values["AdminPublicKey"] else "none",
      "- second Mac:", values["SecondAddress"] or "none")
PY
```

Check that AWS accepts the template. This creates nothing.

```sh
aws cloudformation validate-template --template-body file://deploy/aws/template.yaml \
  --query Description --output text
```

Create the stack and wait. It takes about ten minutes, most of it the host setting
itself up. The stack is complete only when Keycloak and the six services the host
starts beside it (the authorization server, the two gateways, the mock model, the
mock tool server and the small server that hands out the host's public files)
have passed their checks on the host.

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

## 3. Check the host's identity

Read the host's address, and the SSH fingerprint AWS recorded from the host's own
console as it started:

```sh
host="$(aws cloudformation describe-stacks --stack-name secure-claude-lab \
  --query "Stacks[0].Outputs[?OutputKey=='PublicAddress'].OutputValue" --output text)"
instance="$(aws cloudformation describe-stacks --stack-name secure-claude-lab \
  --query "Stacks[0].Outputs[?OutputKey=='InstanceId'].OutputValue" --output text)"
aws ec2 get-console-output --instance-id "$instance" --latest --output text \
  | grep ED25519 | head -n 3
printf 'export host=%q\n' "$host" >> "${LAB_HOME:-$HOME/secure-claude-lab}/aws.env"
```

Now ask the host itself, over the network, and print what it answers:

```sh
ssh-keyscan -t ed25519 "$host" 2>/dev/null > "$aws_work/known_hosts"
ssh-keygen -l -f "$aws_work/known_hosts"
```

The `SHA256:` value must be the same in both outputs. If it is not, stop: something
other than your host answered. If the first command printed no line with
`SHA256:` in it, the console output is not complete yet; wait a minute and run it
again.

## 4. Open the tunnels

In its own terminal, after loading the paths. It prints nothing and stays in the
foreground; stop it with Ctrl-C when you are done. It signs in as `lab-tunnel`, the
user that can only forward these five ports.

```sh
ssh -N -i "$aws_work/tunnel" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
  -L 127.0.0.1:8080:127.0.0.1:8080 -L 127.0.0.1:8081:127.0.0.1:8081 \
  -L 127.0.0.1:8082:127.0.0.1:8082 -L 127.0.0.1:8083:127.0.0.1:8083 \
  -L 127.0.0.1:8090:127.0.0.1:8090 \
  "lab-tunnel@$host"
```

In another terminal, fetch the four public certificate-authority files through the
tunnel. Port 8090 is a small service on the host that hands out the host's public
folder: those four files, and a marker saying when set-up finished. The request is plain HTTP, but it travels inside the SSH connection
to the host whose identity you checked in step 3, and the files are public.

```sh
. "${LAB_HOME:-$HOME/secure-claude-lab}/aws.env"
for name in keycloak as gateway mcp; do
  curl --fail --silent --output "$aws_work/ca/$name-ca.pem" "http://127.0.0.1:8090/$name-ca.pem"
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

Claude Code on the Mac listed and called a tool whose gateway, tool server, token
issuer and sign-in page are all on AWS. Add `--secure-signer` as the
[signer's README](../../components/broker/native/README.md) describes to sign every
proof in the Secure Enclave.

### Look at the host

This needs the administrator's key from step 1. Each service runs as its own user
and listens only on the host's loopback:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$host" 'sudo ss -ltnp | grep -E ":(22|80[0-9][0-9]|87[0-9][0-9]) "; ps -eo user:14,args | grep "[.]venv/bin/python" | cut -c1-70'
```

A service's log, here the MCP gateway's:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$host" 'sudo journalctl -u lab-mcp --no-pager | tail -n 20'
```

The units are `lab-as`, `lab-gateway`, `lab-mcp`, `lab-model`, `lab-tools` and
`lab-public` for the services, and `lab-role-guard`, which puts back the role's
firewall rule and the 3-hour power-off at each start.

Before deleting, this is the moment for [a real model on Amazon Bedrock](bedrock.md),
if you want one.

## 6. Delete everything

Stop the tunnel with Ctrl-C, then:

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

A failure of `Instance` that mentions a signal means the host started but its
set-up did not finish. To read why, make the administrator's key from step 1, write
the parameters again, create the stack again with `--disable-rollback` added to the
`create-stack` command, do step 3, and read the host's set-up log:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$host" 'sudo tail -n 40 /var/log/cloud-init-output.log'
```

A stack kept this way does not remove itself. Delete it with step 6 before trying
again.

If SSH stops answering part way through a session, your public address has probably
changed. The simple fix is to delete the stack and create it again. To keep the
host, change only the allowed address and leave every other value as it is:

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
  ParameterKey=InstanceType,UsePreviousValue=true
```

If it is the second Mac's address that changed, write that Mac's new address,
ending in `/32`, as the value of `SecondAddress`, and give `OwnerAddress`
`UsePreviousValue=true` instead of a value. The keys
cannot be changed this way: the host reads them once, when it is created.

The change decides who may open a new connection. A connection that is already
open, from the old address, keeps working until it ends: AWS's firewall does not
cut it.

## When each part was last run

Each run on AWS, oldest first. The latest row that names a part is when that part
was last run.

| When | What was run on AWS | Record |
|---|---|---|
| 2026-12-04 | The switch to Bedrock, and the change of the owner's own address | [record](../../workflow/releases/0.6.0/aws-hardening-live-run/outcome.md) |
| 2026-12-06 | Steps 1 to 6 with [a second Mac](second-mac.md) and the change of the second Mac's address, as [the lab's AWS user](lab-user.md) | [record](../../workflow/releases/0.7.0/two-mac-live-run/outcome.md) |
| 2026-12-07 | The switch with tool use, followed by [a tool call by a real model](bedrock.md#a-tool-call-by-a-real-model) | [record](../../workflow/releases/0.9.0/real-model-tool-call/outcome.md) |
| 2026-12-08 | The switch with tool use and the tool call again, with [a session a person types in](bedrock.md#a-tool-call-by-a-real-model) for both users | [record](../../workflow/releases/0.10.0/broker-interactive-session/outcome.md) |
| 2026-12-10 | Steps 1 to 6 with the switch to Bedrock with tool use, and a session a person types in that was renewed three times | [record](../../workflow/releases/0.11.0/release-record.md) |
| 2026-12-19 | Steps 1 to 6 twice, as the lab's AWS user, with the switch to Bedrock with tool use for Claude Haiku 4.5 and for Claude Sonnet 4.6, and a session a person types in with each: 53 minutes with 17 renewals, and 28 minutes with 9 | [record](../../workflow/releases/0.18.0/real-model-long-session/outcome.md) |

Never run: a failed creation kept for reading; a host in a Region other than
`us-east-1`; and [the change of models](bedrock.md#change-which-models-the-host-may-call)
as its page gives it. That change was made twice on 2026-12-19 with the
values written on the command line, not read from a file. The 3-hour power-off was met once,
on 2026-12-19: the first host of that day no longer answered after its three
hours. Nobody watched it happen.

## What this does and does not protect

- **One way in.** The host accepts SSH from one address, or from two when a
  second Mac is named, and nothing else. No
  service has a public port, and there is no password sign-in.
- **The Mac's key can only forward.** It signs in as `lab-tunnel`, a user with no
  shell, and may open five loopback ports on the host: the four services and the
  public certificate files. It cannot run a command, open a terminal, reach any
  other port, or open a port back toward the Mac. Those limits are set in two
  places: on the key and in the SSH server's settings. The rehearsal shows that
  either place alone refuses every one of them, even with a shell given back to
  the user. The server's settings also stop one smaller thing that the key's
  options do not: the key's holder making a socket file in a folder that user
  can write. Nothing on the host listens for such a file. In short, whoever
  controls the Mac during a session can use the services, as any program on the
  Mac can, but cannot read the host's keys.
- **A key belongs to a Mac, not to a person.** With [a second Mac](second-mac.md)
  the host holds two tunnel keys, each with the same limits, and the authorization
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
  key pair and `ec2-user` accepts no key at all. Nobody can sign in to change the
  host or read its keys. If you do give one, whoever holds it controls the host;
  keep it off the Mac when you are not using it.
- **Private keys stay where they are made.** The token signing key and every
  server key are created on the host, each by the user that reads it, and never
  leave. The broker's client key and the DPoP key are created on the Mac and never
  leave. Only public halves and public certificates cross.
- **One user per service.** A service cannot read another's keys. Only the model
  gateway's user, and root, can ask AWS for the host's role; the others are refused
  by a firewall rule on the host. The rule is put back at every start of the host.
- **Not supported: a host that was restarted.** After a restart the firewall rule
  and the 3-hour power-off come back, but Keycloak does not start again and the
  restart has not been tried on a live host. Delete the stack and create a new
  one.
- **Not protected: the host itself.** The token signing key, the sign-in service
  and the AWS role share one machine, so whoever becomes root on it has all three.
  Locally the signing key and the AWS role were on different machines. This is
  accepted for a host that lives for hours
  ([decision 0001](../../workflow/decisions/0001-one-aws-host-reached-by-tunnels-first.md)),
  and the signing key stays a file
  ([decision 0002](../../workflow/decisions/0002-token-signing-key-stays-a-file.md)).
- **Not protected: the administrator account, when it has a key.** `ec2-user` can
  become root, and it owns Keycloak's certificate key because Keycloak's container
  runs under that account's number.
- **Not protected: your AWS account's own access.** Anyone who can act in the AWS
  account can still get at the host in other ways, for example by replacing it.
  The lab's AWS user can do that while its key is active, and its profile is on
  the Mac: the host could be replaced by one that accepts an administrator's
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

The steps on this page make one host, and that host holds the token signing key,
the sign-in service and the AWS role together.
[Decision 0007](../../workflow/decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)
splits it in two. Since 0.20.0 the set-up script can set up either half, and the
rehearsal runs the two together in containers. No stack makes two hosts yet, and
none of this has run on AWS: the template still calls the script with no role.

| Command | The host it sets up | What it is given |
|---|---|---|
| `host-setup.sh identity` | Keycloak, the authorization server and the signing key. Made first | Each laptop's two public keys, and the private address the gateway host will have |
| `host-setup.sh gateway` | The two gateways and the two mocks, with the AWS role. Made second | Each laptop's tunnel key, and the identity host's two public pieces |
| `host-setup.sh` | Everything on one host, as the steps above use it | Each laptop's two public keys |

The gateways need one thing from the identity host: the authorization server's
public keys, which they fetch from `https://127.0.0.1:8081`. Between two hosts
that fetch goes through an SSH tunnel, and the hosts come to trust each other
without anyone signing in to either:

- The identity host makes an SSH key of its own, as a user called `lab-link`.
  The private half never leaves that user's folder.
- Two public pieces go to the gateway host: that key's public half, and the
  certificate authority for the authorization server's certificate. Nothing
  goes the other way, and nothing private goes either way. The gateway host
  takes each only in its exact form, before it makes anything: one plain SSH
  public key, and one certificate that signs itself.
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

One limit is known. The identity host is made first, so it cannot be told the
gateway host's SSH key; it records the key at the first contact and refuses a
different one afterwards. A machine that answered at the gateway host's address
before the real one would be offered the authorization server's port, the port
a laptop's tunnel key already reaches. It would get no key and no token.

The rehearsal holds all of this with two containers on a network of their own:
what each host has and does not have, each limit of the link key with the other
removed, the gateways answering a made-up token with "invalid" (401) while the
tunnel is up and "cannot check tokens now" (503, `trust_unavailable`) once it
is down and the keys they kept have run out, and the tunnel refused when the
gateway host's SSH key changes. Keycloak cannot run in a container, so a
stand-in answers the two questions the authorization server asks it at start.
[The picture](../../docs/concepts/servers-on-aws.md#two-hosts-joined-by-one-tunnel)
is on the concept page.
