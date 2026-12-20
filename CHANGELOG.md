# Changelog

What changed in each release, for someone using the lab. Newest first.

## 0.18.0 — A tool server the lab did not write, and long sessions with real models

GitHub's own MCP server can sit behind the MCP gateway beside the mock one, two
real models each held a long typed session on AWS, and a signing helper that
stops is now named as the cause
([record](workflow/releases/0.18.0/release-record.md)).

### For someone running the lab

- **A tool policy file made before 0.18.0 has to be written again**, if you use
  the MCP gateway. The file now also says which tool server owns each tool, and
  the gateway does not start with the old form: it ends with "MCP gateway CA,
  tool policy, tool server credential or GitHub token configuration invalid".
  Write the file again with the `printf` line of
  [the MCP guide's first block](components/gateway/README-mcp.md#run-it); the
  rest of the lab folder keeps working. A host on AWS is always made new and
  needs nothing.
- **Nothing else has to be done.** No dependency changed. The same `printf` line
  changed in [the guide for other addresses](docs/other-addresses.md), for a lab
  that uses one; no other command that sets up or runs the lab changed. A Secure Enclave helper built under
  0.17.0 needs no rebuild.

### What is new

- **GitHub's own tool server behind the MCP gateway**, at its read-only address,
  beside the mock tool server. Claude Code sees one tool list at one address;
  the policy file names the servers, which server owns each tool and which user
  may use it. The gateway holds one GitHub token for each lab user, never sends
  it to another server and never writes it to a log or a reply. When one server
  fails, the other's tools are still listed, and a token GitHub refuses is
  reported as a failed tool server, not as the user's fault. This is optional,
  and it is the one part of the lab that uses something real: two fine-grained
  tokens that you make, for public repositories only, read-only, and revoke
  afterwards
  ([how to add it](components/gateway/README-mcp.md#add-githubs-tool-server),
  [the idea in diagrams](docs/concepts/two-tool-servers.md),
  [why it was decided this way](workflow/decisions/0008-an-outside-tool-server-in-one-merged-list.md),
  [the live run](workflow/releases/0.18.0/outside-tool-server/live-run.md)).
- **Long typed sessions with two real models on Amazon Bedrock.** Claude Haiku
  4.5 for 53 minutes and Claude Sonnet 4.6 for 28 minutes, each through the
  whole path on an AWS host with the Secure Enclave key: 17 and 9 renewals
  without a new sign-in, replies arriving as a stream, tool calls, and
  interrupts. No code changed. 4 of 79 requests waited for another, 1.5 seconds
  at most, and no request failed after an interrupt
  ([record](workflow/releases/0.18.0/real-model-long-session/outcome.md)).
- **The MCP gateway reads a reply that is a stream of one finished answer**,
  the form GitHub's server answers in, and refuses any other stream. A tool
  result's structured part may now be a list as well as an object.
- **The mock model makes a second tool call** when a second tool server's tool
  is offered, so the path through both servers can be run without a real model.

### Fixed

- **A signing helper that ends during a session was reported as if you had
  stopped the broker**, with exit code 130. The broker now prints "The broker
  stopped: the signing helper stopped, or gave an answer the broker cannot use.
  It stops when the screen locks. Start the broker again for a new session.",
  logs `session_failed` and exits with 1. The Mac's helper stops when the screen
  locks, which a long session is likely to meet.
- **One Ctrl-C with `--secure-signer` printed a Python traceback.** It no longer
  does.
- **Pages that the code had left behind** were brought in line with it: for
  example, tokens are renewed when two minutes are left, not every five minutes,
  and the signing helper signs for four addresses, not three.

### Known and not fixed

- **A Bedrock reply that sends nothing for 15 seconds is ended**, and Claude
  Code shows "API Error: 504". Seen twice with Claude Sonnet 4.6 on a request
  for a long text; asking for a shorter one worked
  ([limitation](docs/limitations.md)).
- One reply in 68 from Bedrock was refused by the gateway for the order of its
  events, once, and the cause is not known; sending the line again worked.
- Bedrock refused three models that its console lists, for reasons of the AWS
  account. Try a model in the console before naming it to the stack.
- A tool of GitHub's server that asks for an argument other than `owner` and
  `repo` as a request header does not work until the gateway's table names it.
- Stopping the broker a second time while it clears up can still print a
  traceback; the exit code is right. The
  [roadmap](workflow/ROADMAP.md#backlog) has the rest.

## 0.17.0 — The broker says why it stopped

A broker that stops now prints the reason in one line. Around that, the broker's
failures were mapped and its checks proven, its cost in time was measured, and a
daily check runs it with the newest Claude Code. Nothing in this release was run
on AWS ([record](workflow/releases/0.17.0/release-record.md)).

### For someone running the lab

- **Nothing has to be done.** Apart from pointing at the new line, the
  quickstart, the MCP guide, the AWS guide and the Windows guide are as they
  were. No command, dependency or signing helper changed. A lab folder and a
  helper made under 0.16.0 keep working.

### What is new

- **One line that says why the broker stopped**, just before `session_failed`,
  such as `The broker stopped: Keycloak gave no answer. Is it running?`. It tells
  apart a refused client key, each of the four servers being down, answering with
  an error or showing a certificate that has expired, a sign-in that was not
  finished, a missing Claude Code and more. The words are fixed and never come
  from an error, a file or a server, so nothing secret can be in them
  ([every reason](docs/broker-failure-points.md#what-the-broker-says-when-it-stops)).
  The exit code and the log's events did not change.
- **A daily check with the newest Claude Code.** A job on GitHub installs it every
  day and on every push, and runs the three offline checks with fixed prompts, on
  Linux, without an account
  ([how it works](docs/concepts/claude-code-release-check.md)). It is not required
  for a merge. Interactive sessions and Windows are not in it.
- **A map of where the broker can fail.** [Every point](docs/broker-failure-points.md),
  with what is seen and the test that covers it, and
  [the idea in diagrams](docs/concepts/broker-failure-map.md), which also says what
  a server still refuses when someone replaces the broker. Each check that
  protects a key, a token or the local boundary has a test; the few without a
  proof that the test can fail are listed with the reason.
- **What the broker costs in time.** About 1 millisecond for a small request with
  the software key and about 8 with the Secure Enclave key, on one Mac with the
  mock model. Its one real cost is that it takes one request at a time: a second
  one waits for the whole of the first reply
  ([figures](workflow/releases/0.17.0/broker-timing/outcome.md)).

### Fixed

- **An error the broker did not expect ended in a Python traceback**, for example
  a client key on a curve the library does not know. It now ends like any other
  failure, with a line that says what the broker was doing.
- **The sign-in forgot why it failed.** The stand-alone sign-in now names the check
  that failed in place of "Login denied or token validation failed", and the
  browser gets an answer when the connection to Keycloak is lost.

### Known and not fixed

- A signing helper that ends during a session is still reported as if you had
  stopped the broker (exit code 130).
- Claude Code still sees 502 for every refusal of the model gateway, a busy model
  among them. With Bedrock, a request sent just after one you interrupted can fail
  this way. The [list of faults](docs/broker-failure-points.md#faults-found-while-making-this-list)
  and the [roadmap](workflow/ROADMAP.md#backlog) have the rest.

## 0.16.0 — Plainer documentation, separate hosts decided, two small fixes

No new feature. The two main pages were rewritten to be easier to read, the
split of the AWS host into two was decided before any of it is built, and two
small faults were fixed. Nothing in this release was run on AWS
([record](workflow/releases/0.16.0/release-record.md)).

### For someone running the lab

- **Nothing has to be done.** No command in the quickstart, the MCP guide, the
  AWS guide or the Windows guide changed, and neither did a dependency or
  either signing helper. A lab folder made under 0.15.0 keeps working.

### What changed

- **A plainer README.** The root [`README.md`](README.md) is rewritten in
  simpler words and brought up to 0.15.0: the Windows laptop side, the helper
  for the Trusted Platform Module, and the test counts.
- **An AWS guide that is easier to follow.** [`deploy/aws/README.md`](deploy/aws/README.md)
  starts with a list of its six steps and shows the last runs as a table. No
  command block, heading or link changed.
- **Separate hosts are decided, not built.** Identity (Keycloak, the
  authorization server and the signing key) and the gateways (with the Bedrock
  role) will run on two AWS hosts made by one stack, joined by one SSH tunnel
  that carries the gateways' fetch of the public keys. Every listener stays on
  loopback and no component code changes
  ([decision 0007](workflow/decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)).
  Today one host still holds everything.

### Fixed

- **A refusal from Bedrock is logged under the right category.** The gateway's
  line `bedrock event=sdk_error category=… code=…` said `UnexpectedError` for
  every refusal the AWS library knows by name, such as a throttle or access
  denied. It now says `ClientError`. The status the gateway answers did not
  change. [When a request fails](docs/concepts/when-a-request-fails.md) says
  what each category means.
- **The two AWS host scripts refuse a word they do not know.**
  `deploy/aws/host-setup.sh` ran the whole set-up for a misspelt word such as
  `prepar`; it now accepts no word or `prepare` and nothing else.
  `deploy/aws/use-bedrock.sh` took `prepare` for the model's name when its two
  words were swapped; it now refuses either word out of place, and a word that
  starts with `-`. A misspelt word where the model belongs can still be taken
  for a model's name.

### Looked into and closed

- **The live Keycloak tests on a freshly started Keycloak.** Two runs had
  failed in the 0.13.0 release checks. Ten fresh starts did not fail, also with
  Keycloak held to a third of a CPU, so nothing was changed
  ([record](workflow/releases/0.16.0/keycloak-live-tests-cold-start/outcome.md)).

## 0.15.0 — On Windows the session's key is held in the TPM

On a Windows 11 laptop the broker can now keep the session's DPoP key in the
machine's Trusted Platform Module (TPM), as the Secure Enclave keeps it on a
Mac. It was run live from a Windows laptop joined to an AWS host, with the mock
model and with a real model on Amazon Bedrock
([record](workflow/releases/0.15.0/release-record.md)).

### For someone running the lab on a Mac

- **Nothing has to be done.** The Secure Enclave helper's source, the
  dependencies and every command in the quickstart, the MCP guide and the AWS
  guide are the same as in 0.14.0. A lab folder and a helper made under 0.14.0
  keep working.

### What is new

- **A signing helper for Windows.** `native/build_signer.py` builds it on the
  laptop with the C# compiler that is part of Windows; nothing is installed.
  Started with `--secure-signer`, the broker signs every proof with a P-256 key
  that the TPM made for this one session and that cannot be exported. The
  section [The key in the TPM](deploy/aws/README-windows.md#the-key-in-the-tpm)
  has the two commands.
- **The same rules as the Mac's helper.** It signs only for the four addresses
  compiled into it, refuses a request that is not exactly a request, and makes
  no key while the screen is locked. Locking the screen during a session ends
  the session. The key is deleted when the helper ends, however it ends: closed
  input, Ctrl-Break, a closed window, or the broker being killed.
  [The laptop side on Windows](docs/concepts/windows-laptop.md) compares the two
  helpers.
- **A real model from Windows.** The live run ended with Claude Haiku 4.5 on
  Amazon Bedrock calling a tool through both gateways, from the Windows laptop
  with the key in its TPM. 0.14.0 had listed this as not tried.
- **Tests that run without a TPM.** Continuous integration's Windows machine has
  none, so the tests build a variant of the helper that differs only in the key
  store it uses, and a list of 16 deliberate mistakes in the helper must be
  noticed. The 49 hardware tests run on a laptop that has a TPM.
- **Five videos brought up to date**, listed in [the docs index](docs/README.md).

### Changed

- **`--secure-signer` is no longer refused on Windows.**
- **The broker's client for a signing helper** reads the helper's answers on a
  thread on Windows, where a pipe cannot be waited on as on a Mac. On a Mac it
  works as before.

### Limits of the key in the TPM

- **The key has a name in the user's key store** while the session runs. Another
  program of the same user cannot sign with it, because it does not know the
  key's secret, but can delete it, which ends the session.
- **The screen lock is the helper's own check**, made when it starts and before
  each signature. On a Mac the key is also made usable only while the Mac is
  unlocked.
- **The helper is an unsigned local build**, as on a Mac.
- Tried on one Windows 11 laptop with a TPM 2.0, Windows PowerShell 5.1, as an
  ordinary user. Not tried: Windows 10, Windows on ARM, `cmd.exe`, PowerShell 7,
  a laptop without a TPM.
- Typing Ctrl-Z in a window where a session was just ended can print stray
  characters, because Claude Code leaves a keyboard mode on. Use a new window.

## 0.14.0 — The laptop side runs on Windows

The broker and Claude Code now run natively on Windows 11, from PowerShell, with
the software DPoP key, against the lab's servers on the AWS host. It was run
live from a Windows laptop joined to a host as the second machine
([record](workflow/releases/0.14.0/release-record.md)).

### For someone running the lab on a Mac

- **Nothing has to be done.** The Secure Enclave helper, the dependencies and
  every command in the quickstart, the MCP guide and the AWS guide are the same
  as in 0.13.0. A lab folder made under 0.13.0 keeps working.

### What is new

- **A Windows 11 laptop can be the lab's second machine.**
  [A Windows laptop joining the AWS host](deploy/aws/README-windows.md) has the
  steps in PowerShell: make the session's keys, give the host's owner the public
  values, open the tunnels, and run the broker. All three ways of running it
  work: a fixed prompt, with MCP tools, and with a person typing, whose session
  is renewed as on a Mac.
- **The same boundaries, kept the Windows way.** The client key, its folder and
  the broker's session files are private to the user: owned by the user, with an
  access list of their own that allows only the user, the system and the
  Administrators group. A key reached through a link or a junction, or with
  another entry, is refused. Claude Code runs in a job object, so it and
  everything it started end with the broker, however the broker ends; Ctrl-Break
  and a closed window stop a session and remove its folder.
  [The laptop side on Windows](docs/concepts/windows-laptop.md) shows what is
  the same as on a Mac and what differs.
- **An offline check of the laptop side alone**, on a Mac or on Windows:
  `manual_broker_check.py` in `components/broker` runs the broker with the
  installed Claude Code and no servers.
- **Continuous integration runs on Windows too**: the broker's tests, the tests
  of private files, and a list of deliberate mistakes in the Windows-only code
  that its tests must notice.

### Limits on Windows

- **The software key only.** `--secure-signer` is refused: there is no helper
  for the Trusted Platform Module yet. That is the next piece of work.
- **The laptop side only.** No server runs on Windows, and the AWS host is
  created from a Mac.
- **An administrator of the laptop can read the client key**: the system and
  the Administrators group are on its access list.
- **The model is told the laptop's user name**, inside the path of a folder.
- **At a sign-out or a shutdown during a session** the session's folder may be
  left in the temporary folder. Claude Code is still ended.
- Tried on Windows 11 with Windows PowerShell 5.1 as an ordinary user. Not
  tried: Windows 10, Windows on ARM, `cmd.exe`, PowerShell 7, a user folder with
  a space in its path, real Bedrock from Windows.

## 0.13.0 — Windows support is decided, and three gaps are closed

A small release. It decides how the laptop side will run on Windows and builds
none of it: there is no Windows code here. It also closes three gaps that the
checks of 0.12.0 found, and brings the videos and the README up to date
([record](workflow/releases/0.13.0/release-record.md)).

### For someone running the lab

- **Nothing has to be done.** The Secure Enclave helper, the dependencies and
  every command in the quickstart, the MCP guide and the AWS guide are the same
  as in 0.12.0. A lab folder made under 0.12.0 keeps working.

### What is decided

- **How Windows laptops will be supported.** The laptop side (Claude Code, the
  broker and the signing helper) will run on native Windows from PowerShell,
  with the DPoP key in the machine's Trusted Platform Module, against the server
  side on the AWS host. The broker with the software key comes first, the
  helper after it. Not planned: the server side on Windows, and Windows
  Subsystem for Linux
  ([decision](workflow/decisions/0006-windows-laptops-run-natively-against-the-aws-host.md)).

### What is fixed

- **Bedrock's "model not ready" refusal is answered with 429,** where it was
  502. The service sends it with 429, so a caller that waits and retries now
  does. Proven with the AWS library reading a stand-in reply, not against the
  service ([record](workflow/releases/0.13.0/bedrock-model-not-ready/outcome.md)).
- **The offline check with the installed Claude Code runs the mode it was asked
  for.** `manual_claude_check.py --mcp --addresses FILE` ran the text-only check
  and reported success. The script now takes `--addresses FILE` in each of its
  three modes and stops on an argument it does not know
  ([record](workflow/releases/0.13.0/manual-check-with-addresses/outcome.md)).
- **The authorization server says why it will not start without a policy on
  another Keycloak address.** Started with `--addresses FILE` and without
  `--exchange-policy`, it stopped with a message that named the keys, the
  certificate and the policy alike. It now says at once that
  `--exchange-policy` is required, and ends with exit code 2 where it was 3
  ([record](workflow/releases/0.13.0/default-policy-other-addresses/outcome.md)).

### Documents

- **Seven videos.** The four from before are cut again to say that a session
  is renewed for up to an hour, and three are new: an overview, one for
  architects, and one for product and risk managers. All are listed in the
  [documentation index](docs/README.md).
- **A shorter README.** Each known limitation is one line there, with its
  detail on a page of its own ([known limitations](docs/limitations.md)). Two
  counts of tests and the number of live tool-call runs were wrong and are
  corrected.

## 0.12.0 — The lab's addresses are configuration

Until now the six service addresses were written into the code: `127.0.0.1` and
a fixed port each. In this release they come from one file, given to every
program as `--addresses FILE`. A lab can so run next to another one, or under
other names and ports, and the services can later sit on separate hosts.
Without the option every program has the addresses it always had
([record](workflow/releases/0.12.0/release-record.md)).

### For someone running the lab

- **Rebuild the Secure Enclave helper.** The broker now asks the helper which
  addresses it signs for before the sign-in. With a helper built before this
  release the broker ends at once and prints the command to run: in
  `components/broker`, `uv run python native/build_signer.py -o
  .env.native/secure-signer`
  ([how to build](components/broker/native/README.md)).
- **Everything else in a lab folder keeps working,** and nothing else has to be
  done: keys, certificates, policies, the services' stored records and a
  Keycloak left running from 0.11.0. No dependency changed, and every command in
  the quickstart and in the MCP guide is the same.

### What is new

- **One addresses file.** Keycloak, the authorization server, the two gateways
  and the two mocks take their addresses from it; the issuer in a token, the
  address a proof is checked against and each listener's port are built from
  it. A file with a mistake stops the program with a line naming the entry.
  Every listener still binds to `127.0.0.1`
  ([the lab's addresses](docs/concepts/addresses.md),
  [run the lab on other addresses](docs/other-addresses.md)).
- **The Secure Enclave helper is built for a file.** `native/build_signer.py`
  builds it for the addresses a lab uses, and it signs for those four only.
- **Keycloak's host and port can be set** with `LAB_KEYCLOAK_HOST` and
  `LAB_KEYCLOAK_PORT`, and `make-lab-tls.sh` takes a host name for the
  certificate. Both default to what they were.

### Fixed

- **A tool call whose caller has left is no longer sent.** The broker now
  watches an MCP request's caller as it does a model request's. A request not
  yet sent is never sent; the wait for one already sent is given up. The log
  says `client_disconnected`.
- **A throttle from Bedrock at the start of a streamed reply is answered 429,**
  "slow down", where the gateway answered 502. A caller that waits and retries
  on 429 now does
  ([when a request fails](docs/concepts/when-a-request-fails.md)).
- **The text-only profile's output limit is written once** in the broker, and
  a test ties it to every route the lab writes. Nothing changes for a running
  lab.
- **The slide deck's wording is up to date:** four addresses the helper signs
  for, and a session of one hour at most. Its screenshots are those of
  2026-12-08 ([deck](docs/media/secure-claude-code-deck.pdf)).

### Not in this release

- The services still run on one machine or one AWS host. Separate hosts are
  what this release prepares, not what it does.
- A caller who sends anything after a request's body and then leaves is not
  seen to leave, and its request is sent. Claude Code does not do that; it is
  listed among the limits in the [broker's README](components/broker/README.md).

## 0.11.0 — A session that lasts longer than five minutes

Until now an interactive session ended when its five-minute token ran out. In
this release the broker renews the session's tokens while you work, so one
sign-in lasts up to an hour. It was run on AWS with a real model on 2026-12-10:
three tool calls over eight minutes, with three renewals in between
([record](workflow/releases/0.11.0/release-record.md)).

### For someone running the lab

- **Rebuild the Secure Enclave helper.** It now signs for a fourth address,
  Keycloak's. With a helper built before this release the broker ends at once
  with `session_failed`
  ([how to build](components/broker/native/README.md)).
- **Recreate Keycloak.** Its realm file changed. In `components/oauth-lab` run
  `docker compose down`, then start Keycloak again as the quickstart shows.
  Against a Keycloak left running from before, a fixed-prompt run still works
  and an interactive session is refused with a line that says to do this.
- **A sign-in lasts one hour, where Keycloak kept it for ten.** After an hour
  the session ends and you sign in again.
- **Everything else in a lab folder keeps working:** keys, certificates,
  policies and the services' stored records. No dependency changed, and the
  quickstart's commands are the same.
- **A broker whose Secure Enclave helper answers badly now ends at once,**
  where it stayed up and refused every request.

### What is new

- **Sessions are renewed.** At sign-in Keycloak issues a refresh token bound to
  the session's key. Two minutes before a token runs out the broker asks
  Keycloak for a fresh ID token and exchanges it as it did the first, for the
  model token and the MCP token. A renewal that fails is tried again while the
  token is valid; otherwise the session ends with a line that says why. Each
  refresh token is used once, and signing out at Keycloak ends the session at
  its next renewal
  ([an interactive session](docs/concepts/interactive-session.md),
  [decision 0005](workflow/decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md)).
- **The sign-in at Keycloak carries a DPoP proof,** so what Keycloak issues is
  bound to the session's key, and Keycloak refuses a sign-in or a refresh
  without one.
- **The authorization server accepts each ID token once** and counts one hour
  for each sign-in and key, where it accepted a sign-in once for each target.
- **The gateway says why it refused a reply from Bedrock.** Its log line
  carries one of twelve fixed words, never content
  ([the words](docs/concepts/when-a-request-fails.md#why-the-bedrock-adapter-refused)).
- **A slow Secure Enclave proof no longer stalls the broker.** The helper can
  take up to five seconds for a proof; other requests are served meanwhile.
- **A helper that answers with something that is not valid JSON is closed.** A
  sign-in then shows "Login failed", where the browser saw a dropped
  connection.

## 0.10.0 — A session a person types in

Until now the broker sent Claude Code one fixed prompt and stopped. In this
release a person can type: the broker's `--interactive` option starts Claude
Code on the terminal and keeps it going until you leave or the token expires.
It was run on AWS with a real model for both of the lab's users on 2026-12-08
([record](workflow/releases/0.10.0/broker-interactive-session/outcome.md)).
The release also brings the lab's first demo material.

### For someone running the lab

- **Existing lab folders keep working.** No file a lab holds changed format, no
  dependency changed, and the Secure Enclave signer does not need rebuilding.
  The quickstart is unchanged.
- **Without `--interactive` the broker behaves as before,** with one
  difference: its `--text-only` profile now asks for 10,000 output tokens,
  where it asked for 128.
- **A Bedrock route may allow up to 10,000 output tokens.** The limit was 128.
  On the AWS host, `use-bedrock.sh` now writes a route with 10,000. A route
  file written by 0.9.0 allows 128 and refuses the new profile's requests:
  run `use-bedrock.sh` again after updating.

### What is new

- **A session a person types in.** `broker.py --interactive` starts Claude Code
  on the terminal the broker was started in, with no fixed prompt
  ([how](components/broker/README.md#with-a-person-typing)). With
  `--mcp-gateway-ca`, the model can call the tools the user is allowed. The
  broker's own log lines are held back
  while Claude Code has the screen, or written as they happen when the log
  goes to a file. [An interactive session](docs/concepts/interactive-session.md)
  shows the parts.
- **[A demo to record](docs/demo.md)**, a
  [slide deck of one recorded run](docs/media/secure-claude-code-deck.pdf), and
  the README's explainer video brought up to date: its closing credits now say
  that a real model has called a tool.

### What it does not do

- **A session ends when its token expires, at most five minutes after the
  sign-in.** There is no refresh yet. It is planned for the next release, with
  a refresh token from Keycloak that is bound to the DPoP key
  ([decision](workflow/decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md)).
- **"Built-in tools off" describes the model, not the person.** At Claude
  Code's prompt a person can still run a shell command with `!` and attach a
  file with `@`; Claude Code documents no switch for either.
- On leaving, Claude Code prints a line that offers to resume the session. The
  session it names is in a folder the broker deletes, so the line leads
  nowhere.

### Fixed

- **Two of the three offline checks with the installed Claude Code failed**
  after the output limit was raised: `manual_claude_check.py` with no option
  and with `--bedrock-mcp` ended with "check incomplete", because their
  stand-in route still allowed 128 output tokens. The route now allows 10,000.
  Found while checking this release; nothing a lab runs was affected.
- **The example route file allowed 128 output tokens,** which refuses every
  request Claude Code sends through the broker's `--text-only` profile.
  [`bedrock-routes.example.json`](components/gateway/bedrock-routes.example.json)
  now allows 10,000, as the AWS host's route does.

## 0.9.0 — A real model chooses to call a tool

Until now a tool was called only because the mock model is scripted to ask for
it. In this release the gateway's Bedrock backend carries tool calls, and on
2026-12-07 Claude Haiku 4.5 on Amazon Bedrock was shown the lab's tools, chose
one, and Claude Code called it through the broker and the MCP gateway, for both
of the lab's users
([record](workflow/releases/0.9.0/real-model-tool-call/outcome.md)). Two small
fixes on the path a tool call takes are included.

### For someone running the lab

- **Existing lab folders keep working.** No file a lab holds changed format, no
  dependency changed, and the Secure Enclave signer does not need rebuilding.
  The quickstart, the AWS template and the host's set-up script are unchanged.
- **With the mock model nothing changes for a caller,** apart from the prompt
  the broker sends in MCP mode, which is now `Echo the text LAB_TOOL_CALL with
  a tool you have been given, then reply with what the tool returned.` The mock
  answers as before, and the broker still ends with `MOCK_TOOL_OK`.
- **The broker accepts `--mcp-gateway-ca` together with `--text-only`.** It
  refused the pair before. The Bedrock backend needs both, with `--model
  lab-claude-text`.
- **A Bedrock route may list a fifth capability, `tool_use`.** A route without
  it refuses tools as before. On the AWS host, `use-bedrock.sh tool-use ...`
  writes such a route; without the word the route is text-only.
- **Three refusals changed their status or their log line,** all for bodies
  nested tens of thousands of levels deep, which no lab step sends; see
  "Fixed".

### What is new

- **Tool use in the Bedrock adapter.** On a route that lists `tool_use`, the
  gateway carries tool definitions, tool calls and text results between the
  Anthropic Messages form and Bedrock Converse, for ordinary and streamed
  replies. It is strict about what comes back: a reply can only call a tool
  that was sent, a streamed call is held until its input is one whole JSON
  object, and a call is passed on only when the model stopped to wait for it.
  [A tool call through the Bedrock adapter](docs/concepts/tool-call-on-bedrock.md)
  shows the translation and every refusal.
- **A probe for a live tool call,** `lab_invoke.py --dpop --tool-check`: it
  offers the model one tool, as an ordinary request and as a stream, and says
  whether the model asked for it. It calls nothing.
- **The procedure for a tool call by a real model** on the AWS host, in
  [`deploy/aws/README.md`](deploy/aws/README.md#a-tool-call-by-a-real-model),
  written from the run.
- **Four more property rules, 37 in all,** for what the adapter accepts in a
  request with tools and in a reply with a call, and 68 more deliberate changes
  to the code that a test must catch, 210 in all.

### What the live run showed, and what it did not

- Bedrock marks every tool call with a member `type` set to `tool_use`, which
  its library does not list. The adapter refused the first live reply for it
  and now accepts that one value.
- Proven with one model, Claude Haiku 4.5, and one tool call per reply. A call
  cut off by the 128-token limit, a block for thinking, and two calls in one
  reply are handled as tested offline only.
- A model cannot be made to call a tool (`tool_choice`), a tool's result must
  be text, and a route carries at most 16 tools.

### Fixed

- A tool server's reply nested just under the JSON reader's limit was logged
  by the MCP gateway as `tool_called` or `tools_listed` and then could not be
  written to the caller, who got a 500. It is refused with a 502 and logged as
  `invalid_upstream_response`.
- A caller's tool arguments nested that deeply were refused by the MCP gateway
  with a 502 that blamed the tool server. They get a 400, logged as
  `invalid_json`. Nothing was or is sent to the tool server.
- A request with an inline system message and a value nested that deeply got a
  500 from the broker on Python 3.14. It gets a 400, logged as `invalid_json`.
  Nothing was or is sent to the gateway.

## 0.8.0 — Stronger verification, and what it found is fixed

Two methods that look for the cases nobody thought of were built as project
skills and run on the whole lab: property tests, which generate thousands of
inputs for a rule, and model checking, which tries every order of events. They
found six defects, all of low severity, and all six are fixed in this release.
Nothing found let a caller past a check: the defects were wrong status codes, a
wrong audit line, a lock that could stay taken, and a replay record kept for
too short a time.

### For someone running the lab

- **Existing lab folders keep working.** No file a lab holds changed format.
  One new development dependency, `hypothesis`, comes with `uv sync`. The
  Secure Enclave signer does not need rebuilding.
- **Keycloak's realm file gained one line,** `ssoSessionMaxLifespan`, set to
  Keycloak's own default of 10 hours. A Keycloak container started from the
  0.7.0 file behaves the same. If you lengthen sessions in your own realm,
  raise `SESSION_LIFETIME` in `components/oauth-as/exchange.py` to match.
- **The replay database of the authorization server keeps one row per sign-in
  for 10 hours,** where it kept it for about a minute.
- **`invocation_succeeded` in the gateway's and the broker's log now means the
  caller got the whole response.** A caller that left before the last piece is
  logged as `client_disconnected`. If you count successes from the log, a few
  requests move from one name to the other.
- **Two new log lines:** `bedrock event=worker_not_started` from the gateway,
  and `broker event=unsupported_number` from the broker.
- **Model checking needs Docker;** the property tests run with the ordinary
  suites.

### What is new

- **Property tests for 33 rules,** with the Hypothesis library. Each rule is
  written down in plain words in
  [`rules.md`](workflow/verification/properties/rules.md): what a token, a DPoP
  proof, a request body, a policy file or a local request must look like to be
  accepted. For each rule the code was broken on purpose to show that a test
  fails: 142 such changes are listed and rerun by one command. The skill
  [`verify-properties`](.claude/skills/verify-properties/SKILL.md) says how to
  add a rule; [Property tests](docs/concepts/property-tests.md) explains the
  idea with a diagram.
- **Model checking for 16 rules about timing,** with TLA+ and its checker in a
  pinned Docker image. Four small models describe the parts whose correctness
  depends on the order of events: the replay store shared by several
  processes, the Bedrock worker thread and its one-at-a-time lock, a response
  being forwarded while the caller leaves, and the broker's MCP relay. Each
  finding was then reproduced by a test on the real code. The skill is
  [`verify-tlaplus`](.claude/skills/verify-tlaplus/SKILL.md);
  [Model checking](docs/concepts/model-checking.md) explains the idea.

### Fixed

- A whole number of about 1.8 × 10^308 or more as `temperature` or `top_p`
  got a 500 from the Bedrock path. It gets a 400.
- A tool policy file or a Bedrock routes file nested very deep stopped
  start-up with a traceback. It stops with the usual one-line message. A
  Bedrock reply whose stop reason is not text is refused as planned.
- If the gateway's process was out of threads, the Bedrock lock stayed taken
  and every later Bedrock request got a 429 until a restart. The lock is
  freed, the request gets a 503, and the next one runs.
- A caller that left just as the last piece of a response became ready, or
  while the last write waited for a slow reader, was logged as
  `invocation_succeeded`. It is logged as `client_disconnected`.
- A request with an inline system message and a number too large for a float,
  such as `1e999`, was rewritten by the broker into a body that is not JSON,
  which the gateway refused. The broker refuses it itself, with a 400.
- The authorization server remembered a sign-in for about 65 seconds. A second
  ID token from the same sign-in would have been accepted after that. It
  remembers the sign-in for as long as its session can last. The lab's Keycloak
  issues no second ID token for a sign-in, so this could not be used there.

### Proven, and how

- Every fix has a test that failed before it, and a deliberate change to the
  fixed code that makes the test fail again.
- Every task was checked by an independent verifier, whose findings and the
  answers are in the task's record under
  [`workflow/releases/0.8.0`](workflow/releases/0.8.0/).
- The two fixes that touch every response and the replay record were run in
  the live local lab, with a browser sign-in, on 2026-12-06 and 2026-12-07
  ([disconnect record](workflow/releases/0.8.0/audit-success-after-disconnect/outcome.md),
  [sign-in record](workflow/releases/0.8.0/sign-in-replay-per-token/outcome.md)).

### Still open, and said so

- **A third method, a machine-checked proof in Lean, was planned and skipped.**
  Its one finding was reproduced by model checking.
- **A pass is a statement about a small model or about generated inputs,** not
  a proof. The models use two processes, two requests and a few pieces; what
  each leaves out is said in its header.
- **`invocation_succeeded` cannot know what a caller read.** A caller that
  leaves after the operating system accepted the last piece is still logged as
  a success.
- **One exchange per sign-in holds for 10 hours.** An identity provider with
  longer sessions that issues a later ID token for the same sign-in is not
  covered.
- **The broker knows a tool call by its header,** a finding accepted without a
  fix: a tool call sent without the `Mcp-Method` header and refused does not
  turn the broker's exit code to 1. Claude Code sends the header.
- Found and filed, not fixed: a connection to the model server can stay taken
  when a caller leaves in the instant the model server finishes; a body nested
  tens of thousands deep with an inline system message ends in a 500 at the
  broker on Python 3.14; a tool server's reply nested just under the reader's
  limit ends in a 500 at the MCP gateway. All three are on the roadmap's
  backlog.

## 0.7.0 — Two users, one host

The lab has a second synthetic user, and a second Mac can use the same AWS host
at the same time, with its own keys. Each user is served under their own
identity and gets their own tools. The two services the AWS host never needed
are removed from it. All of it was run on AWS with two Macs on 2026-12-06. No
component's code changed in this release: the services already told users and
keys apart, and only the lab's set-up knew one of each.

### For someone running the lab

- **Existing lab folders keep working for the first user,**
  `synthetic-employee`. Their policy files do not know the second user, who is
  refused there. To use both, create a new lab with the
  [quickstart](docs/quickstart.md)'s set-up block. No dependency changed, and
  the Secure Enclave signer does not need rebuilding.
- **The first user is unchanged:** the same ID, the same identity at the
  gateways (`synthetic-gateway-subject-01`) and the same one tool.
- **On AWS, nothing changes unless you name a second Mac.** Without one, the
  stack and every file the host generates are as in 0.6.0, apart from the two
  removed services and one more tag. Delete a stack made with 0.6.0 before
  updating, as after every session.
- **If you made the lab's AWS user for 0.6.0,** replace its policy with the
  current [`operator-policy.json`](deploy/aws/operator-policy.json). It gained
  one permission, to list instance profiles, which one of the "nothing left"
  checks needs.
- **The command for a changed address now names every parameter.** An update
  resets any parameter it does not name to its default, so 0.6.0's command would
  have replaced a host created with the larger size by the smaller one. Use the
  current command in [`deploy/aws`](deploy/aws/README.md).
- **The host rehearsal takes about four minutes,** twice as long as before: it
  runs once as one Mac and once as two.

### What is new

- **A second synthetic user, `synthetic-analyst`.** Same password as the first.
  The gateways see it as `synthetic-gateway-subject-02`. At the MCP gateway it
  has two tools, `lab_echo` and `lab_add`, where the first user has `lab_echo`
  alone, so the difference between the two shows in the broker's `MCP tools:`
  line and in the MCP gateway's audit lines. Neither user can get a token
  carrying the other's identity.
  [Two users, one set of services](docs/concepts/two-users.md) has a diagram
  and says how to be the second user on one Mac: sign out at Keycloak's logout
  address first, because the broker opens the browser that is already signed
  in.
- **A second Mac on the AWS host.** Three optional parameters name it: an
  address allowed to reach SSH, a tunnel key and a client key, all public. Both
  Macs' tunnel keys carry the same limits, and each Mac's client key is
  registered with the authorization server. The host refuses, before it makes
  anything, a second Mac given by halves, a repeated key or key ID, and a key
  file with a private field. The README's section
  [A second Mac](deploy/aws/README.md#a-second-mac) says what each of the two
  people does and how each checks what they received.
- **EC2 Instance Connect and the Systems Manager agent are removed from the
  host,** before any user exists. Set-up stops if either is still installed, if
  the agent is still running, or if the SSH server would ask a program for the
  tunnel user's or the administrator's keys.
- **Two more "nothing left" checks** after deleting the stack: launch templates,
  which now carry the lab's tag, and instance profiles.

### Fixed

- The host rehearsal failed now and then on a slow machine: it counted the
  host's listeners without first waiting for the mock tool server. It now
  waits for all five services.
- Two rehearsal probes could wait for ever where they should have failed. They
  now give up after 15 seconds.

### Proven, and how

- On AWS, on 2026-12-06, with two Macs behind one host: both users signed in at
  the same time, each through their own Mac's tunnel, and the MCP gateway's
  audit lines named each user's own identity. The users then swapped Macs and
  it still worked. A model token was accepted with the key it was issued to and
  refused with another. The second Mac was refused from an address that was
  not allowed and let in after the address was changed. On the real image both
  removed services were gone
  ([record](workflow/releases/0.7.0/two-mac-live-run/outcome.md)).
- The same run did part of a check owed since 0.2.0: from a second Mac, none of
  the first Mac's tunnel ports could be reached, while a listener opened on
  purpose as a control could.

### Still open, and said so

- **A key belongs to a Mac, not to a person.** Either user can sign in on
  either Mac, and the gateways do not know which Mac a request came from. The
  SSH server's log is the only record of which key opened a tunnel.
- A firewall rule is about an address, not about a Mac: anything behind an
  allowed address can reach port 22, where it still needs a tunnel key.
- The second user's extra tool, `lab_add`, was seen listed in the live runs and
  never called there: the mock model asks only for `lab_echo`. The call, and the
  first user's refusal, are covered by offline tests.
- That every model token carried its user's identity was seen for one token and
  is otherwise held by offline tests: the model gateway logs no identity.
- Two users signing in at the same moment on one Mac is not possible: every
  broker waits for Keycloak's answer on the same local port.
- The second-device check for the local lab's own services, with no AWS host,
  is still not done.

## 0.6.0 — The AWS host is hardened, and proven that way on AWS

Everything 0.5.0's checks found weak about the AWS host is closed or stated: the
Mac's SSH key can now only open tunnels, the AWS user that creates the host can no
longer make itself more powerful, and the host's set-up is rehearsed in a container
on every change. Two defects in the gateways are fixed. All of it was run on AWS
on 2026-12-04.

### For someone running the lab

- **The quickstart is unchanged,** and existing lab folders keep working. No
  dependency changed, and the Secure Enclave signer does not need rebuilding.
- **The AWS procedure changed; follow [`deploy/aws`](deploy/aws/README.md) from
  the top.** Delete a stack made with 0.5.0 before updating. The template takes
  different parameters: the one SSH key is replaced by a tunnel key and an
  optional administrator's key. The certificate files are now fetched through
  the tunnel, not copied with `scp`.
- **If you made the lab's AWS user for 0.5.0,** an administrator creates one more
  policy, `secure-claude-lab-host-boundary`, and replaces the user's policy with
  the current file. The template fails without the first. The README's section
  "A user made for the lab" has the steps.
- **A streamed Bedrock reply now names the stop sequence it matched,** when the
  request gave exactly one. Before, `stop_sequence` was `null` in a stream. With
  several stop sequences it is still `null`: Bedrock's streaming API does not say
  which matched.
- **Some failures are logged under different names.** If you search logs:
  - A broken connection to the authorization server is 503 `trust_unavailable`
    on both gateways. One kind of it was logged `replay_unavailable` before.
  - A broken connection to the model server is 502 `mock_failed` or
    `bedrock_failed`, or 504 with `_timeout`. One kind of it was logged
    `client_disconnected` before.
  - An error nobody planned for now writes an audit line everywhere:
    `request_failed` in the MCP gateway, `mcp_request_failed` and
    `invocation_failed` in the broker, `exchange_failed` in the authorization
    server. Before, only the model path wrote one.
- **One change in what is accepted.** When the authorization server cannot be
  reached, a gateway keeps using the signing keys it has already checked until
  they expire. That was already so for most connection errors and is now so for
  all of them. No token is accepted that a healthy connection would refuse.

### What is new

- **A tunnel-only SSH key for the AWS host.** The Mac's key signs in as a user
  with no shell and can forward five loopback ports on the host: the four
  services and a small one that hands out the public certificate files. It
  cannot run a command, open a terminal, reach another port or open a port back
  toward the Mac. The limits are set twice, on the key and in the SSH server's
  settings, and are in force before the key is. Controlling the Mac during a
  session no longer means controlling the host.
- **No administrator's key unless you ask.** By default nobody can sign in to the
  host as an administrator. Looking at the host, the switch to Bedrock and
  reading why a creation failed need one, and the README says how to give it.
- **A ceiling on what the lab's AWS user can create.** The host's role carries a
  permissions boundary that allows calling Bedrock models and nothing else, and
  the user may only create a role that carries it. Its EC2 permissions that
  change something work only through the lab's own stack, a firewall rule only
  on a group tagged for the lab, and only the lab's two instance sizes start.
  [What moves to AWS and what stays](docs/concepts/servers-on-aws.md) has a
  diagram of the two layers.
- **A rehearsal of the host's set-up.** `bash deploy/aws/rehearse.sh` runs the
  host's scripts in an Amazon Linux container and makes about 290 checks: who
  owns which key, what listens where, the tunnel key's limits against a real SSH
  server, and the rule that keeps the AWS role to the gateway. It needs Docker
  and no AWS, and continuous integration runs it on every pull request.

### Fixed

- A streamed Bedrock reply did not name the matched stop sequence, so
  `lab_invoke.py --stop-sequence-check` failed against live Bedrock. It now
  passes there.
- Three kinds of failure were logged under a wrong name or not at all; see the
  list above. None was ever logged as a success.

### Proven, and how

- On AWS, on 2026-12-04: a stack whose role had no ceiling was refused; two hosts
  were created and deleted by the lab's user; the tunnel key's refusals; the
  broker's run through the tunnels; the README's command for a changed address;
  and the stop-sequence check against Bedrock
  ([record](workflow/releases/0.6.0/aws-hardening-live-run/outcome.md)).
- That run found one fault in the new permissions, fixed in this release: a
  stack whose role was refused could not roll back.

### Still open, and said so

- Someone holding the lab AWS user's key can still run hosts of their own design
  in the account's existing networks, call any Bedrock model at your expense, and
  leave behind a role, limited to Bedrock, that outlives the key. Keep the key
  inactive between sessions.
- EC2 Instance Connect and the Systems Manager agent are installed on the host
  and had no effect there. They are not removed.
- An error nobody planned for is still answered with a bare 500 and no request
  ID, though it is now logged.

## 0.5.0 — The server side runs on AWS, and failures are reported truthfully

The whole server side of the lab can now run on one short-lived AWS host, with only
Claude Code, the broker and the signer on the Mac. Three defects in how failures
were reported are fixed, and one question open since 0.1.0 about live Bedrock is
answered.

### For someone running the lab

- **The quickstart is unchanged,** and existing lab folders keep working. No
  runtime dependency changed. `uv sync` installs one new package used only by a
  test, `pyyaml`.
- **The broker's exit code now tells you about tool calls.** In MCP mode, if a
  tool call fails or is refused, the broker prints `A tool call failed or was
  refused` and exits with code 1. Before, it exited with 0 because Claude Code
  reports such a turn as a success. A script that ran the broker and ignored a
  failed tool call will now see the failure.
- **A stopped signer gives a proper error.** With `--secure-signer`, if the helper
  dies or refuses during a request, the broker answers 503 with a request ID and
  logs `signer_unavailable`. Before, it answered a bare 500, and on the model path
  logged `invocation_succeeded`.
- **Some log lines have new names.** A broken connection from the MCP gateway to
  the tool server is now 502 `upstream_failed`; it could be 503
  `replay_unavailable` before. An error nobody planned for on the model path is
  logged as `invocation_failed`, never as a success. If you search logs for the old
  names in these cases, search for the new ones.
- **The Secure Enclave signer does not need rebuilding.** Its code did not change.

### What is new

- **The server side on one AWS host.** [`deploy/aws`](deploy/aws/README.md) holds a
  CloudFormation template, the script the host runs to set itself up, and the
  steps for the Mac. One command creates a host running Keycloak, the
  authorization server, both gateways and the two mocks, each on the host's own
  loopback; SSH tunnels make the same addresses work on the Mac, so no component
  code differs. Private keys are created where they are used and never copied.
  One command removes everything. It costs about 5 cents an hour.
  [What moves to AWS and what stays](docs/concepts/servers-on-aws.md) explains it
  with a diagram.
- **Amazon Bedrock on that host.** `deploy/aws/use-bedrock.sh` switches the host's
  LLM gateway from the mock model to Bedrock, using the host's own role.
- **A probe for stop sequences.** `lab_invoke.py --stop-sequence-check` asks the
  model to count and to stop at a digit, plainly and as a stream, and prints what
  each reply said about stopping.
- **A page on failures.** [When a request fails](docs/concepts/when-a-request-fails.md)
  explains the rule every service follows: a vague reply, an exact log line, and a
  request ID that joins them.
- **The README's architecture diagram** now shows every part built so far and the
  secret each one holds, and the README has a short explainer video.

### What was found out

- **A streamed Bedrock reply does not say which stop sequence matched.** Checked
  live with Claude Haiku 4.5: an ordinary reply names the matched sequence and the
  gateway passes it on; a streamed reply says only that one matched, so the
  gateway returns `stop_sequence: null`. The adapter is unchanged; a fix is on the
  backlog. Until then the new probe ends in `stop_sequence_check_failed` against
  live Bedrock.

### What it does not do yet

- **On AWS, one host holds everything.** The token signing key, the sign-in
  service and the AWS role share one machine, and the Mac holds that machine's
  administrator SSH key for the session. Splitting the host in two and giving the
  Mac a tunnel-only key are on the backlog.
- **The AWS user for the lab is powerful.** To create the host's role it must be
  allowed to create roles. Keep its key only while you use it.
- **A restarted AWS host is not usable.** Its protections come back, but Keycloak
  does not. Delete the stack and create a new one.
- **A broken connection to the authorization server** can still be logged under
  the replay store's name, and some unplanned errors outside the model path still
  write no log line. None is logged as a success.
- The three checks deferred since 0.2.0 remain deferred, and the lab is still for
  synthetic identities only.

### For someone reading or changing the code

- `components/broker/broker.py`: one function, `sign`, is where both paths ask for
  a proof; the `/mcp` handler notes how each tool call ends in
  `Session.tool_failed`.
- `components/gateway/gateway.py`: `Invocation.__call__` no longer assumes success
  for an error it does not know.
- `components/gateway/mcp_gateway.py`: `forward` maps operating-system and runtime
  errors from the tool-server call to `upstream_failed`.
- `tools/tests/test_deploy_template.py` holds the AWS template to its rules without
  AWS. It pins the start-up script whole, so a change to it changes the test too.
- New pitfalls in `workflow/PROJECT.md` from the AWS work, and the test counts in
  the READMEs are current: gateway 221, broker 127 and 15 hardware tests, tools 65.

## 0.4.0 — Claude Code really calls a tool, also with the hardware key

This release finishes MCP in the local lab. Claude Code, started by the broker, now
calls a tool through the MCP gateway and prints its result, and it can do so with
every proof signed inside the Secure Enclave. The unprotected Bearer mode is no
longer what a service runs in when options are left out.

### For someone running the lab

- **Bearer mode must now be asked for by name.** A command that starts the
  authorization server (with an exchange policy) or the model gateway without the
  DPoP options now fails with a message naming the two choices. Add
  `--allow-bearer` to run in Bearer mode as before. Giving both is refused too.
- **Shortened option names are no longer accepted** by `gateway.py` and
  `app.py serve`, for example `--dpop-nonce` in place of `--dpop-nonce-key`. No
  documented command used one.
- **The quickstart is unchanged.** It uses DPoP, and every DPoP command works as
  before. No dependency changed, so `uv sync` has nothing new to install.
- **Existing lab folders keep working.** Keys, certificates and policies are read
  as before. Lab certificates still last seven days.
- **If you built the Secure Enclave signer, build it again** to use it with MCP
  mode. A signer built from 0.3.0 does not sign for the MCP gateway's address,
  and the session ends when the broker asks it to.
- **In MCP mode the broker's run now ends differently.** Claude Code calls
  `lab_echo`, and the last line is `MOCK_TOOL_OK — lab_echo returned:` followed by
  the tool's result, where 0.3.0 printed `MOCK_OK`.

### What is new

- **Claude Code calls a tool.** The mock model follows a small script: offered
  `lab_echo`, it asks for it once, and when shown the result it repeats it. So
  the real Claude Code calls the tool through the broker and the MCP gateway,
  under the signed-in user's identity, and the MCP gateway's log says who called
  which tool. If the call is refused or fails, the reply says `MOCK_TOOL_FAILED`.
- **MCP mode with the hardware key.** The Secure Enclave signer signs for the MCP
  gateway's address as well as the authorization server's and the model
  gateway's, and the broker accepts `--mcp-gateway-ca` together with
  `--secure-signer`. The signer still refuses every address not on its list of
  three.
- **A tool list that comes in pages is filtered as one list.** The MCP gateway
  fetches every page from the tool server, joins them, removes the tools the user
  is not allowed, and returns one list. Before, each page was filtered on its
  own, so an empty page with a next-page marker told a caller that hidden tools
  existed.
- **Each service must be told its mode.** DPoP options for DPoP,
  `--allow-bearer` for Bearer, and no start without a choice. Bearer mode stays
  as the lab's "without the protection" comparison.

### What it does not do yet

- **No model chooses a tool.** The call is scripted in the mock model. The
  Bedrock backend is text only.
- **A failed tool call does not fail the run.** The broker prints the
  `MOCK_TOOL_FAILED` reply but exits with code 0.
- **A signer that dies mid-request is reported badly.** The broker answers 500
  and the session ends, so nothing gets through, but the log line is missing or
  wrong.
- **Tools only, from one tool server.** A tool list of more than 20 pages or
  1 MB is refused. A request that asks for a particular page is refused.
- **An ordinary MCP client cannot use the gateway directly.** It needs the broker.

### For someone reading or changing the code

- **New diagrams:** how a tool call works and the hardware key's three addresses,
  in [From Claude Code to a tool server](docs/concepts/claude-code-to-tool-server.md);
  a paged tool list, in [MCP gateway](docs/concepts/mcp-gateway.md); and the
  start-up choice of mode, in [Tokens and modes](docs/concepts/tokens-and-modes.md).
- **`create_app()` in the authorization server and the model gateway takes
  `allow_bearer`.** Code that builds either service without DPoP values must pass
  `allow_bearer=True`.
- **The signer's address list is a table** that says, per address, whether the
  proof carries a token's hash.
- **Each task's record lists the checks that were broken on purpose** to show a
  test notices: 15 for the mode choice, 9 for the signer.

## 0.3.0 — MCP tools for Claude Code, under the same protections as model calls

The lab now covers MCP. Claude Code, started by the broker, lists the tools the
signed-in user is allowed and no others, and never holds a credential that works
anywhere but on this Mac for this session. Model calls behave as before.

### For someone running the lab

- **After updating, run `uv sync` again.** One dependency was added, the official
  MCP software kit, used only by the mock tool server.
- **The quickstart is unchanged.** MCP is an optional next step with its own
  instructions, in the [MCP gateway README](components/gateway/README-mcp.md). It
  adds two services, on ports 8083 and 8767.
- **Existing lab folders keep working.** An exchange policy written before this
  release issues model tokens exactly as before, and no MCP tokens until a list of
  users is added to it.
- **A one-command check for Claude Code updates.** In `components/gateway`,
  `uv run python manual_claude_check.py --mcp` runs the installed Claude Code
  through the whole MCP path with no Keycloak and no browser.

### What is new

- **A mock MCP tool server** with two harmless tools, built with the official MCP
  software kit so the gateway is tested against an independent implementation.
- **MCP tokens.** The authorization server issues a second kind of token, for the
  MCP gateway only, from the same sign-in. A model token is refused by the MCP
  gateway and an MCP token by the LLM gateway. MCP tokens are issued only bound to
  a key, never as plain bearer tokens.
- **An MCP gateway.** It checks the token and a fresh proof on every request,
  requires the request's headers to agree with its body, shows each user only the
  tools a policy file allows them, and refuses any other tool exactly as it
  refuses one that does not exist. It forwards requests it builds itself, with its
  own credential, so the user's token never reaches a tool server.
- **MCP mode in the broker.** With one more option the broker also acts as Claude
  Code's MCP server on loopback and relays to the MCP gateway. Claude Code is given
  only the session secret, as before.
- **Client assertions follow RFC 10070,** published in November 2026: they state
  their type. Assertions without a type are still accepted, as the RFC advises.

### What it does not do yet

- **Claude Code lists tools but does not call one.** No model in the lab asks for
  a tool. The lab's test client does call one through the gateway.
- **MCP mode works with the software DPoP key only.** The Secure Enclave signer
  does not yet sign for the MCP gateway's address, and the broker refuses the
  combination.
- **Tools only, from one tool server.** Prompts, resources, streamed replies and
  requests for user input are refused.
- **An ordinary MCP client cannot use the gateway directly.** It needs the broker.

### For someone reading or changing the code

- **Three pages explain MCP in diagrams:** the shape of a request, the gateway's
  checks in order, and the whole path from Claude Code to a tool server. A fourth
  explains tokens and the two modes.
- **Security checks are shown to be tested.** A task that adds one now breaks it on
  purpose and confirms a test fails; the lists are in each task's record.
- **The LLM gateway's token and scope checks take the audience and scope as
  parameters,** so both gateways run the same code.
- **The broker's local checks are one function,** used by both the model path and
  the MCP path.

## 0.2.0 — guardrails, and the next two steps thought through

No change to how the lab behaves. This release adds checks that keep the project
honest, removes a structural shortcut, and records the designs for what comes next.

### For someone running the lab

- **After updating, run `uv sync` again.** Components now find each other through
  the project's installed environment instead of changing the import path at run
  time. Every documented command is unchanged.
- **If you copied only the `gateway` and `oauth-as` folders to another machine**, as
  the original live Bedrock run did, that no longer works on its own. Clone the
  repository there and run `uv sync --locked --no-dev`, or start the gateway with
  `PYTHONPATH=../oauth-as`.
- **The cost of the live Bedrock run is now on record:** about $0.04, with nothing
  left billing.

### For someone reading or changing the code

- **Continuous integration checks the documentation.** A broken link, a link to a
  missing heading, a comment line in a shell block (which the default macOS shell
  rejects when pasted) or a link to a source line number fails the build.
- **Continuous integration lints the Python code** with a small rule set: syntax
  errors, undefined names and unused imports.
- **Tests guard the import path.** They fail if an installed package would shadow
  one of the lab's own modules.
- **The build tool is pinned**, like every other dependency.

### Designs recorded, not yet built

- **Identity services on AWS.** Keycloak, the authorization server and the gateway
  on one AWS host reached by tunnels first, then split onto separate hosts. The
  token-signing key stays a file.
- **An MCP gateway.** Claude Code will reach MCP tool servers through the local
  broker, with its own DPoP-bound tokens and rules per tool, targeting revision
  2026-07-28 of the MCP specification.

The reasoning for each is in `workflow/decisions/`.

### Still open

Three checks planned for this release moved to the next one: reachability from a
second device, a gateway call with a debugger-recovered token, and signing during
screen lock.

## 0.1.0 — first public release

The complete synthetic lab, published as a reference implementation.

### For someone running the lab

- **The whole path works end to end.** Claude Code talks to a local credential
  broker, which signs the user in through Keycloak, exchanges the ID token at a
  separate authorization server for a DPoP-bound gateway token, and calls the LLM
  gateway with a fresh proof per request. The gateway forwards to a mock model or to
  Amazon Bedrock.
- **The DPoP key can live in Apple's Secure Enclave**, where it cannot be copied.
- **One quickstart page** takes a fresh clone to a working lab in about ten minutes.
- **One environment.** `uv sync` at the repository root installs everything.
- **Lab keys live outside the repository**, under `~/secure-claude-lab`.

### Behavior worth knowing about

- The gateway sends an `error` event when a streaming response fails part-way,
  instead of ending the stream as if it had completed.
- The authorization server accepts only its own issuer identifier as the audience of
  a client assertion, following the update to RFC 7523 now in draft.
- The mock model refuses to start without `MOCK_LLM_TOKEN`.
- The Bedrock adapter returns the matched stop sequence. This is covered by offline
  tests only.

### For someone reading the code

- Offline test suites for all five components run in continuous integration on
  Python 3.12 and 3.14, with a secret scan.
- Design specs and verification records for all eight components are under `docs/`,
  indexed in `docs/README.md`.
- A glossary, a request walkthrough and two code walkthroughs explain how the parts
  fit together.

### Known limits

This is a lab, not a product. The root README lists the limits and the checks that
were planned but not completed.
