# A real model on Amazon Bedrock

Part of [the lab's servers on AWS](README.md). The blocks here use `$repo`, `$aws_work` and
`$gateway_host` as that page's steps 1 to 4 set them, in the same terminal.
Do this after that page's step 5 and before its step 6.

Until now the mock model has answered. This switches the model gateway on the gateway host to
Amazon Bedrock, using the role the stack gave that host. Nothing here touches the identity host. It needs the administrator's
key from [the guide](README.md#1-make-the-sessions-keys-on-the-mac)'s step 1. Each request then costs a
little: the route allows at most 10,000 output tokens for one reply. Your account must be allowed to
use the model, and it must be the one you named in `model_arns` in its [step 2](README.md#2-create-the-hosts); to use
another, first [change which models the host may call](#change-which-models-the-host-may-call).

The script takes, in this order: what the gateway asks Bedrock for (a model ID
or an inference profile ID), the model behind it, and every Region a request may
be served from. For Claude Haiku 4.5 through the `us.`
inference profile:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$gateway_host" 'sudo bash /opt/lab/repo/deploy/aws/use-bedrock.sh \
    us.anthropic.claude-haiku-4-5-20251001-v1:0 anthropic.claude-haiku-4-5-20251001-v1:0 \
    us-east-1 us-east-2 us-west-2'
```

It writes the gateway's routes file as the gateway's own user, restarts that one
service with `--backend bedrock`, and ends with `the gateway is up with the Bedrock
backend`. Nothing else on the gateway host changes.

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

After the switch, the broker command from [step 5](README.md#5-run-claude-code-through-the-broker) no longer works as written.
The route knows only one model name, `lab-claude-text`, and the broker command
does not pass it. And the route that the switch above writes carries text only,
while MCP mode always offers tools, which the Bedrock backend then refuses. The
next section lets the route carry tool calls and gives the broker command the
options the Bedrock backend needs.

There is no command to switch back to the mock model. Delete the stack and
create a new host.

## A tool call by a real model

To let the route carry tool calls, run the switch with the word `tool-use`
first. It can be run after the command above, or in its place:

```sh
ssh -i "$aws_work/admin" -o IdentitiesOnly=yes \
  -o UserKnownHostsFile="$aws_work/known_hosts" -o StrictHostKeyChecking=yes \
  "ec2-user@$gateway_host" 'sudo bash /opt/lab/repo/deploy/aws/use-bedrock.sh tool-use \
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
and confirm. On the gateway host, the MCP gateway's log
has a `tool_called` line naming the user and the tool, and the gateway's log has
a `bedrock event=response` line with Bedrock's request ID for each model
request ([look at a host](README.md#look-at-a-host)).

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

## Change which models the host may call

The gateway host's role may call only the models named when the stack was created. To
use another model on a running host, name it to the stack and then run the
switch again. Nothing on either host is replaced or restarted by the first part,
and the 3-hour power-off keeps counting.

Name the new models, in the terminal of the guide's step 2. This is Claude Sonnet 4.6,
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
        "SecondAddress", "SecondTunnelPublicKey", "SecondClientPublicKey", "Repository", "InstanceType",
        "SubnetId", "GatewayAddress"]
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
  "ec2-user@$gateway_host" 'sudo bash /opt/lab/repo/deploy/aws/use-bedrock.sh tool-use \
    us.anthropic.claude-sonnet-4-6 anthropic.claude-sonnet-4-6 \
    us-east-1 us-east-2 us-west-2'
```

The broker's command does not change: the route's name stays `lab-claude-text`.
The models named before are no longer allowed; to keep them, put their ARNs in
`model_arns` as well, separated by commas.

## When you have finished

Both hosts still run and still cost money. Go back to the guide and
[delete everything](README.md#6-delete-everything).
