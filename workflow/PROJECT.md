# Secure Claude Code – MCP & LLM Gateway

A reference implementation that connects Claude Code on macOS to AWS Bedrock through
a model gateway, using OAuth 2.0 token exchange and DPoP sender-constrained tokens.
Its readers are engineers and security architects who want a worked example. It is a
synthetic lab, not a product: "working" means the offline test suites pass and the
documented lab flow runs end to end on one Mac with disposable keys.

## Process profile

How much process this project runs. Options, typical combinations per phase, and
when to change a value: the swe-workflow skill's "The process profile" section. Changing a value is a workflow change: one
line of reason, and the human says yes.

- Team: solo
- Phase: stabilizing — since 2026-11, the repository is public and others may rely on it
- Merge path: pull request, self-reviewed
- CI: required to merge — enforced since 2026-11-25 by branch protection on `main`; the two `test-windows` lines are among the required checks since 2026-12-13
- Deploy target: none
- Released versions maintained: no
- Autonomy: stop at gates
- Unused playbooks: none

## Commands

- Build: none (the components run from source)
- Test: `uv sync`, then `for c in mock-llm mock-mcp oauth-lab oauth-as gateway broker; do (cd components/$c && uv run python -m pytest -q); done` and `(cd tools && uv run python -m pytest -q)`
- Lint: `uv run ruff check` (a small rule set; no formatter, no type checker)
- Windows: nothing here runs Windows code. The `test-windows` job in CI runs the broker's suite, `components/oauth-as/tests/test_windows_private.py`, the signing helper's tests against its software-store variant, and the two Windows lists of deliberate mistakes (`mutants-windows.toml` and `mutants-tpm.toml` under `workflow/verification/properties/`; every entry of the second but `W-TPM-9`, which needs a TPM) on every push; push the task branch and read that job. What needs a TPM runs only on the owner's Windows laptop, with `SECURE_SIGNER_TEST_BINARY` set
- Docs check: `uv run python tools/check_docs.py` (links, heading anchors, shell blocks)
- AWS host rehearsal: `bash deploy/aws/rehearse.sh` (needs Docker; about thirteen minutes on this Mac, the last five of them two containers set up as the two hosts; run after any change under `deploy/aws` or to a service's command line), and `shellcheck deploy/aws/*.sh`
- Run locally: follow `docs/quickstart.md`; `components/gateway/README-mcp.md` adds the tools
- Version lives in: `pyproject.toml`, field `version`

All components share one environment defined by the root `pyproject.toml` and
`uv.lock`. Change dependencies there and run `uv lock`. The same file lists the
component directories that are importable.

## Architecture in brief

- `components/mock-llm` — Component 1, an Anthropic Messages-compatible mock.
- `components/mock-mcp` — a mock MCP tool server built with the official MCP SDK,
  for the MCP gateway to sit in front of.
- `components/oauth-lab` — Component 2A, Keycloak browser sign-in with PKCE.
- `components/oauth-as` — Components 2B and 3, the authorization server and RFC 8693
  token exchange, plus the DPoP verifier (`dpop.py`) shared with the gateway.
- `components/gateway` — Components 4, 5 and 8: token validation, DPoP proofs, nonces
  and replay, and the Bedrock Converse adapter (`bedrock.py`). Also the MCP gateway
  (`mcp_gateway.py`), a separate process that imports the same token and proof
  checks and applies per-tool rules in front of the mock MCP server and, when the
  tool policy names it, GitHub's own MCP server on the internet, with a GitHub
  token for each lab user read from a folder at start.
- `components/broker` — Components 6 and 7: the local broker that launches Claude
  Code, and the two signing helpers under `native/`: Swift for the Mac's Secure
  Enclave, C# for a Windows laptop's Trusted Platform Module (TPM), built by
  `native/build_signer.py` and spoken to by one client, `hardware_signer.py`. In MCP mode the broker
  is also Claude Code's MCP server on loopback and relays to the MCP gateway.
  The broker also runs on Windows 11, with either key: what Windows does its
  own way is in `broker_windows.py` (the job that ends Claude Code, requests to
  stop, the console) and `components/oauth-as/windows_private.py` (the rule and
  the calls for a file private to the user), chosen where `sys.platform` is
  `win32`. No server component runs on Windows.
- `deploy/aws` — a CloudFormation template and a host set-up script that run the
  whole server side on two short-lived AWS hosts, an identity host and a gateway
  host, reached from the Mac by SSH tunnels. The stack hands the identity host's
  two public pieces to the gateway host. Not yet run on AWS with two hosts. No
  component code differs. The owner runs every `aws` command.
- `components/oauth-lab/lab_addresses.py` — the one place the six service addresses
  are written. It reads `--addresses FILE` as a program starts; every address in a
  token, a check or a listener's port is built from it.
- Boundaries that must hold: Claude Code never receives a gateway token (model or
  MCP), a key or any AWS credential; only the gateway host holds AWS credentials; every listener binds to
  IPv4 loopback. The MCP gateway's connection to GitHub's server is the one
  connection a component makes out of the lab, apart from Bedrock.
- The API is Anthropic Messages-compatible, not the Bedrock wire protocol. The
  Bedrock backend carries text, and tool calls on a route that lists `tool_use`
  (run live on 2026-12-07 and 2026-12-08 with Claude Haiku 4.5, and on 2026-12-19 with Claude Sonnet 4.6 as well); with the mock model, requests that offer tools
  pass through, which MCP mode relies on. Claude Code is pointed at it with `ANTHROPIC_BASE_URL` and a disposable
  `ANTHROPIC_AUTH_TOKEN`; global Claude Code settings are never modified.

## Design

- UI: none
- Design system: none

## Conventions

- Never use real patient data, production tokens or enterprise secrets. Synthetic
  identities and disposable keys only. One exception, agreed on 2026-12-18: the
  MCP gateway may hold real secrets of one kind, GitHub fine-grained personal
  access tokens that the owner makes, one for each lab user: public repositories
  only, read-only, no account permissions, expiring within 7 days. Each lives in
  a file private to the user under `~/secure-claude-lab`, is read only by the
  gateway, is never in the repository, a log, a reply or CI, and is revoked after
  the run. Claude never reads, prints or copies one; the owner runs anything else
  that uses them.
- Keys, certificates, tokens and replay databases live under `~/secure-claude-lab`,
  never inside the repository. Do not read, copy or create key material in the
  repository.
- Logs and audit events carry event names and request IDs only, never credentials,
  tokens or prompt content. One exception, agreed on 2026-11-27: the MCP gateway's
  audit lines also carry the user's mapped identity and the name of a tool the
  policy allowed, because no other record says who called which tool. Never
  arguments, results, or a tool name supplied by the caller.
- Prefer open-source and free components for local development.
- Document security limitations where they are introduced. List each in one line in
  the root `README.md` under Known limitations, with its detail in
  `docs/limitations.md`.
- Commit messages follow Conventional Commits (`feat:`, `fix:`, `docs:` and so on).
- Design specs and verification records written before this workflow was adopted
  live in `docs/component-NN/`. They are frozen history. New work goes under
  `workflow/`.

Workflow naming, same in every project: task folders and branches are lowercase words
joined by dashes and share one name; decision records are
`workflow/decisions/<number>-<short-title>.md` with a zero-padded number.

## Branching

- `main` is always releasable. Whether it is protected and whether changes arrive by
  pull request is the profile's merge path.
- On a branching merge path: one short-lived branch per task, cut from `main`, named
  after the task dir. It lives as long as the task, then merges and is deleted. Never
  let a task branch live long enough to need repeated merges from it — that's the
  plan's units being too big.
- Releases are tags on `main`. A release branch exists only when an old version must
  be patched while newer work ships — a hotfix there follows the bug-fix playbook and
  the fix lands on `main` too.
- Force-pushes always stop for a human, on every merge path.

## Workflow amendments

- Plan approval is always required for a change to token validation, DPoP, replay
  protection, key handling or the broker's local boundary — a mistake there defeats
  the purpose of the project.
- Never claim something is tested unless the tests were actually run. Report skipped
  tests as skipped, and say which checks were offline and which were live.
- A change to an accepted protocol behavior is followed by a live lab run before the
  task closes, recorded in the task folder — offline tests alone do not re-prove it.
- A task that adds or changes a security check shows that the check is really
  tested: remove or weaken the check, confirm at least one test fails, restore the
  file, and list in the task's record which checks were tried. A passing test proves
  the code works, not that the test would notice if it did not.
- A task that adds or changes a concept adds or updates a diagram for it under
  `docs/concepts/`, written as Mermaid so it renders on GitHub — the owner wants the
  ideas explained visually as they are built.
- Every task that changes code or a documented procedure gets an independent
  verifier pass before its pull request, and its findings are answered in the
  task's record. Wording-only changes are exempt. Agreed on 2026-12-03: in 0.5.0
  the verifier found real problems in all five tasks.
- Never put deliberate load on the owner's Mac without asking first: no busy loops,
  no load generators, no stress on every core. To learn whether a timing test
  fails on a busy machine, repeat it, or run it in a container with a CPU limit,
  which ends with the container. Anything started in the background is bounded
  (a time limit), stopped by a `trap` on exit, and its `kill` errors are never
  hidden; the shell here is zsh, which does not split `$pids` into separate
  arguments. Every brief to a subagent says this, and when a subagent finishes
  its leftover processes are looked for. Agreed on 2026-12-11: a verifier's 28
  busy loops were never stopped and the owner's computer crashed.
- The `sketch` skill and the `swe-workflow-guide` mod are not installed — the project
  has no user interface. Ignore the references to them in `CLAUDE.md` and the skill.

## Known pitfalls

- `gateway` imports from `oauth-as` and `broker` imports from `gateway`, so a change
  to `oauth-as` requires rerunning all three suites. The MCP gateway's tests import
  `mock-mcp`, and both gateways share `gateway.py`'s checks, so a change to either
  reruns the `gateway` suite.
- Components import each other as plain modules. The directories are on the import
  path only because `uv sync` installs the project in editable mode (see
  `dev-mode-dirs` in `pyproject.toml`), so run everything with `uv run`. A module
  name must be unique across `mock-mcp`, `oauth-lab`, `oauth-as`, `gateway` and `broker`, and
  installed packages are found before these directories; `tools/tests` fails if a
  dependency ever shadows one. A host without the editable install needs
  `PYTHONPATH` set to the directories a component imports from.
- Without `LAB_TLS_DIR`, 23 live Keycloak tests skip; without
  `SECURE_SIGNER_TEST_BINARY`, 49 hardware signer tests skip (41 run on a Mac
  with it set, all 49 on a Windows laptop with a TPM). A green run does not
  cover them. On a Mac, 17 more broker tests and 16 in `oauth-as` are Windows-only
  and skip; on the Windows job the broker's run skips the hardware tests and 44 more, each with its reason.
- The permission rules deny the Read tool on `~/secure-claude-lab` and on key and
  certificate files, so existing lab directories cannot be inspected; build a fresh
  lab instead.
- Every pull request gets two CI runs (push and pull request). Read every line of the
  check list before calling it green — a failing job has been missed this way once.
- `astral-sh/setup-uv` has no floating major tag; pin a full release tag.
- Docker can only mount files from folders it shares. A clone in a temporary or scratch
  folder makes Keycloak fail with the realm file "Is a directory"; test clones go
  under the home folder.
- Prove a documented command by pasting it into an interactive shell, not by running
  it as a script: the two behave differently. CI rejects `#` comment lines in shell
  blocks, the one difference found so far, but cannot find the next one.
- Do not link to source line numbers (`file.py#L12`); they go stale and CI rejects
  them. Link to the file and name the function.
- The secret scan flags a literal credential in an example `curl` authorization
  header, even a placeholder. Use a shell variable in examples. Known false positives
  go in `.gitleaksignore`.
- Lab certificates last 7 days. An expired certificate looks like a trust failure.
- The broker reads Claude Code's `stream-json` report in MCP mode, and that format
  can change with a Claude Code update. After one, run
  `uv run python manual_claude_check.py --mcp` in `components/gateway`.
- Set a task's roadmap row to `shipped` in its pull request, before asking for the
  merge. `main` takes changes only through pull requests, so a row left at
  `in-progress` stays wrong until the next one. This was missed twice in 0.3.0.
- This Mac runs a newer Python than CI, and they differ: before 3.14.x, waiting
  for a child process does not return while something it started still holds its
  output open. Code that starts processes is checked on Linux with the oldest
  supported Python before pushing: clone under the home folder and run the suite
  in a `python:3.12-slim` container (`pip install uv`, `uv sync`, `uv run python -m
  pytest`).
- On AWS, a security group's description allows only a fixed set of characters; an
  apostrophe fails the stack. `tools/tests/test_deploy_template.py` checks it.
- Keycloak's first start on a `t3.medium` takes more than three minutes. A wait
  that suits the Mac is too short there.
- Run a documented block by reading it, not by its position in the file: positions
  shift when a block is added. This once ran AWS commands the owner had reserved.
- An AWS permission limited to calls made through CloudFormation is not limited to
  what the stack made: whoever holds the key writes the template, and a template can
  point at existing resources. Limit the target as well, or say what stays open.
- A continuous-integration runner can have a working metadata address
  (`169.254.169.254`). A check that expects none must block it itself; the host
  rehearsal failed once on one of a commit's two runs for this reason.
- An empty folder satisfies the docs check on this Mac and is not in the commit, so a
  link to a task folder fails in CI until a file is committed there. Write the
  task's first file before linking the folder.
- An AWS permission that depends on a property of the thing it acts on is refused
  when that thing does not exist. CloudFormation's roll-back asks to delete what
  was never made, so such a condition on a delete action leaves a failed stack
  stuck. Before putting such a condition on a delete action, ask what the roll-back
  of a failed stack will call.
- In a script with `set -o pipefail`, `command | grep -q` fails at random when the
  command prints more than fits in one write: the search stops at the first match
  and the command is cut off. Put the output in a variable first. This stopped a
  correct host's set-up 9 times in 4,000, and half the time on a busy machine.
- The HTTP library does not wrap every connection error: an operating-system error
  can come through as it is. Catch `OSError` next to `httpx.HTTPError` where the call
  is made, or a clause further up, written for something else, will name it. This
  was found in four places across 0.5.0 and 0.6.0.
- A check that expects "no connection" between two machines needs a control: a
  listener opened on purpose that the other machine must reach. Some Wi-Fi networks
  keep their devices apart, and then every port looks closed. This voided a
  reachability check once; a phone's hotspot let the two Macs through.
- A test stand-in for an HTTP reply must be a stream (`httpx.Response(stream=...)`),
  as live replies are; one built with `content=` or `json=` cannot be read in
  pieces and fails for the wrong reason.
- Code that holds back part of a streamed reply stops writing while it holds it, and
  the Bedrock worker notices a caller who has left only when it writes. Anything that
  keeps pieces must look for the departure itself and limit how many pieces it keeps,
  not only their size. The verifier found both in `bedrock-tool-use`.
- "This value can be written as JSON" is true only for the stack it was checked
  on. A check made in one place passes values that fail to be written in another,
  and which place has less room cannot be reasoned out: it went both ways in the
  MCP gateway. Write the value where it is sent, before logging success, and
  refuse there. Found in `mcp-reply-write-failure`.
- How deep Python's JSON reader and writer go differs between builds of one
  version, not only between versions: on this Mac the Homebrew Python 3.14.7 and
  the one `uv` installs disagree, and a fresh clone gets the second. A test that
  needs "read but not writable" must nest objects as well as lists, and is proven
  able to fail on each build it is meant to guard. Found by the verifier of
  `broker-deep-body-rewrite`.
- A service's library does not say everything the service sends. Bedrock marks a
  tool call with `type` set to `tool_use`, and the library lists only
  `server_tool_use` for that member. A check that allows exactly the members it
  knows is proven only against a live reply; plan the first live call as the one
  that may be refused, with a way to see the reply's shape.
- The web server (uvicorn) drops a write to a client that has left without an
  error, and tells whoever waits for a disconnect "disconnected" when a response
  is complete as well. Code that waits for "the response or a disconnect, whichever
  is first" must not wait for anything after its last write, or a complete response
  is logged as a disconnect. Read the server before modelling or changing that code.
- A child process that was killed and never waited for still has an entry on Linux,
  and asking "is this process there" says yes; on this Mac the entry is gone at
  once. A test that checks a child has ended waits for it instead. The Linux run
  caught this in `broker-interactive-session`.
- An interactive Claude Code lets the person run a shell command (`!`) and attach
  a file (`@`) whatever tools are turned off for the model, and documents no switch
  for either. "Built-in tools off" describes the model, not the person. Found by
  the verifier of `broker-interactive-session`.
- Keycloak ties its tokens to a DPoP key whenever a sign-in sends a proof, and
  answers `DPoP`. Only the client setting `dpop.bound.access.tokens` makes it refuse
  a sign-in without one, and no reply shows which is in force. A statement about
  what an older lab does is checked against an older lab; the spec of
  `signer-keycloak-endpoint` said one would fail, and it did not.
- A test that replaces a class with a stand-in shows what the caller handed over,
  not what was sent. For "the request carries X from key K", run the real class
  against a stand-in server and read the request. The verifier found this gap in
  `signer-keycloak-endpoint`.
- The three offline checks with Claude Code (`manual_claude_check.py` with no
  option, with `--mcp` and with `--bedrock-mcp`) run in their own workflow,
  `.github/workflows/claude-code.yml`, with the newest Claude Code: every day and
  on every push, on Linux. It is not a required check, so read its line as well
  before a merge; a red one may be a new Claude Code release and not the change.
  An interactive session and Windows are not in it. Two of the checks failed
  unnoticed from 2026-12-08 until the 0.10.0 release checks, when they were run
  only by hand.
- The property-test library (Hypothesis) picks some of its examples from constants
  it finds in the project's own code, so adding a constant anywhere changes which
  examples every test tries, in CI as well. A deliberate mistake that was caught
  only by a generated example can stop being caught by a change to an unrelated
  file. After adding constants, rerun the whole list of deliberate mistakes, and
  pin an example (`@example`) for any that is no longer caught. Found in
  `broker-token-refresh`, where two went uncaught.
- An entry in the list of deliberate mistakes quotes the code it changes. A task
  that edits a quoted line makes the entry impossible to apply, and a check added
  next to an old one can leave the old one's entry uncaught. A task that changes
  a file the list names reruns the whole list before its pull request: CI runs
  only the two Windows lists. The 0.11.0
  release checks found one such entry, left by `hardware-proof-nonblocking`.
- Keycloak gives every sign-in from one browser the same session name (`sid`),
  also when asked to make the person sign in again; only signing out, or the
  session's end, gives a new one. A probe that signs in by script without keeping
  cookies sees a new `sid` each time and proves the wrong thing. A rule about
  "one sign-in" is tried with two sign-ins that share a browser's cookies. The
  verifier found this in `broker-token-refresh`, where the second broker run was
  refused.
- A test that starts a process and then waits for a time measured in whole
  seconds needs room for the process to start: a "one-second" token can have a
  few milliseconds left. Found in `broker-token-refresh`, 2 failures in 18 runs.
- Five suites run a second time in a child process with a second addresses file
  (`tests/test_other_addresses.py`). A test that writes one of today's addresses
  or ports as a literal passes alone and fails there: take the value from
  `lab_address_sets.MINE`. A constant put back to a literal is noticed only by
  that second run.
- The Secure Enclave helper refuses to work while the Mac's screen is locked, and
  every hardware test then fails with "Hardware signer unavailable". A long run
  outlasts the screen lock: do the hardware tests while the owner is at the Mac.
- A command of the form `(test run | tail) && git commit` commits on a failing
  run, because the exit status is the last command's. A failing test was
  committed this way once in `addresses-as-configuration`; read the result first.
- The web server stops reading a connection that sends anything after a request's
  body, and a connection it is not reading reports no close. Code that watches
  for a caller who leaves does not see such a caller go. Found by the verifier of
  `mcp-departed-caller`; it is a listed limitation of the broker.
- The first run of the sign-in suite after Keycloak starts failed twice in the
  0.13.0 release checks, in different tests, once with a request past its
  five-second limit. A fresh Keycloak alone does not do it: 10 fresh starts in
  0.16.0 passed, the slowest test at 3.6 seconds with Keycloak held to a third of
  a CPU. A fresh Keycloak is about twice as slow as a warm one, so on a Mac busy
  with other checks, run the suite once before the run that counts, and keep a
  failing run's whole output: without it the cause cannot be found.
- The AWS library's `Stubber` hands the caller an error that is already read: no
  reply exists, and the library's reading and retrying never run. To test what the
  library makes of a reply, give it one from a `before-send` handler, with the real
  client's retry setting. Found by the verifier of `bedrock-model-not-ready`.
- This Mac has no `timeout` command (and no `gtimeout`). A command wrapped in
  one does not run, and a line that prints only the last line of its output
  hides that. Bound a command with the tool's own time limit, or with
  `perl -e 'alarm 120; exec @ARGV' command`. A whole run of the suites did
  nothing this way in `bedrock-midstream-throttle`.
- CI's Windows machine is not an ordinary Windows machine: its user is an
  administrator (may make symbolic links, may give a file away) and Git's Unix
  programs such as `sleep` are on its `PATH`. Two tests passed there and failed
  on the owner's laptop in `windows-broker-software-key`. A Windows test starts
  Python, not a Unix program, and skips with a reason where it needs a right.
- A Windows structure declared for `ctypes` gets padding that Windows' own
  layout may not have: a 64-bit field after a 32-bit one moved every later field,
  and the reader refused every correct key. Declare such fields as 32-bit halves
  and test the accepting case on Windows, not only the refusals.
- A Windows job object holds only what its members start after they join. Start
  the process suspended, add it, then let it run; a test that passes without that
  only won a race. Found by the verifier of `windows-broker-software-key`.
- Claude Code on Windows names a folder in its configuration with forward
  slashes and the drive letter in either case. A name written with backslashes
  is not found, and an interactive session asks whether to trust the folder. To
  learn what Claude Code expects in its configuration, read the file it writes.
- Windows PowerShell 5.1, which a Windows 11 laptop opens by default, differs
  from a Mac's shell where a page's blocks are concerned: `>` writes UTF-16 (use
  `Out-File -Encoding ascii` for a file another program reads), `curl` is not
  curl (write `curl.exe`), scripts are blocked (give blocks to paste, and keep
  values in text files, not a script to load), and an empty argument (`-N ''`)
  is dropped.
- The broker says why it stopped in fixed words (`broker_reasons.py`) and never
  prints an error's text. A new way to stop needs a phrase there; a page quotes
  the phrase, not the error.
- An error raised while another is being cleared up replaces it, also when the
  clearing-up only passes on what a task had raised. Code that says why something
  stopped keeps the first error itself, and is tested with a clearing-up that
  fails. Found by the verifier of `broker-failure-reasons`, where a crashed
  listener was reported as a failed clear-up.
- CI's Windows machine has the C# compiler that ships with Windows (`csc.exe`) and
  no TPM. The Windows signing helper is tested there through a variant the tests
  build from its source (`components/broker/tests/tpm_tools.py`); a change to a
  line that file quotes makes the variant fail to build, loudly. A green CI run
  does not cover the key's secret, the helper's two checks at start, or the lock.
- A question about CI's machine, or about whether new Windows code compiles, is
  answered in three minutes by a throwaway branch with a one-job workflow, deleted
  afterwards. Do this before asking the owner to try anything on the Windows
  laptop: both trial programs of `windows-tpm-helper` ran there first, and
  everything worked on the laptop at the first attempt.
- A test that starts a program of its own gives it the run's addresses
  (`--addresses`, from `lab_address_sets.MINE`); without them it passes alone and
  fails in the second run with other addresses, and only where the test is not
  skipped. One such test failed on the owner's laptop and nowhere else.
- Claude Code turns on a keyboard mode in its window and, when the broker stops
  it at once, leaves it on: Ctrl-Z then arrives as `^[[122;5u`. Try anything
  typed by hand in a new window, not in one where a session was just ended.
- Windows' TPM key store makes no key without a name, and lets a key be deleted
  without the secret it was made with. A statement about what a key store allows
  is tried on the store in question: the software store allows and refuses
  different things.
- GitHub's jobs share one package cache for each Python version (`setup-uv`
  saves it by default), and the first job to finish writes it. A job that runs a
  program downloaded at run time turns the cache off (`enable-cache: false`), or
  the required tests install from what it left. `npm install` also skips a
  package's install script unless it is allowed by name, with only a warning.
  Both found by the verifier of `claude-code-release-check`.
- In the host rehearsal, `refuse` passes when a command fails for any reason, so
  a script that did the wrong thing and then failed passes too. For "this call is
  refused at its words", use `usage_only`, and keep a check after it that nothing
  was made. Both faults of `aws-script-arguments` would have passed `refuse`. The same holds
  for a wrong input that a later check also refuses: ask for the refusal's own
  words, or removing the first check changes nothing. Three checks of
  `two-host-stack` could be removed unnoticed until then.
- Two things started together have not been shown to overlap. A run meant to replace
  tokens while requests were in flight replaced them after every proof was made, and
  passed. Put the change at the moment in question, or record the order and check
  it. Found by the verifier of `broker-timing`.
- A list of a program's checks made by reading its refusals leaves out what a
  library refuses for it. Checking a server's certificate was missing from the
  broker's list, and every offline test replaced the client that does it, so
  none noticed it turned off. Found by the verifier of `broker-failure-map`.
- Docker on this Mac is Colima, and it is not running unless someone started it.
  Before the host rehearsal run `colima start`, and `colima stop` after, if you
  were the one who started it. With it stopped the rehearsal ends at once with
  "failed to connect to the docker API".
- A name that is used as a file name is checked where the file is opened, even
  when the place it came from already checks it. The loader of GitHub tokens read
  a file outside its folder for a user named `../x`, which no policy file can
  hold, until a test tried it. Found in `outside-tool-server`.
- In the lists of deliberate mistakes, text in single quotes is taken as written:
  `\n` there is a backslash and an `n`, as in the code it quotes, and `\\n` matches
  nothing. A rule's ID is shared by every module's rules, so look for it in
  `rules.md` before using one; the runner stops at "Two mutants share an ID".
- A test that hands the MCP gateway's app to `TestClient` does not start the mock
  tool server behind it, so the mock "fails" and its tools are left out of the
  list. Use the lab's `run`, or give the lab a stand-in for the mock.
- A tool server can ask for a call's arguments a second time as request headers:
  a tool marks them with `x-mcp-header` in its list, and the server refuses a call
  without them (status 400, error -32020). GitHub's server does this for `owner`
  and `repo`. The gateway repeats those two from a table in its code (`REPEATED`);
  a tool of an outside server that fails with that error needs its name there.
- What an outside server sends is known only from a recording, and the first
  recording finds the first refusal only. GitHub's refused two of three calls for
  a missing header, and with that fixed the gateway refused the third's reply for
  its form. Plan for two recording runs, and record every tool the policy names.
- A model the Bedrock console lists is not always one the account may call, and
  the lab's log keeps Bedrock's error code, not its reason. Before a model's name
  goes into a stack, the owner sends it one word in the console. Three listed
  models were refused in `real-model-long-session`, and a second host was made
  for one of them.
- A container on a Docker network of its own has Docker's name service listening
  at `127.0.0.11`, and two networks cannot be given the same range. A check of
  "every listener" leaves that address out, and a script that makes a network
  lets Docker choose its range. Both found in `host-setup-by-role`, the second
  when two rehearsals ran at once.
- A gateway that failed to fetch the public keys waits 5 seconds before it tries
  again, and keeps fetched keys for 60. A check of "the keys can be fetched now"
  waits 6 seconds after the way opens and 65 after it closes.
- A test's wrong input must be wrong for one reason only, and that reason is
  tried by hand first. A "certificate another one signed" made with the
  authority's own key and name was a certificate that signs itself, and the
  correct check accepted it. The SSH client also refuses to forward after a
  changed host key even with host-key checking off, so turning checking off was
  a deliberate mistake nothing could catch. Both in `host-setup-by-role`.
- A live run that needs the owner twice with a break between does not fit one
  host: it powers itself off three hours after it starts and cannot be started
  again. Plan each sitting as its own host, and save the host's logs before any
  pause.
- A script handed to the owner with words to replace (`PROFILE_ID`) gets run as
  written. Give the finished line, or make the script refuse the placeholder.
- A live lab run sets `LAB_HOME` to a folder of its own under `~/secure-claude-lab`.
  Without it the quickstart's first block writes over the owner's `lab.env`.
