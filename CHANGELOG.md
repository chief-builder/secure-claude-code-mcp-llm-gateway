# Changelog

What changed in each release, for someone using the lab. Newest first.
Each heading has the date the release was tagged. Releases before 0.10.0 are in
[`CHANGELOG-archive.md`](CHANGELOG-archive.md).

## 0.19.0 (2026-12-22) — Pages a new reader can enter, and that say what is true today

Tag: [`v0.19.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.19.0)

A documentation release. A review of every page found them accurate but hard to
enter, with a batch of stale facts
([the review](workflow/releases/0.19.0/docs-and-videos-review/report.md)); its
thirteen findings about the pages were each acted on, one page was added at the
owner's request, and the explainer videos were made again for this release. No
component's code changed
([record](workflow/releases/0.19.0/release-record.md)).

### For someone running the lab

- **Nothing has to be done.** No code, no dependency and no file of a lab folder
  changed, and every command of the quickstart, the MCP guide and the guide for
  other addresses is the same text as in 0.18.0.
- **The AWS guide is now five pages**, and a link to a section of the old one
  page may land on the wrong one. The steps are in
  [`deploy/aws/README.md`](deploy/aws/README.md); the lab's AWS user, a second
  Mac, a real model and changing the host's scripts each have a page beside it.
- **One block of the AWS guide's step 2 changed**: it builds the model
  permissions from the Region your AWS commands use, where it wrote
  `us-east-1`, and the block after it refuses a list of models without a Region
  or an account. If you kept a copy of the old blocks, take the new ones.
- **The Mac's signing helper is built with `native/build_signer.py`** on its own
  page too, as the broker's message already said. A helper you built needs no
  rebuild.

### Fixed

- **A host on AWS made outside `us-east-1` would have had every request to a real
  model refused.** The guide gave the host's role permission for the model in
  `us-east-1`, and the host asks for the model in its own Region. Found by
  reading the scripts, not on a failed host, and the corrected blocks were not
  run on AWS: every run whose record names its Region was in `us-east-1`
  ([record](workflow/releases/0.19.0/aws-guide-region-and-models/outcome.md)).
- **Sixteen statements that were wrong** were corrected, each after comparing it
  with the code: among them the README's count of limitations, the gateway
  README's "fixed in code" for an address that `--addresses` changes, the
  broker README's missing Windows parts and options, and three diagrams that no
  longer matched the code. Passages that told what the lab used to do now say
  what it does
  ([the list](workflow/releases/0.19.0/docs-stale-facts/outcome.md)).
- **One name for the model gateway.** The pages said "LLM gateway", "model
  gateway" and plain "Gateway" for the same thing; they now say model gateway,
  the name the broker prints. The project's name keeps "LLM Gateway".
- **An example that named an error the authorization server never sends**
  (`invalid_grant`) now names the one it does (`invalid_client`).

### New pages

- **[The whole lab in one picture](docs/concepts/the-whole-lab.md)**: every part
  in one diagram, with the browser, the signing helper, GitHub's tool server
  and Bedrock, and one table of who holds what and what each part never holds.
- **[The threat model](docs/threat-model.md)**: eight attackers, what each
  tries, the control that stops it and the test that shows it, what the lab
  does not defend against, and which controls no test stands behind. Its
  pieces were in six places.
- **[What each service says, and what to do](docs/messages.md)**: every line a
  server prints when it will not start and every event it logs when it refuses
  a request, with its status and what to check. Read from the code; none of the
  failures was caused on purpose to try the advice.
- **Three concept pages, each with diagrams**:
  [the signing helper](docs/concepts/signing-helper.md),
  [a streamed reply from Bedrock](docs/concepts/bedrock-text-stream.md) and
  [the replay stores](docs/concepts/replay-stores.md).
- **[From this lab to a real deployment](docs/from-lab-to-deployment.md)**, for
  an organization that wants this design for many people: what to keep, what to
  replace, how the laptop side reaches every machine, and what the lab does not
  answer. Advice, not a tested procedure.
- **[Change which models a running AWS host may call](deploy/aws/bedrock.md#change-which-models-the-host-may-call)**,
  a step the 0.18.0 live run wrote by hand. Not yet run in the form the page
  gives.

### Videos

- **Fourteen explainer videos where there were seven**, all describing 0.19.0:
  the seven older ones made again, and seven new ones. They play on
  <https://chief-builder.github.io/explainers/secure-claude-code/> and are no
  longer files in this repository; the
  [Watch section of the index](docs/README.md) links to each.
- **A transcript for every video**, in
  [`docs/media/transcripts`](docs/media/transcripts), and
  [one page of the facts the videos state](docs/media/video-facts.md), each
  with the page that backs it. The videos were not watched against their
  transcripts for this release.

### Changed pages

- **The README** says who it is for and where to start, points to the index
  where it repeated it, and holds each known limitation to one line.
- **[The documentation index](docs/README.md)** has four parts (Run, Understand,
  Watch, Evidence), a reading order, and rows for the MCP guide, a typed
  session, the AWS guide and the Windows page, which it did not list.
- **[The limitations](docs/limitations.md)** are in five groups, security first,
  where they were in the order they were found; the README's list has the same
  groups. One was added: the broker, and the Bedrock adapter for all users,
  take one request at a time.
- **[The glossary](docs/glossary.md)** has ten more entries.
- **The component READMEs** of the model gateway, the MCP gateway and the
  authorization server each have a table of their options, and the MCP guide's
  limits are grouped.
- **The two code walkthroughs**
  ([authorization server](docs/concepts/authorization-server-walkthrough.md),
  [model gateway](docs/concepts/gateway-walkthrough.md)) name the broker as the
  caller and show the Bedrock branch.
- **The Windows page for AWS** gives the broker's command for a real model and
  says that the host turns itself off after three hours.
- **This changelog** has a date and a link to its tag on every release, and
  releases before 0.10.0 are in [`CHANGELOG-archive.md`](CHANGELOG-archive.md).

### Known and not fixed

- The video files of earlier releases are still in this repository's history,
  so a clone is no smaller. The videos' source is not in this repository.
- Filed on the [roadmap](workflow/ROADMAP.md#backlog) and not done: entries
  in the list of deliberate mistakes for the controls the threat model names
  without one; the AWS host's scripts, which still say "LLM gateway"; and a
  word to replace by hand on the Windows page for AWS.
- What 0.18.0 listed here still holds: no code changed.

## 0.18.0 (2026-12-19) — A tool server the lab did not write, and long sessions with real models

Tag: [`v0.18.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.18.0)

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

## 0.17.0 (2026-12-15) — The broker says why it stopped

Tag: [`v0.17.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.17.0)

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

## 0.16.0 (2026-12-14) — Plainer documentation, separate hosts decided, two small fixes

Tag: [`v0.16.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.16.0)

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

## 0.15.0 (2026-12-13) — On Windows the session's key is held in the TPM

Tag: [`v0.15.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.15.0)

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

## 0.14.0 (2026-12-13) — The laptop side runs on Windows

Tag: [`v0.14.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.14.0)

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

## 0.13.0 (2026-12-12) — Windows support is decided, and three gaps are closed

Tag: [`v0.13.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.13.0)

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

## 0.12.0 (2026-12-11) — The lab's addresses are configuration

Tag: [`v0.12.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.12.0)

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

## 0.11.0 (2026-12-10) — A session that lasts longer than five minutes

Tag: [`v0.11.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.11.0)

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

## 0.10.0 (2026-12-09) — A session a person types in

Tag: [`v0.10.0`](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.10.0)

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
