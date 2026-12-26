# Known limitations

Every limit of the lab that is known, with its detail. The
[root README](../README.md#known-limitations) has the same list in one line each.
The lab is accepted for synthetic identities and disposable keys only, with one
exception that is listed below: the GitHub tokens of an optional part. Read this
page before borrowing any part of it.

- **Lab acceptance only.** Every gate was accepted for the synthetic lab. None
  of this is production-ready.

The rest are in five groups, the ones about security first.

## Who can get a key or a token

- **The exchange client key sits on the laptop.** The broker authenticates to
  the authorization server with an RSA key file, so whoever can read that file
  can ask for tokens as the broker does. In production that authority belongs
  in a service of its own, away from the laptop (the reasoning is in the
  [Component 6 design](component-06/design-spec.md), a record of that time).
- **The sign-in at Keycloak is tied to the DPoP key, the sign-in code and the ID
  token are not.** Keycloak refuses a sign-in without a proof and names the key in
  the tokens it issues; a Keycloak container left running from before 0.11.0
  does not refuse, and nothing reports it, so recreate it after updating. The code is tied only to its PKCE verifier, and the ID
  token works for whoever holds it for one minute, once per kind of token, with
  the exchange client's assertion. Commands that have no session key (the
  stand-alone sign-in, the token exchange check and Bearer mode) sign in with a
  software key made for that one sign-in
  ([diagram](concepts/tokens-and-modes.md#the-sign-in-at-keycloak-is-tied-to-the-key-too)).
- **The software DPoP key can be extracted** by a debugger with macOS
  Developer Tools authorization
  ([evidence](component-06/debugger-extraction-verification.md)).
- **Renewal keeps a refresh token in the broker's memory.** For up to an hour an
  interactive broker holds a Keycloak refresh token. It is tied to the session's
  DPoP key, so a copy is useless without that key, and Keycloak replaces it at
  each use; it is never written to a file, a log or Claude Code's environment.
  With the software signer the key is in the same memory, so whoever can read
  that memory has both. With `--secure-signer` the key cannot be copied.
- **One sign-in is good for one hour with each key, as long as the identity
  provider's sessions last under a day.** The authorization server accepts each ID
  token once for each kind of token, and accepts the ID tokens of one sign-in with
  one DPoP key for one hour after the first. It remembers that first use for a
  day; an identity provider that still issues ID tokens for the same sign-in a
  day later would get a second hour. The hour is counted for each key because
  Keycloak gives every sign-in from one browser the same name (`sid`) and each
  broker makes its own key. So the server does not tie a sign-in to one key: what
  ends a browser's sign-in is Keycloak, after one hour (`ssoSessionMaxLifespan`
  in the realm file). Tokens without a key (Bearer mode) have no such hour.
- **A person disabled at Keycloak keeps a running session for up to five
  minutes.** The next renewal is refused and the session ends when the tokens it
  already has expire. Nothing revokes a gateway token before its end.
- **On AWS, a key belongs to a Mac, not to a person.** A second Mac can use the
  host with a tunnel key and a client key of its own, but neither key says who
  is signed in: either Mac's keys work for either synthetic user. Only the token
  is personal. Run on AWS with two Macs on 2026-12-06
  ([record](../workflow/releases/0.7.0/two-mac-live-run/outcome.md)).
- **The signing helper is an unsigned local build**, the Secure Enclave one on a
  Mac and the TPM one on Windows, and detects screen lock by polling every
  250 ms.
- **A signing helper works for one set of addresses**, compiled into it. The
  broker refuses one built for another set; nothing stops a person from building one.

## What a server or a host is trusted with

- **On AWS, one host holds everything.** This describes every run on AWS so
  far, and the steps up to release 0.19.0. Since 0.20.0 the steps make two
  hosts, an identity host and a gateway host, which have not run on AWS yet;
  this entry is rewritten when they have
  ([what two hosts change](../deploy/aws/README.md#what-this-does-and-does-not-protect)).
  With [`deploy/aws`](../deploy/aws/README.md) as it was,
  the token signing key, the sign-in service and the AWS role share one host. In
  the first live Bedrock run the signing key stayed on the Mac and only the
  gateway, with the role, was on AWS. Each service
  runs as its own user there, and the host lives for hours. The signing key is a
  file on the host's encrypted disk, not a key in AWS KMS. The Mac's SSH key can
  only open tunnels; an administrator's key exists only if asked for, and whoever
  holds it then controls the host. The AWS user that creates the
  host cannot give itself more and cannot delete what the lab did not make, but its
  key can still run hosts in the account and call Bedrock. Both were run on AWS on
  2026-12-04 ([record](../workflow/releases/0.6.0/aws-hardening-live-run/outcome.md)).
- **With GitHub's tool server added, the MCP gateway connects out and holds real
  secrets.** This is the one exception to "synthetic identities and disposable
  keys only", agreed on 2026-12-18
  ([decision 0008](../workflow/decisions/0008-an-outside-tool-server-in-one-merged-list.md)).
  The gateway holds a GitHub fine-grained token for each lab user, read at start
  from files only that user of the Mac can read, and sends GitHub the token of
  the user who asks. It refuses a classic token, and that is the only thing it
  can check: a fine-grained token that reaches private repositories or an
  organization works just as well, so the narrowness is the doing of whoever
  makes the tokens. Both tokens belong to one GitHub account, so GitHub sees one
  account. What a model writes into a tool call, which can include words from
  the prompt, goes to GitHub; what comes back, text that anyone on GitHub may
  have written, goes to the model as it is, and the gateway checks only its
  shape. GitHub's certificate is checked against the HTTP library's list of
  authorities, not the Mac's. The gateway reads GitHub's reply only when it is a
  stream of exactly one event with one complete result; if GitHub's server
  starts to send progress messages, its tools stop working here. Without the
  optional part, none of this applies: the gateway connects to loopback only
  ([how to add it](../components/gateway/README-mcp.md#add-githubs-tool-server)).
- **Some rules are the broker's alone.** A person who runs a changed broker, or
  another program with the same client key and their own sign-in, is still held
  by every server: to their own tools, to tokens of five minutes tied to one
  key, and to the hour. No server holds them to the rest. The mock model
  accepts any tools and a Bedrock route with tool use up to sixteen of any name, so Claude Code's built-in ones
  are off only because the broker turns them off. That Claude Code gets no AWS
  credential or other variable of the person's, sends no telemetry, and loads no
  settings, hooks or tool servers of the person's own is the broker's doing too.
  No server limits how often one person may ask or how many requests they send at
  once (the Bedrock adapter serves one at a time for everyone, so one person can
  keep it busy), stops a body that arrives slowly before about 30 seconds, sets
  the pace of renewal, or can tell whether a key is held in hardware. Read from
  the code on 2026-12-15, not tried with a changed broker
  ([what stands behind the broker](concepts/broker-failure-map.md#what-stands-behind-the-broker)).
- **No mutual TLS.** HTTPS verifies the server's certificate only; no server
  asks for or checks a client certificate. Every live Bedrock run reached the
  gateway through SSH forwarding with server-verified HTTPS inside it.
- **The broker knows a tool call by its header.** It goes by the `Mcp-Method`
  header alone. A tool call sent without it is refused by the MCP gateway, and
  the broker's exit code can still be 0. Claude Code sends the header.

## What the lab does not do

- **The broker is a smoke harness.** It launches Claude Code for one fixed
  prompt with its built-in tools disabled, or for a second fixed prompt in MCP
  mode, where the lab's MCP tools are the only ones it may call. With `--interactive` a person types instead
  ([how](../components/broker/README.md#with-a-person-typing)); the model is under
  the same restrictions, but the person can run a shell command or attach a
  file from Claude Code's prompt, and the result goes to the model. A fixed
  prompt has the five minutes of its tokens. An interactive session is renewed
  for at most one hour after the sign-in, and then ends; a new session is a new
  sign-in. The end at one hour is proven by tests and has not been reached in a
  live run: the longest lasted 53 minutes
  ([record](../workflow/releases/0.18.0/real-model-long-session/outcome.md)).
- **An interactive session is recorded on disk while it runs.** Claude Code
  keeps the conversation in the broker's temporary folder, which only your
  account can read and which the broker deletes at the end. A broker killed
  with no chance to clean up leaves it behind.
- **Text and tool calls only on Bedrock.** Images, thinking and prompt caching
  are rejected by the Bedrock backend, and so is tool use unless the route lists
  the capability `tool_use`. Tool use there is proven with the real Claude Code
  and a stand-in for Bedrock, and by live runs on 2026-12-07 and 2026-12-08 with
  Claude Haiku 4.5 ([record of the first](../workflow/releases/0.9.0/real-model-tool-call/outcome.md)),
  and by two typed sessions on 2026-12-19, one with Claude Haiku 4.5 and one with
  Claude Sonnet 4.6 ([record](../workflow/releases/0.18.0/real-model-long-session/outcome.md));
  no other model has been tried. A model
  cannot be made to call a tool (`tool_choice`), a tool's result must be text,
  and a tool call cut off by the output limit breaks the stream
  ([what is translated and refused](concepts/tool-call-on-bedrock.md)).
  With the mock model, requests that offer tools pass through, which MCP mode
  relies on. The Bedrock adapter supports one route and caps output at 10,000 tokens.
- **A Bedrock reply that sends nothing for 15 seconds is ended.** The gateway
  waits at most 15 seconds for the next piece of a reply (`read_timeout` in
  [`bedrock.py`](../components/gateway/bedrock.py), function `workload_client`),
  and the broker waits as long for the gateway
  ([`broker.py`](../components/broker/broker.py), function `https_client`). When
  none comes before a reply has begun, the broker answers 504, Claude Code shows
  "API Error: 504" and tries once more by itself; when the silence falls
  between two pieces, the reply ends with an error event. Seen live on 2026-12-19 with Claude Sonnet 4.6,
  twice, on a request for a 1,500-word text; the cause of the silence is not
  known, and Claude Haiku 4.5 answered the same request
  ([record](../workflow/releases/0.18.0/real-model-long-session/outcome.md#findings)).
  Asking for a shorter text worked.
- **One request at a time, twice over.** The broker sends one request at a
  time, model and MCP together, so a second waits for the first
  ([what it costs](../components/broker/README.md#what-it-costs-in-time)). The
  Bedrock adapter serves one request at a time for all users together and
  refuses a second with status 429 while it is busy, so one person's long reply
  keeps every other user of that gateway out until it ends.
- **A streamed Bedrock reply with several stop sequences does not say which
  matched.** For an ordinary reply, live Bedrock names the matched sequence and the
  gateway passes it on. For a streamed reply, Bedrock reports only that a stop
  sequence matched (checked live on 2026-12-03 with Claude Haiku 4.5,
  [record](../workflow/releases/0.5.0/bedrock-stop-sequence-live/outcome.md)). When
  the request gave one stop sequence the gateway names it itself; when it gave
  several, the reply has the stop reason `stop_sequence` and a `stop_sequence` of
  `null`. The one-sequence case was seen against live Bedrock on 2026-12-04
  ([record](../workflow/releases/0.6.0/aws-hardening-live-run/outcome.md)).
- **The MCP tool call is scripted.** Claude Code, through the broker, lists the
  tools a user is allowed and calls `lab_echo`, because the mock model is written
  to ask for that one tool once, and then for GitHub's `get_file_contents` if it
  is offered too. With the Bedrock backend on a route with tool
  use a real model can choose the tool
  ([the procedure](../deploy/aws/bedrock.md#a-tool-call-by-a-real-model)); that was
  run live on 2026-12-07 and again on 2026-12-08 with one model, and on 2026-12-19 with a second. The MCP gateway offers tools only,
  from the mock tool server and, if added, GitHub's. An ordinary MCP client cannot use the gateway directly, having no
  DPoP key.
- **Every service listens on loopback only.** The six service addresses can be
  changed with one file ([how](other-addresses.md)), which changes names and
  ports: by default 8080 (Keycloak), 8081 (authorization server), 8082 (gateway),
  8083 (MCP gateway), 8765 (mock) and 8767 (mock tool server). A service still
  binds to `127.0.0.1`, the two mocks cannot be on another host, and the sign-in
  callback is fixed at `127.0.0.1:8766`. Services on separate hosts are not
  supported yet.

## On Windows

- **On Windows, the laptop side only.** The broker and
  Claude Code run on Windows 11 from PowerShell
  ([how](../deploy/aws/README-windows.md)); no server component does, and the
  host is created from a Mac. The client key's access list allows the user, the system and the
  Administrators group, so an administrator of the laptop can read the key
  without first taking the file; on a Mac that takes `root`. The broker ends
  Claude Code on Windows by ending its job, with no request to finish first.
  When the person signs out of Windows or shuts it down during a session, Claude
  Code is ended but the session's folder may be left in the temporary folder.
  Windows 10, Windows on ARM and `cmd.exe` were not tried.
- **On Windows, the TPM-held key has a name in the user's key store.** Windows'
  TPM key store makes no key without a name, so for as long as a session lasts
  its key can be found and opened by any program running as the same user. The
  helper makes the key with a random secret that only its own memory holds, and
  a program that has no secret to give is refused a signature; but it can delete
  the key, which ends the session. A program that could also read the helper's
  memory, as a debugger run by the same user can, would have the secret; if it
  had copied the key's file from the store as well, it could put the file back
  after the session and go on using the key on this laptop, though on no other
  machine. That was not tried. What such a key is good for is bounded by the
  tokens bound to it: five minutes for a gateway token, an hour for the sign-in. A helper that is stopped by force leaves its key
  in the store until the next helper starts and deletes it; nobody has the
  secret for it. The TPM signs on a locked screen: refusing then is the helper's
  own check, with nothing in the hardware behind it, where macOS also ties a
  Secure Enclave key to an unlocked Mac. Tried on one laptop, with a TPM 2.0
  made by Intel
  ([the comparison](../components/broker/native/README.md#a-tpm-held-key-and-a-secure-enclave-one)).
- **On Windows, the model is told the laptop's user name.** Claude Code tells the
  model where its memory folder is. The broker puts that folder in the user's
  temporary folder, whose path on Windows contains the user name. On a Mac the
  path has no name in it.

## What was and was not checked

- **The daily check with the newest Claude Code covers fixed prompts on Linux only.**
  Every day, and on every push, a job installs the newest Claude Code and runs it
  through the broker and the gateways in three checks with two fixed prompts
  ([how it works](concepts/claude-code-release-check.md)). A session a
  person types in is not part of it, and neither is Claude Code on Windows: the
  checks start the gateway, which does not run there. Both are tried by hand. The
  job is not required for a merge, so a pull request can merge while it is red.
  GitHub can delay or skip a daily run, and stops them after 60 days in which
  nothing changes in the repository; nothing turns red when it does.

## Checks that were planned but not completed

- Reachability of the local lab's own services from a second device. With the
  servers on AWS it was checked on 2026-12-06: nothing on the Mac's tunnel
  ports, or on the host's service ports, answered another machine. The
  broker's own listener was not part of that check
  ([record](../workflow/releases/0.7.0/two-mac-live-run/outcome.md)).
- Calling the gateway with a debugger-recovered token and key (Component 6).
- Observing the operating system refuse signing during screen lock,
  independently of the helper's own lock check (Component 7).
- Reading the AWS bills: the final November invoice for the first live Bedrock
  run, and what the runs of 0.5.0, 0.6.0 and 0.7.0 were charged. The estimate for
  the first, about $0.04, and the budget alert's verified recipient are
  [recorded](../workflow/releases/0.2.0/close-pending-checks/billing-check.md); no
  alert email has been observed arriving (Component 8).
