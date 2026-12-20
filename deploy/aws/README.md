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

Optional, and each needs something done early: [a real model on Amazon Bedrock](#optional-use-amazon-bedrock)
in place of the mock model comes after step 5 and needs the administrator's key
from step 1; [a second Mac](#a-second-mac) or a Windows laptop gives its public
values before step 2.

| File | What it is |
|---|---|
| [`template.yaml`](template.yaml) | The CloudFormation template: the host, its firewall rule, its AWS role, and a key pair only when an administrator's key is given |
| [`host-setup.sh`](host-setup.sh) | What the host runs once at first start to create its keys and start the services |
| [`use-bedrock.sh`](use-bedrock.sh) | Run on the host to switch the model gateway from the mock model to Amazon Bedrock, with or without tool use |
| [`operator-policy.json`](operator-policy.json) | The AWS permissions the person running these steps needs |
| [`host-boundary.json`](host-boundary.json) | The most the host's AWS role may ever do, whatever its own policy says |
| [`rehearse.sh`](rehearse.sh), [`rehearse-checks.sh`](rehearse-checks.sh) | A rehearsal of the host's set-up in a local container, with the rules it must keep |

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
  [A user made for the lab](#a-user-made-for-the-lab) keeps this apart from
  anything else in the account. The default network (VPC) of the Region must
  exist.
- The commit you want to run pushed to the public repository. The host clones it.
- Ports 8080 to 8083 and 8090 free on the Mac. Stop the local lab if it is running.
- The quickstart's first step done once: `uv sync` in the repository root.

Run every block from the repository root unless it says otherwise.

### A user made for the lab

An administrator can run every step here, but a user made for the lab is cleaner
and is removed afterwards. Its permissions are written so that its access key is
worth less than an administrator's:

- **It cannot make itself more powerful.** It must create the host's role, but only
  a role that carries a ceiling, which AWS calls a
  [permissions boundary](../../docs/glossary.md#permissions-boundary):
  [`host-boundary.json`](host-boundary.json) allows calling Bedrock models and
  nothing else, and no policy on the role can add to it. The user cannot edit the
  ceiling or take it off a role, and can hand a role to EC2 only.
- **It changes EC2 only through the lab's stack.** Creating, changing and deleting
  work only when CloudFormation does them for a stack named `secure-claude-lab`,
  and CloudFormation deletes only what that stack made. So it cannot terminate
  another instance, or delete another security group or key pair.
- **It adds a firewall rule only to a group tagged for the lab.**
- **It starts only the lab's two instance sizes.**

That is narrower, not safe. CloudFormation acts for whoever wrote the template,
so someone holding the key can still:

- **Run hosts of their own design** under the lab's stack name: of those two
  sizes, but in any number and Region, with any disk, and placed in any network
  or security group the account already has, next to whatever else is there.
- **Call any Bedrock model** from such a host, at your expense.
- **Leave a role behind.** A role under the ceiling may be written to trust
  anyone, including another AWS account, and it keeps working after the key is
  made inactive. It can do no more than call Bedrock models. The
  [last check after deleting the stack](#6-delete-everything) lists roles for this
  reason: it must print nothing.

Keep the key only while you need it, and make it inactive between sessions. In
the AWS console, signed in as an administrator:

1. IAM → Policies → Create policy → JSON. Paste the contents of
   [`host-boundary.json`](host-boundary.json). Name it exactly
   `secure-claude-lab-host-boundary`: the template and the user's policy both look
   for that name.
2. Create a second policy the same way from
   [`operator-policy.json`](operator-policy.json), named
   `secure-claude-lab-operator-policy`. It is too long to be typed into a user as
   an inline policy. It was enough for what was last run on AWS, which
   [the list of last runs](#when-each-part-was-last-run) gives. If a step is refused, the error names the missing
   permission.
3. IAM → Users → Create user. Name it `secure-claude-lab-operator`. Do not give it
   console access. Attach `secure-claude-lab-operator-policy` to it directly, and
   nothing else.
4. On the user's Security credentials tab: Create access key, for the command
   line. The secret is shown once.

If the user exists from an earlier version of this page: do step 1, then
open the user's policy, choose Edit, replace the JSON with the current file and
save.

When the lab is finished for good, delete the user, then both policies.

On the Mac, store the key under its own profile name. Type the two values when
asked; do not paste them anywhere else.

```sh
aws configure --profile secure-claude-lab
```

Then, in every terminal you use for the steps below:

```sh
export AWS_PROFILE=secure-claude-lab
```

When you have finished and deleted the stack, delete the access key and the user in
the console, and remove the profile's entries from `~/.aws/credentials` and
`~/.aws/config`.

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
want for an ordinary run. Three things on this page need one: [looking at the
host](#look-at-the-host), [the switch to Bedrock](#optional-use-amazon-bedrock) and
[reading why a creation failed](#if-creation-fails). Only if you plan one of them,
make a second key now. Its public half is then given to the host as well, and
whoever holds this key controls the host:

```sh
ssh-keygen -q -t ed25519 -N '' -C secure-claude-lab-admin -f "$aws_work/admin"
```

## 2. Create the host

Name the Bedrock model the host's role may call. In these steps the mock model
answers, so Bedrock is not called. Naming the model now makes the role ready for
[the switch to Bedrock](#optional-use-amazon-bedrock) later. Use the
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

## Optional: use Amazon Bedrock

Until now the mock model has answered. This switches the model gateway on the host to
Amazon Bedrock, using the role the stack gave the host. It needs the administrator's
key from step 1. Each request then costs a
little: the route allows at most 10,000 output tokens for one reply. Your account must be allowed to
use the model, and it must be the one you named in `model_arns` in step 2; to use
another, first [change which models the host may call](#change-which-models-the-host-may-call).

The script takes, in this order: what the gateway asks Bedrock for (a model ID
or an inference profile ID), the model behind it, and every Region a request may
be served from. For Claude Haiku 4.5 through the `us.`
inference profile:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$host" 'sudo bash /opt/lab/repo/deploy/aws/use-bedrock.sh \
    us.anthropic.claude-haiku-4-5-20251001-v1:0 anthropic.claude-haiku-4-5-20251001-v1:0 \
    us-east-1 us-east-2 us-west-2'
```

It writes the gateway's routes file as the gateway's own user, restarts that one
service with `--backend bedrock`, and ends with `the gateway is up with the Bedrock
backend`. Nothing else on the host changes.

Check a real reply, and that a stop sequence is reported, with the gateway's probe.
It signs in through the browser like the broker does, then asks the model to count
to ten and to stop at `5`, once plainly and once as a stream:

```sh
cd "$repo/components/gateway"
uv run python lab_invoke.py "$aws_work/exchanger" \
  --keycloak-ca "$aws_work/ca/keycloak-ca.pem" \
  --as-ca "$aws_work/ca/as-ca.pem" \
  --gateway-ca "$aws_work/ca/gateway-ca.pem" \
  --dpop --stop-sequence-check
```

It prints what each reply said about stopping, and then its verdict. Expect this,
and exit code 0:

```text
plain: stop_reason=stop_sequence stop_sequence=5 text_ends_before_it=True
streamed: stop_reason=stop_sequence stop_sequence=5 text_ends_before_it=True
stop_sequence_check_succeeded
```

Bedrock itself names the matched sequence only in the plain reply. For the
streamed one the gateway names it, because the request gave exactly one; with
several it cannot ([known limitation](../../README.md#known-limitations)). If a request is refused, for example
because the account may not use the model, the probe prints
`stop_sequence_check_failed: a request did not complete`; the gateway's log on the
host says why.

After the switch, the broker command from step 5 no longer works as written.
The route knows only one model name, `lab-claude-text`, and the broker command
does not pass it. And the route that the switch above writes carries text only,
while MCP mode always offers tools, which the Bedrock backend then refuses. The
next section lets the route carry tool calls and gives the broker command the
options the Bedrock backend needs.

There is no command to switch back to the mock model. Delete the stack and
create a new host.

### A tool call by a real model

To let the route carry tool calls, run the switch with the word `tool-use`
first. It can be run after the command above, or in its place:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$host" 'sudo bash /opt/lab/repo/deploy/aws/use-bedrock.sh tool-use \
    us.anthropic.claude-haiku-4-5-20251001-v1:0 anthropic.claude-haiku-4-5-20251001-v1:0 \
    us-east-1 us-east-2 us-west-2'
```

Its last lines now say `with tool use` and `the gateway is up with the Bedrock
backend`.

First check what the model's request for a tool call looks like when it arrives.
The gateway's probe offers the model one tool, asks it to echo a word, and does
so twice, once plainly and once as a stream. It calls nothing:

```sh
cd "$repo/components/gateway"
uv run python lab_invoke.py "$aws_work/exchanger" \
  --keycloak-ca "$aws_work/ca/keycloak-ca.pem" \
  --as-ca "$aws_work/ca/as-ca.pem" \
  --gateway-ca "$aws_work/ca/gateway-ca.pem" \
  --dpop --tool-check
```

Expect this, and exit code 0:

```text
plain: stop_reason=tool_use tool=lab_echo input_holds_the_word=True
streamed: stop_reason=tool_use tool=lab_echo input_holds_the_word=True
tool_check_succeeded
```

Then run Claude Code through the broker in MCP mode, with the two options the
Bedrock backend needs: the model name the route knows, and the profile that
keeps a request within what the route allows:

```sh
cd "$repo/components/broker"
uv run python broker.py "$aws_work/exchanger" \
  --keycloak-ca "$aws_work/ca/keycloak-ca.pem" \
  --as-ca "$aws_work/ca/as-ca.pem" \
  --gateway-ca "$aws_work/ca/gateway-ca.pem" \
  --mcp-gateway-ca "$aws_work/ca/mcp-ca.pem" \
  --text-only --model lab-claude-text
```

In MCP mode the broker asks: `Echo the text LAB_TOOL_CALL with a tool you have
been given, then reply with what the tool returned.` It names no tool. The model
is shown the tools the signed-in user is allowed, asks for a call, Claude Code
makes it through the broker and the MCP gateway, and the model answers with the
result. The broker ends with the tools and the model's own words, which differ
from run to run but hold `LAB_TOOL_CALL`:

```text
MCP tools: mcp__lab__lab_echo
```

Without `--mcp-gateway-ca` the same command is the broker's ordinary text run
on this route: one prompt, no tools, and the model's reply. The fixed prompt was
written for the mock model, so a real model answers by asking what is meant.

Signed in as `synthetic-analyst`, the first line lists `mcp__lab__lab_add` as
well, and the model chooses between the two. The browser remembers the first
user and signs in again without asking: before this run, open
`https://127.0.0.1:8080/realms/claude-security-lab/protocol/openid-connect/logout`
and confirm. On the host, the MCP gateway's log
has a `tool_called` line naming the user and the tool, and the gateway's log has
a `bedrock event=response` line with Bedrock's request ID for each model
request ([look at the host](#look-at-the-host)).

[A tool call through the Bedrock adapter](../../docs/concepts/tool-call-on-bedrock.md)
shows what the gateway changes on the way to Bedrock and back, and what it
refuses.

To type to the model yourself, add `--interactive` to the same command and send
the broker's log to a file:

```sh
cd "$repo/components/broker"
uv run python broker.py "$aws_work/exchanger" \
  --keycloak-ca "$aws_work/ca/keycloak-ca.pem" \
  --as-ca "$aws_work/ca/as-ca.pem" \
  --gateway-ca "$aws_work/ca/gateway-ca.pem" \
  --mcp-gateway-ca "$aws_work/ca/mcp-ca.pem" \
  --text-only --model lab-claude-text \
  --interactive 2> "$aws_work/broker.log"
```

Claude Code's prompt appears, and the session lasts until you leave it, for at
most one hour after the sign-in
([what an interactive session is](../../components/broker/README.md#with-a-person-typing)).
[A demo to record](../../docs/demo.md) is a script for such a session.

### Change which models the host may call

The host's role may call only the models named when the stack was created. To
use another model on a running host, name it to the stack and then run the
switch again. Nothing on the host is replaced or restarted by the first part,
and the 3-hour power-off keeps counting.

Name the new models, in the terminal of step 2. This is Claude Sonnet 4.6,
which ran on 2026-12-19; the first ID is the inference profile's, the second
the model's own:

```sh
region="${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region)}}"
account="$(aws sts get-caller-identity --query Account --output text)"
model_arns="arn:aws:bedrock:$region:$account:inference-profile/us.anthropic.claude-sonnet-4-6,arn:aws:bedrock:*::foundation-model/anthropic.claude-sonnet-4-6"
echo "Model permissions are for Region: ${region:-NONE SET, stop here}"
```

Write the change: the models, and every other value as it is.

```sh
cd "$repo"
uv run python - "$aws_work" "$model_arns" <<'PY'
import json
import re
import sys
from pathlib import Path

kept = ["OwnerAddress", "TunnelPublicKey", "AdminPublicKey", "ClientPublicKey", "Commit", "ImageId",
        "SecondAddress", "SecondTunnelPublicKey", "SecondClientPublicKey", "Repository", "InstanceType"]
(Path(sys.argv[1]) / "models.json").unlink(missing_ok=True)
if not all(re.fullmatch(r"arn:aws:bedrock:[a-z0-9*-]+:(:foundation-model|[0-9]{12}:[a-z-]+)/[\w.:-]+", part) for part in sys.argv[2].split(",")):
    raise SystemExit("Not a list of Bedrock ARNs with a Region and an account: run the block above first")
(Path(sys.argv[1]) / "models.json").write_text(json.dumps(
    [{"ParameterKey": "ModelArns", "ParameterValue": sys.argv[2]}]
    + [{"ParameterKey": key, "UsePreviousValue": True} for key in kept]))
print("Models the host may call:", sys.argv[2])
PY
```

Give it to the stack and wait. If the first command is refused, for example
because the models are the ones already named, nothing is waited for and the
last line is not printed:

```sh
aws cloudformation update-stack --stack-name secure-claude-lab \
  --use-previous-template --capabilities CAPABILITY_IAM \
  --parameters "file://$aws_work/models.json" \
  && aws cloudformation wait stack-update-complete --stack-name secure-claude-lab \
  && echo "Models changed"
```

Then run the switch with the new model's two IDs, with or without `tool-use`.
Take the Regions from the inference profile's page in the Bedrock console:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$host" 'sudo bash /opt/lab/repo/deploy/aws/use-bedrock.sh tool-use \
    us.anthropic.claude-sonnet-4-6 anthropic.claude-sonnet-4-6 \
    us-east-1 us-east-2 us-west-2'
```

The broker's command does not change: the route's name stays `lab-claude-text`.
The models named before are no longer allowed; to keep them, put their ARNs in
`model_arns` as well, separated by commas.

## A second Mac

Optional. A second Mac can use the same host at the same time, with a tunnel key,
a client key and an allowed address of its own. Its person signs in as the lab's
second user, `synthetic-analyst`
([what differs between the two users](../../docs/concepts/two-users.md)). The
person who creates the host is called the owner here.

The second Mac's public values are given when the host is created, so do the
first two parts below before [step 2](#2-create-the-host). Nothing secret
travels in either direction. What matters is that nothing is swapped on the way:
whoever's keys the host is given can use the lab. Carry the files by a means you
trust.

**On the second Mac**, with the repository at the same commit and `uv sync` done,
do [step 1](#1-make-the-sessions-keys-on-the-mac) as written, load the paths, and
collect what the owner needs:

```sh
mkdir "$aws_work/for-the-owner"
cp "$aws_work/tunnel.pub" "$aws_work/as-public/exchange-client-jwks.json" "$aws_work/for-the-owner/"
curl --silent --fail https://checkip.amazonaws.com > "$aws_work/for-the-owner/address"
ssh-keygen -l -f "$aws_work/tunnel.pub"
echo "Give the owner the folder $aws_work/for-the-owner"
```

The folder holds the tunnel key's public half, the client key's public file and
this Mac's public address. Run the block on the network the Mac will use for
the session: the address is that network's, and a phone's hotspot can give a
different one each time it is joined. The line starting `256 SHA256:` is the tunnel key's
fingerprint; tell it to the owner separately from the folder.

**On the owner's Mac**, before writing the parameters in step 2, put that folder
in the session's folder under the name `second`, and print the fingerprint of the
key that arrived:

```sh
ssh-keygen -l -f "$aws_work/second/tunnel.pub"
```

It must be the one the second person read out. Give all three values or none:
the folder as it arrived has all three. Two Macs behind one router have the same
public address; that is fine, and the host then keeps its one firewall rule. Then
do step 2: the parameters
block now ends its line with `second Mac:` and that Mac's address. After
[step 3](#3-check-the-hosts-identity), give the second person the host's address
and the `SHA256:` fingerprint you compared there.

**On the second Mac again**, save the host's address and ask the host for its
key:

```sh
printf "The host's address: "
read -r host
```

Type the address the owner gave you and press Return. Then:

```sh
printf 'export host=%q\n' "$host" >> "${LAB_HOME:-$HOME/secure-claude-lab}/aws.env"
ssh-keyscan -t ed25519 "$host" 2>/dev/null > "$aws_work/known_hosts"
ssh-keygen -l -f "$aws_work/known_hosts"
```

The `SHA256:` value must be the one the owner gave you. If it is not, stop. Then
do [step 4](#4-open-the-tunnels) and
[step 5](#5-run-claude-code-through-the-broker) as written, signing in as
`synthetic-analyst`. The broker's run lists two tools for this user:

```text
MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

The second Mac needs no AWS access and runs no `aws` command. When the owner
deletes the stack, remove the session's files there too, with the last block of
[step 6](#6-delete-everything).

A key belongs to a Mac, not to a person: see
[what this does and does not protect](#what-this-does-and-does-not-protect).

The second machine can be a Windows 11 laptop instead:
[A Windows laptop joining the AWS host](README-windows.md) has its side in
PowerShell. The owner's side is the one above.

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
| 2026-12-06 | Steps 1 to 6 with [a second Mac](#a-second-mac) and the change of the second Mac's address, as [the lab's AWS user](#a-user-made-for-the-lab) | [record](../../workflow/releases/0.7.0/two-mac-live-run/outcome.md) |
| 2026-12-07 | The switch with tool use, followed by [a tool call by a real model](#a-tool-call-by-a-real-model) | [record](../../workflow/releases/0.9.0/real-model-tool-call/outcome.md) |
| 2026-12-08 | The switch with tool use and the tool call again, with [a session a person types in](#a-tool-call-by-a-real-model) for both users | [record](../../workflow/releases/0.10.0/broker-interactive-session/outcome.md) |
| 2026-12-10 | Steps 1 to 6 with the switch to Bedrock with tool use, and a session a person types in that was renewed three times | [record](../../workflow/releases/0.11.0/release-record.md) |
| 2026-12-19 | Steps 1 to 6 twice, as the lab's AWS user, with the switch to Bedrock with tool use for Claude Haiku 4.5 and for Claude Sonnet 4.6, and a session a person types in with each: 53 minutes with 17 renewals, and 28 minutes with 9 | [record](../../workflow/releases/0.18.0/real-model-long-session/outcome.md) |

Never run: a failed creation kept for reading; a host in a Region other than
`us-east-1`; and [the change of models](#change-which-models-the-host-may-call)
as this page gives it. That change was made twice on 2026-12-19 with the
values written on the command line, not read from a file. The 3-hour power-off was met once,
on 2026-12-19: the first host of that day no longer answered after its three
hours. Nobody watched it happen.

## Changing the host scripts

The rules the host keeps are checked without AWS by a rehearsal. It runs
`host-setup.sh` and `use-bedrock.sh` in an Amazon Linux 2023 container, as root, up
to the point where a real host is needed, and then makes about 325 checks. It does this twice, once as one Mac and once
with a second Mac's keys, where it makes about 365. It needs
Docker and takes a few minutes:

```sh
bash deploy/aws/rehearse.sh
```

It ends with `REHEARSAL PASSED`, and continuous integration runs it on every pull
request. It reads the files git tracks, as they are in your working folder, so add
a new file to git before rehearsing.

What it holds:

- **The generated files, whole.** Each service's unit, the rule script, the
  exchange policy and the Bedrock start command are compared with the copies in
  [`expected/`](expected). A changed command line, user or protection shows as a
  difference. To change one on purpose, change its expected copy in the same
  commit, so the change is seen in review.
- **Who can read and change what.** Every file in a service's folder is owned by
  that service's user and closed to others; no service user can open another's
  folder, write to the code, the units or the rule script, or use `sudo`.
- **Secrets stay put.** Each of the twelve secret files exists once on the whole
  machine, and none appears in the set-up log, plainly or encoded.
- **Listeners.** Five services, started from their units' commands, listen on
  `127.0.0.1` only, each as its own user.
- **The two unused services.** They are installed first, as the AWS image has
  them, with stand-ins running under the agent's names. After set-up both are
  gone, the stand-ins have been stopped, and the SSH server asks no program for keys.
- **A second Mac's keys.** With one Mac every generated file is exactly as before.
  With two, each tunnel key has the same limits on its own line and is probed in
  the same way, both client keys are registered, and a second Mac's keys that
  are incomplete, repeated or not public stop the script before anything is made.
- **The tunnel key, against a real SSH server.** With both limits, with the key's
  options alone and with the server's settings alone, the key forwards to an
  allowed port and is refused another port, the SSH server itself, a command, a
  terminal and a port back toward the Mac. A run with neither limit shows the same
  probes getting through, so a refusal means something. Every connection is closed
  between runs.
- **The rule that keeps the AWS role to the gateway's user.** The whole rule set is
  compared, also after being run twice and after a clean slate.
- **Refusals.** A client key file holding a private key, and bad input to the
  switch to Bedrock, stop the scripts before anything is made.

What it cannot show is what only a live host has: Keycloak and the authorization
server starting, `systemd` running the units, the role's credentials really being
refused, the stack's success signal, and Bedrock. Those parts of the script are
read as text for a few fixed lines, which is weaker. A change to them still needs
a live run.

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
- **A key belongs to a Mac, not to a person.** With [a second Mac](#a-second-mac)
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
- **One user per service.** A service cannot read another's keys. Only the LLM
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
  [limited in several ways](#a-user-made-for-the-lab): its roles sit under a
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
