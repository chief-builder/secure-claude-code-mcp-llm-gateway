# Plan: aws-single-host

Consumes: [spec.md](spec.md)
Status: **approved** (2026-12-02), including: Claude runs the `ssh`, `scp`, tunnel,
health-check and broker commands; `pyyaml` as a development dependency

## Design summary

Three new files under `deploy/aws/` and no change under `components/`.

**`template.yaml`, the CloudFormation template.**

| Parameter | What it is |
|---|---|
| `OwnerAddress` | The one address allowed to reach port 22, as `a.b.c.d/32` |
| `SshPublicKey` | The public half of an SSH key made on the Mac for the session |
| `ClientPublicKey` | The public half of the broker's client key, made on the Mac |
| `Commit` | The repository commit the host clones |
| `ModelArns` | The Bedrock model the host's role may call |

Nothing secret is a parameter: all three keys are public halves.

| Resource | Rules it holds to |
|---|---|
| Security group | One inbound rule: TCP 22 from `OwnerAddress`. Default outbound |
| Role and instance profile | Trusted by EC2 only; allows `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` on `ModelArns`; nothing else |
| Key pair | Made from `SshPublicKey`, so it is deleted with the stack |
| Instance | `t3.medium`, the current Amazon Linux 2023 image, 16 GiB encrypted disk deleted with the host, instance metadata version 2 only with hop limit 1, powers off (not terminates) on shutdown |

The stack waits for the host to signal that set-up finished, so `CREATE_COMPLETE`
means the six services are up. If set-up fails, the stack fails and rolls back.

**`host-setup.sh`, run once by the host as root at first start.** In order:

1. Schedule the power-off for 3 hours ahead, before anything else can fail.
2. Install Docker, the Docker Compose plugin (a pinned release, checked against its
   published checksum), git and `uv` (pinned the same way). Clone the repository at
   `Commit` and run `uv sync` with the lock file.
3. Create six users: one each for the authorization server, the LLM gateway, the
   MCP gateway, the mock model and the mock tool server, and one that owns
   Keycloak's certificate. Each gets a private folder under `/opt/lab`, mode 700.
4. As each user, create that service's keys and certificates with the repository's
   own commands (`make-lab-tls.sh`, `app.py init-keys`, and the one-line key
   commands from the quickstart). Private keys are written once, by the user that
   will read them, and never moved.
5. Write the public pieces to where the others may read them: the four
   certificate-authority files go to `/opt/lab/public`, readable by all; the
   broker's client public key goes into the authorization server's key folder; the
   two shared secrets between a gateway and its mock are created once and placed in
   each of the two users' folders.
6. Write the exchange policy and the tool policy, with the same synthetic subject
   and the same rules as the local lab.
7. Block the role's credentials: a firewall rule rejects traffic to the instance
   metadata address from every user except the LLM gateway's and root. Containers
   are already stopped by the hop limit; a second rule covers them as well.
8. Start Keycloak with the repository's compose file, then the five Python
   services as `systemd` units, each with its own `User=` and the same command
   lines as the READMEs. Wait for every health check, then signal success.

**`README.md`, the Mac-side procedure,** as shell blocks the documentation check
covers: make the session SSH key and the client key; create the stack; check the
host's SSH identity against the console output AWS shows; fetch the four public
certificate-authority files with `scp`; open one `ssh` connection carrying four
tunnels; run the unchanged health checks and broker command; delete the stack; run
the check that nothing tagged for the project remains.

**Who runs what.** The owner runs every `aws` command, as chosen. Proposed for the
rest, for approval here: Claude runs the `ssh`, `scp` and tunnel commands with the
session key, and the health checks and broker on the Mac, as in earlier live runs.
Those use the disposable SSH key, never the AWS credentials. The owner signs in to
Keycloak when the broker asks.

**One new dependency, for tests only.** `pyyaml`, pinned, in the development
group, so an offline test can read the template. The template avoids
CloudFormation's short tags so an ordinary YAML reader can load it. Alternative
considered: write the template as JSON and add nothing. Lost because a template
with no comments is harder to review, and reviewing it is the point.

**Alternatives considered.**

- *Send the client public key after the host is up, then start the authorization
  server.* Two phases and one more command. Passing it as a parameter lets the host
  start everything on its own.
- *Run Keycloak with a plain `docker run`.* Avoids installing the Compose plugin,
  but repeats the compose file's settings in a second place that can drift.
- *Copy a prepared lab folder from the Mac.* It would move private keys between
  machines, which the spec forbids.

## Units

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | `template.yaml`, the `pyyaml` development dependency, and an offline test of the template's rules | the test passes; it fails when a second inbound rule, a wider role, an unencrypted disk or a secret-looking parameter is added (each tried and recorded) | **done** |
| 2 | `host-setup.sh` | a rehearsal in a local `amazonlinux:2023` container proves the parts that need no AWS: installs, users, folders and their modes, key creation as the right users, policy files. `shellcheck` if installed. What the rehearsal cannot prove is listed in the record | **done** |
| 3 | `deploy/aws/README.md` with the procedure | documentation check passes; the blocks that need no AWS are pasted into an interactive shell | **done** |
| 4 | Concept page with a diagram of what moves and what stays; Known limitations; capability map | documentation check passes; the diagram is looked at as GitHub renders it | **done** |
| 5 | Push the branch so the host can clone the commit; the owner runs `aws cloudformation validate-template` | the command reports the template valid | **done** |
| 6 | Live run, owner at the AWS commands: create, verify the host's identity, tunnels, health checks, the MCP run, the separation checks on the host, delete, the nothing-left check | each acceptance criterion of the spec, with its command and output in the record | **done** |
| 7 | Independent verification of the template, the script and the record; findings answered; roadmap row to `shipped`; pull request | verifier's findings answered; every CI line read | **done** |

## Risks

- **The script will not be right the first time.** A local container has no
  `systemd`, no instance metadata and no CloudFormation, so service start-up, the
  metadata rule and the success signal are first exercised on AWS. Expect one or
  two failed creations, each a few cents and about ten minutes. A failed creation
  rolls back by itself. Early signal: the stack's events, and the host's set-up log
  read over SSH. To make that possible, a parameter can keep a failed host alive
  for inspection.
- **The Amazon Linux image or a pinned download changes.** The image is "current"
  by design; the pinned downloads are checksum-checked and fail loudly.
- **4 GiB may still be tight** for Keycloak plus five Python services. Early
  signal: Keycloak slow to become ready. Fallback: `t3.large`, about 4 cents an hour
  more.
- **The owner's address changes** during the run. The README covers updating the
  parameter.
- **Model access.** The role needs the exact model the account can call; the 0.2.0
  run needed a change of model. This matters only for the next task, but the
  parameter is set now.
- **Cost.** If anything is left running, the 3-hour power-off bounds compute. The
  last step of the run is the nothing-left check.
