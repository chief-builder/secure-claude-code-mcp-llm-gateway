# Outcome: aws-single-host

Consumes: [spec.md](spec.md), [plan.md](plan.md)
Date: 2026-12-02 (the live run ended on 2026-12-03 UTC)

## What was built

Under `deploy/aws/`, with no change to any file under `components/`:

- **`template.yaml`.** A CloudFormation template for one host: a security group
  with one inbound rule (SSH from one address), a role that may call one Bedrock
  model, a key pair made from a public key, and an instance that waits for the
  host's own success signal before the stack counts as created.
- **`host-setup.sh`.** What the host runs once: pinned and checksum-checked
  downloads, one operating-system user per service, keys created by the user that
  reads them, a firewall rule that keeps the AWS role's credentials to the LLM
  gateway's user, Keycloak from the repository's compose file, five `systemd`
  units with the READMEs' commands, and the health checks.
- **`README.md`.** The Mac-side procedure in checked shell blocks, including how to
  make an AWS user for the lab.
- **`operator-policy.json`.** The AWS permissions the person running the procedure
  needs.
- **A test,** `tools/tests/test_deploy_template.py`, that holds the template to its
  rules without AWS, and one test-only dependency, `pyyaml`.
- **Documentation.** `docs/concepts/servers-on-aws.md` with a diagram; the root
  README's running section and Known limitations; the documentation index.

## Differences from the spec and plan

- **Five service users, not six.** Keycloak's container runs under the numeric user
  1000, which on the host is the administrator account `ec2-user`. That account
  can become root anyway, so it owns Keycloak's certificate key, and no sixth user
  was made. The README says so under what is not protected.
- **The image is found by a command, not by the template.** The template first
  asked AWS to look up the current Amazon Linux image, which needs a permission a
  limited user does not have. The README now finds it with `aws ec2
  describe-images` and passes it as a parameter.
- **A policy file and a section on a lab user were added.** The owner's existing
  AWS user could not create the stack. The owner chose to make a user for the lab;
  the permissions it needs are now a file.
- **The host waits five minutes per service, not three,** and prints diagnostics
  when a service does not come up.

## Decided on the owner's behalf

- Docker Compose `v5.8.1` and `uv 0.12.5` are the pinned downloads, each with the
  checksum its publisher lists, for both processor types.
- The role's example model is Claude Haiku 4.5 through the `us.` inference
  profile, the model the 0.2.0 run ended with. Nothing called it in this task.
- The Mac-side session files lived in `~/secure-claude-lab/aws-run/` and were
  removed after the run.
- The host was deleted at the end of the run, on the owner's choice; the
  stop-sequence task will create its own.

## What was run

Offline, on the final code, on this Mac: `tools` 51 passed (22 of them deliberately
broken templates, each refused); `gateway` 196, `oauth-as` 98, `mock-mcp` 28 and
`mock-llm` 27 passed; `broker` 127 passed and 15 skipped (the hardware tests);
`oauth-lab` 34 passed and 11 skipped (need Keycloak); lint, `shellcheck` on the
host script, and the documentation check clean. No file under `components/`
changed.

**Rehearsal, before any AWS.** The host script's first half was run in a local
`amazonlinux:2023` container: installs, users, folders, keys and policies. Each
service's keys were owned by its own user with owner-only modes, no service user
could list another's folder, and only public certificates were in the shared
folder. Four of the five services were then started from their generated unit
files and answered on loopback. Not rehearsed, because a container has none of
them: Keycloak, the authorization server, `systemd`, the credentials rule and the
success signal.

**The README's blocks.** Those that need no AWS were pasted into an interactive
shell, in a throwaway lab folder, and the parameters they wrote were checked
against the template's patterns.

### Live run

On 2026-12-02 and 03, in `us-east-1`. The owner ran the AWS commands, as a user
made for the lab, from three scripts assembled from the README's blocks. Claude ran
the SSH side with the session key. It took five attempts.

| Attempt | What happened | Cause | Fix |
|---|---|---|---|
| 1 | Refused before anything was made | The owner's existing AWS user may not read the image parameter the template looked up | Image found by a command instead |
| 2 | Refused at the image lookup | The same user may not list images either | The owner made a user for the lab with `operator-policy.json` |
| 3 | The security group failed; the roll-back then stuck on the key pair | An apostrophe in the group's description, which EC2 refuses. The key pair resource needs two more permissions to delete | Description reworded and now tested; permissions added |
| 4 | The host started and reported failure; the stack rolled back | Not seen directly: the captured console output stops at Keycloak's start. Most likely Keycloak needed longer than the three minutes allowed | Five minutes, and diagnostics on failure |
| 5 | `CREATE_COMPLETE` | | |

Attempts 1 to 3 made no host. Attempt 4's host ran for a few minutes.

On the fifth host, built from commit `30edc1d`:

1. *Identity.* The fingerprint the host answered with over the network was the one
   AWS had recorded from its console: `SHA256:pxpQGX…LFR4`.
2. *Certificates and tunnels.* The four public certificate-authority files were
   fetched with the documented `scp`, the tunnels opened with the documented `ssh`,
   and the four health checks passed with the unchanged commands.
3. *The MCP run.* With no lab server running on the Mac, and the owner signing in
   to Keycloak (served from AWS) on the first attempt, the broker ended with exit
   code 0 and:

   ```text
   MCP tools: mcp__lab__lab_echo
   MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
   ```

   The MCP gateway's log on the host, request IDs removed:

   ```text
   mcp_gateway event=dpop_nonce_required
   mcp_gateway event=discovered subject=synthetic-gateway-subject-01
   mcp_gateway event=tools_listed subject=synthetic-gateway-subject-01
   mcp_gateway event=tool_called subject=synthetic-gateway-subject-01 tool=lab_echo
   ```

4. *Separation on the host,* by commands run over SSH:

   | Check | Result |
   |---|---|
   | Listeners | The six services on `127.0.0.1` only; `sshd` is the only public one |
   | Users | `lab-as`, `lab-gateway`, `lab-mcp`, `lab-model`, `lab-tools`, one process each |
   | A request for the role's credentials | Refused for `lab-as`, `lab-mcp`, `lab-model`, `lab-tools` and `ec2-user`, and from inside Keycloak's container; answered for `lab-gateway`, which could name the role |
   | Private files | Twelve key and secret files, each mode 600 and owned by its service's user |
   | Cross-reading | None of 25 pairs of service user and another's folder could be listed |
   | Start-up log | Contains neither shared secret and no private key |
   | Commit on the host | `30edc1d`, as asked |

5. *From outside.* From the Mac, port 22 answered and ports 8080 to 8083, 8765 and
   8767 did not.
6. *Removal.* `DELETE_COMPLETE`, and the five nothing-left commands printed
   nothing.

Set-up took just under nine minutes. Memory in use was 1.2 GiB of 3.8.

**Where the keys were.** The signing key and all server keys were created on the
host by `host-setup.sh` and nothing in the procedure copies them; the only files
fetched were the four public certificate-authority files. The broker's client key
and the session SSH key were created on the Mac, and only their public halves were
sent, as stack parameters.

**Not checked.**

- That port 22 refuses other addresses. Only one address was available to test
  from; the template's rule and its test are the evidence.
- The reply Claude Code's sign-in page gave, beyond the owner's word.
- The hardware signer with the AWS host. The software key was used.
- `aws cloudformation update-stack` after an address change, which the README
  describes.
- The Bedrock backend on this host. It is the next task.
- That the new diagram renders on GitHub; it was rendered locally with GitHub's
  Mermaid version.

**Spending.** Not read from AWS. Estimated at well under 10 cents: one host for a
few minutes and one for about three quarters of an hour, at about 5 cents an hour.

## Two things that went wrong in the process

- **Claude ran three AWS commands.** The owner had chosen to run every AWS command.
  While running the README's blocks by their position in the file, Claude ran the
  wrong block: the README had gained two blocks and the positions had shifted.
  That block held two `describe-stacks` calls, which succeeded, and one
  `get-console-output`, which AWS refused, all under the owner's default profile
  and not the lab's. They only read. Nothing was created or changed. From then on
  each block was checked for AWS commands before it was run, and the owner was
  told.
- **Claude told the owner that billing had started when it had not.** After
  attempt 3 was accepted, the stack failed before any host was made. Corrected in
  the next message.

## Checks shown to be tested

`tools/tests/test_deploy_template.py` holds 22 deliberately broken copies of the
template, and the test passes only if every one is refused. They cover: a second
inbound rule, a wider address or port range, a pattern that would accept a range
of addresses, a wider role action or resource, an added managed policy, a role
anyone could take, an unencrypted or kept disk, the old credentials method or a
second hop, a host that terminates on shutdown, no scheduled power-off, tracing
in the start-up script, a hidden or unchecked parameter, no wait for the host's
signal, a second security group, an extra resource, a missing tag, and a
description EC2 refuses.

The host script's rules are not held by a test. They were checked by the
rehearsal and on the live host, and would have to be checked that way again after
a change.
