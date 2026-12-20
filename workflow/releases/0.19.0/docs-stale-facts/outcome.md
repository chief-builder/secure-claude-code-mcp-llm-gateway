# Outcome: docs-stale-facts

Status: done on 2026-12-19. Wording and diagrams only; one documented command
changed. No component's code or test changed.

The task, from the roadmap: correct the sixteen errors that
[the review of the documentation](../docs-and-videos-review/report.md) lists under
D1, and move what is history out of current pages (D13).

## What was corrected

Each line was compared with the code or the other page again before it was
changed.

| Where | Before | Now | Compared with |
|---|---|---|---|
| `README.md`, Known limitations | "cover all 25 limits" | "every limit listed here": no count to go stale. Both lists have 27 after this task | both lists counted |
| `CHANGELOG.md`, 0.18.0 | "no command … changed", after a line that names one that did | "no other command" | the line above it |
| `README.md`, Running the lab | every component README covers running that part "on its own" | only the two mocks run alone; start with the quickstart | the review's reading of each README |
| `workflow/PROJECT.md`, Commands | follow the READMEs "in the order the root README lists" | follow the quickstart; the MCP guide adds the tools | `README.md` has no such order |
| `components/gateway/README.md`, Limits | address, audience and scope "fixed in code" | audience and scope are; the address can be given with `--addresses` | `lab_addresses.py`, `exchange.py` |
| `components/broker/README.md` | Secure Enclave only; three files and four required options missing; a model's tool call dated 2026-12-07 only; no line for the 15-second quiet reply | Windows and the TPM named; `broker_reasons.py`, `broker_windows.py`, `TpmSigner.cs` and `build_signer.py` listed; the folder and three certificate options in the table; both later dates and the second model; the limit added | `main` in `broker.py`, the folder's files |
| `components/broker/native/README.md`, On a Mac | built with `xcrun swiftc` directly | built with `native/build_signer.py`, as the broker's own message says | the script, and the command was run: exit 0, a helper was written |
| `SECURITY.md` | "a password for a synthetic Keycloak user"; nothing on GitHub tokens | one password shared by two users; the GitHub token is named as the one real secret a lab can hold, outside the repository | `realm.json` |
| `docs/limitations.md` | nothing on the hour never reached live; "No mutual TLS" without what it means | both said | the 0.18.0 run's record; the README's line |
| `docs/limitations.md`, `README.md` | one limit in neither list: one request at a time at the broker, and at the Bedrock adapter for all users | added to both | `session.lock` in `broker.py`; `busy` and status 429 in `bedrock.py` |
| `docs/broker-failure-points.md` | "all the phrases" in `broker_reasons.py`; no row for the 15-second gap | four fixed lines named as being in `broker.py`; a row added to the table of a model request | `broker.py`, `https_client` |
| `docs/concepts/interactive-session.md`, lock diagram | replies drawn from the gateway straight to Claude Code | they pass through the broker | the relay in `broker.py` |
| `docs/concepts/mcp-gateway.md`, Who holds what | one tool server drawn, two described twice in prose | both drawn; the prose says it once | the page, `two-tool-servers.md` |
| `docs/concepts/servers-on-aws.md`, first diagram | four ports behind the tunnel; "the owner's address only" | the fifth, 8090 for the public files, drawn; a second laptop's address named | `TUNNEL_PORTS` in `host-setup.sh`, `SecondAddress` in `template.yaml` |
| `deploy/aws/README.md`, step 2 | "all six services have passed their health checks" | Keycloak and the six services the host's script starts beside it, each named | `wait_for` and "starting the six services" in `host-setup.sh` |
| `deploy/aws/README.md`, `servers-on-aws.md`, `two-users.md` | nothing said GitHub's tool server is not on the AWS host | each says so | `host-setup.sh` starts the mock tool server alone |

From D13:

- `docs/concepts/when-a-request-fails.md`: three passages that told what the lab did
  before releases 0.5.0 and 0.6.0 now say what it does.
- `deploy/aws/README.md`, step 2: the sentence that sent the reader to a task record
  now says what that record found, and links it as evidence.
- `docs/limitations.md`: the line on the exchange client's key says what the risk is
  in its own words, and names the Component 6 design as a record of its time.

## Not done, and why

- **"Six services" in three meanings.** The review says the AWS page uses it three
  ways. One place was found there and corrected; the root README and
  `docs/concepts/addresses.md` use it for the six that have an address, which is
  right.
- **Two crowded diagrams** (D13: "How a session ends" and the policy flowchart in
  `two-tool-servers.md`). Redrawing them is not a correction of a fact; it belongs
  with `lab-big-picture` or the task that next changes those pages.
- **The counts of tests** in the READMEs were not checked: no suite was run.

## The verifier's findings

An independent verifier compared every changed statement with the code. It
confirmed most of them, among them the options table, the two locks, the tests of
the one-hour end, that no server asks for a client certificate, the counts of 27
and the three diagrams. It found six problems, all in the wording of this change:

1. **The new row for the 15-second gap gave 504 for both cases.** Once a reply
   has begun the status is already sent and the reply ends with an error event;
   only silence before a reply was seen live. Corrected in the row, the broker's
   README and `docs/limitations.md`, and the row now names the test that covers
   the first case.
2. **"Four other fixed lines" left out the lines of a typed session**: when it
   will end, and "This session is over" with its four endings. The review's
   count was copied. Corrected.
3. **`SECURITY.md` called the GitHub token the one real secret a lab can hold.**
   A lab on AWS also has the AWS access key of whoever creates the host.
   Corrected.
4. **Two pages this task had not touched kept facts it corrected elsewhere:**
   the quickstart ("run and test each part on its own") and the authorization
   server's README ("All are fixed in code", of an address `--addresses` changes).
   Corrected.
5. **The changelog's "no other command" was still too strong:** the same `printf`
   line changed in the guide for other addresses. Corrected. A test command of
   the MCP guide also gained a file; the sentence now speaks of commands that set
   up or run the lab.
6. **The AWS page's "six services" did not match the host script's own words**,
   which count Keycloak apart. Corrected to the script's count.

The verifier did not run the docs check or the build command, and read the
diagrams without rendering them.

## Checks

- `uv run python tools/check_docs.py`: 0 problems.
- The one changed command, `uv run python native/build_signer.py -o …`, was run on
  this Mac with its output in a scratch folder: exit 0.
- No test suite was run: nothing they cover changed.
