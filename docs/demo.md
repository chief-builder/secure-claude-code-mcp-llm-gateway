# A demo to record

A script for a recording of about five minutes: you start Claude Code through
the broker and type to a real model on Amazon Bedrock, with the lab's tools.
It shows two sessions, one for each synthetic user. A session is renewed
by the broker and can last an hour, so there is no need to hurry.

[Sixteen slides](media/secure-claude-code-deck.pdf) show one run of this script, on
2026-12-08, with screenshots of each scene.

## Before you record

1. Create the host and open the tunnels:
   [the AWS README](../deploy/aws/README.md), steps 1 to 4. In step 1 also make the
   administrator's key: the switch to Bedrock and the closing shot need it.
2. Switch the host to Bedrock with tool use:
   [Optional: use Amazon Bedrock](../deploy/aws/README.md#optional-use-amazon-bedrock)
   and [A tool call by a real model](../deploy/aws/README.md#a-tool-call-by-a-real-model),
   up to and including the `--tool-check` run.
3. Open two terminal windows side by side, both with the lab's paths loaded.
   The left one is for Claude Code. Make it at least 100 columns wide.
4. In the browser, sign out of Keycloak so that the sign-in page is part of the
   recording: open
   `https://127.0.0.1:8080/realms/claude-security-lab/protocol/openid-connect/logout`
   and confirm.

## Scene 1: sign in, and Claude Code starts

In the right window, follow the broker's log. It is empty until the broker
starts:

```sh
touch "$aws_work/broker.log"
tail -f "$aws_work/broker.log"
```

In the left window, start the broker:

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

The browser opens. Sign in as `synthetic-employee`, password
`synthetic-local-only`. Back in the left window the broker prints when the
session ends, and Claude Code's prompt appears.

What to say: one sign-in. The broker now holds two short-lived tokens, bound to
a key it made for this session. Claude Code was given neither, only a secret
for the broker's own address on this Mac.

## Scene 2: a question for the model

Type:

```text
In about 150 words: what is a DPoP proof, and why is a stolen access token useless without the key?
```

The answer arrives as a stream. In the right window, each request has a broker
line and the gateway's request ID, and nothing of what was typed.

What to say: the request went from Claude Code to the broker, which added the
token and a fresh proof, through the tunnel to the gateway on AWS, and from
there to Bedrock with the host's own role. The Mac holds no AWS credential.

## Scene 3: a tool the user may call, and one they may not

Type:

```text
Use a tool to echo the text HELLO_FROM_THE_DEMO, then tell me what came back.
```

Claude Code shows the call to `lab_echo` and the model reports the result. Then
type:

```text
Add 2 and 3 with a tool.
```

The model answers that it has no tool for adding. The MCP gateway's policy
gives `synthetic-employee` the tool `lab_echo` only; `lab_add` was never shown
to this user.

Leave Claude Code: Ctrl-C twice. The broker exits and the temporary folder is
gone.

## Scene 4: the second user

Sign out in the browser (the address in "Before you record"); without that,
Keycloak signs the next session in as the first user with no question. If a
password manager fills the form, check it chose the right user. Then start the
broker again in the left window with the same command as in scene 1. Sign in as
`synthetic-analyst`, same password. Type:

```text
Add 2 and 3 with a tool.
```

This time the model calls `lab_add` and answers 5. Same Mac, same services, a
different person: the token says who, and the policy says what.

To finish, either leave with Ctrl-C twice, or stay on the prompt until the
broker ends the session itself: at the time it printed at the start, Claude
Code is stopped and the broker says the session is over.

## Optional closing shot: the host's own record

On the host, the MCP gateway's log has one `tool_called` line for each call,
naming the user and the tool, and the gateway's log has a `bedrock
event=response` line for each model request:
[Look at the host](../deploy/aws/README.md#look-at-the-host).

## Afterwards

Delete the host: [the AWS README](../deploy/aws/README.md), the step that
deletes the stack and checks nothing is left.

## What not to type

At Claude Code's prompt a line starting with `!` runs a shell command on your
Mac, and `@` with a path attaches a file. Both end up in what is sent to the
model, and in the recording. The script above uses neither.

## What you will see that is not part of the lab

- Two warnings from Claude Code when it starts: prompt caching is off, and it
  does not recognise the model name `lab-claude-text`. Both are expected.
- A line "Resume this session with" when Claude Code ends. The session it names
  was in the folder the broker deleted.
- A real model's words differ from run to run. The tool calls and the refusal
  do not.
