# Spec: aws-single-host

Consumes: [intent.md](intent.md)
Status: **superseded in part** (2026-12-03). Release 0.6.0 replaced the one SSH key
with a tunnel-only key and an optional administrator's key, changed how the
certificates are fetched, and narrowed the AWS user's permissions. Release 0.7.0
added an optional second Mac, with a second allowed address and its own keys, and
removed two services from the host. The current
procedure is `deploy/aws/README.md`. Approved 2026-12-02.

## Decisions already made

Chosen by the owner on 2026-12-02:

| Question | Choice | Why |
|---|---|---|
| Template tool | AWS CloudFormation, one YAML file | Nothing to install; AWS keeps the record of what exists, so deleting the stack removes all of it |
| Tunnels | SSH | Proven in the 0.2.0 Bedrock run; the instance's AWS role stays Bedrock-only |
| MCP on the host | Yes: the MCP gateway and the mock tool server run there too | The Mac then holds only Claude Code, the broker and the signer |
| Who runs AWS commands | The owner | Nothing is created or billed without the owner typing it |

Proposed here, for approval with this spec:

| Question | Proposal | Why |
|---|---|---|
| Instance | `t3.medium` (4 GiB), Amazon Linux 2023, in `us-east-1`, default network | Keycloak alone wants about 1 GiB; the 0.2.0 host (`t3.small`, 2 GiB) ran only the gateway |
| Lifetime | The host powers itself off 3 hours after it starts | A forgotten host stops billing for compute |
| Spending ceiling | $5 for the whole task, as in 0.2.0 | Expected cost is well under $1: about $0.05 an hour for the host, disk and address, plus a few Bedrock calls |
| Backend | The mock model for the main proof, then Bedrock for the stop-sequence check | The first costs nothing per request; the second is the next task and shares the session |
| How the code reaches the host | The host clones the public repository at the exact commit being proven | No archive to build or copy; the commit is recorded |

## Behavior

**What exists when it is done.**

```mermaid
flowchart LR
    subgraph MAC["Developer Mac"]
        CC["Claude Code"]
        B["Broker<br/><i>holds: tokens, DPoP key,<br/>its client key</i>"]
        T["SSH tunnels<br/>8080, 8081, 8082, 8083"]
    end
    subgraph AWS["One AWS host · every service on its loopback"]
        KC["Keycloak · 8080"]
        AS["Authorization server · 8081<br/><i>holds: token signing key</i>"]
        LG["LLM gateway · 8082<br/><i>the only user allowed<br/>the AWS role</i>"]
        MG["MCP gateway · 8083"]
        M["Mock model · 8765"]
        TS["Mock tool server · 8767"]
    end
    BR["Amazon Bedrock"]
    CC --> B --> T
    T ==>|"one SSH connection,<br/>port 22 from the owner's address only"| AWS
    LG --> M
    LG -.->|"second run only"| BR
    MG --> TS
```

1. **A template.** One CloudFormation file under `deploy/aws/` creates: the host;
   a security group that admits SSH from one address, given as a parameter, and
   nothing else; an AWS role for the host that allows calling one Bedrock model and
   nothing else; and the role's instance profile. Every resource is tagged with the
   project name. The host's disk is encrypted and deleted with the host.
2. **A host that sets itself up.** On first start the host installs what it needs,
   clones the repository at the commit named in a parameter, creates all server
   keys, certificates and policy files itself, and starts the six services, each on
   the host's loopback. Nobody copies a private key to it.
3. **A short Mac-side procedure,** documented as shell blocks in a new page:
   - create the stack, and wait for it;
   - check the host's SSH identity against what AWS reports before trusting it;
   - create the broker's client key on the Mac and send only its public half to the
     host;
   - fetch the four public certificate-authority files from the host;
   - open the tunnels with one `ssh` command;
   - run the health checks and then the broker, with the same commands as the local
     lab, pointed at the fetched files;
   - delete the stack, and check that nothing is left.
4. **The same result as locally.** The broker's MCP run ends with `MCP tools:
   mcp__lab__lab_echo` and `MOCK_TOOL_OK`, exit code 0.

**Separation on the host.** Decision 0001 accepts that one host holds the signing
key, the identity provider and the AWS role, on two conditions, which become:

- Each service runs as its own operating-system user, and each user's keys and
  files are readable by that user alone.
- Only the LLM gateway's user can obtain the AWS role's credentials. Every other
  user on the host, Keycloak's container included, is blocked from the address that
  hands them out.

**What stays on the Mac.** Claude Code, the broker, the DPoP key (software or
Secure Enclave) and the broker's client key. No server runs there; ports 8080 to
8083 on the Mac are the tunnel's.

**Failure cases that matter.**

- The owner's public address changes mid-session: SSH stops working. The page says
  how to update the one parameter.
- A tunnel drops: the broker's requests fail closed with the errors the lab already
  has. Reopen the tunnel.
- The stack fails to create: CloudFormation rolls back what it made. The page says
  how to read why.
- The host is forgotten: it powers off after 3 hours. A stopped host still costs a
  few cents a day for its disk until the stack is deleted; the page says so.

## Scope

- `deploy/aws/`: the template, the host's set-up script, and a README with the
  procedure as checked shell blocks.
- An offline test that the template parses and holds to the rules above (one
  inbound rule, on port 22; the role allows only the two Bedrock invoke actions on
  one model; the disk is encrypted; nothing listens beyond loopback in the set-up
  script).
- A diagram and a short section under `docs/concepts/` on what moves to AWS and
  what stays. The root README's Known limitations gain the shared-host weakness
  that decisions 0001 and 0002 describe. The capability map and roadmap are
  updated.
- A live run by the owner, recorded in the task folder.

## Non-goals

- Any change to component code, addresses or ports.
- Two hosts, real host names, public endpoints, or a deployment that stays up.
- A second user or a second Mac (the tentative next release).
- Moving the signing key into AWS KMS (decision 0002).
- Systems Manager, a private subnet, a NAT gateway or a new VPC: the default
  network and one public address are used, as in 0.2.0.
- Automatic patching, monitoring or log collection on the host. It lives for hours.
- A budget alarm created by the template. The 0.2.0 budget alert stays as it is.
- Claude running AWS commands.

## Other requirements

- **Security.** No inbound port but 22, and that from one address. No password
  sign-in to the host. The SSH key is made for the session and deleted after it.
  The host's identity is checked before first use. Nothing secret is written to
  the template, to its parameters, to the host's start-up log or to the repository.
- **Cost.** Under $5 in total. The page states the expected hourly cost and how to
  see what is still running.
- **Reproducibility.** The procedure is proven by pasting its blocks into an
  interactive shell, as the project's other documented commands are.

## Acceptance criteria

- [ ] The template passes `aws cloudformation validate-template` (run by the
      owner) and the offline test of its rules.
- [ ] Creating the stack with the documented command ends in `CREATE_COMPLETE`, and
      the host reports that its six services are up.
- [ ] From the Mac, through the tunnels, the health checks from the quickstart and
      from the MCP README pass unchanged.
- [ ] The broker's MCP run on the Mac, with no server running on the Mac, ends with
      `MOCK_TOOL_OK` and exit code 0. The MCP gateway's log on the host shows
      `tool_called` for the synthetic user.
- [ ] On the host: each service is listening on `127.0.0.1` only; each runs as its
      own user; a user other than the gateway's cannot fetch the role's
      credentials, and the gateway's user can. Shown by commands in the record.
- [ ] From outside, only port 22 answers, and only from the owner's address.
- [ ] The token signing key and the other server keys were created on the host and
      never left it; the broker's client key was created on the Mac and never left
      it. Shown by the procedure itself and stated in the record.
- [ ] Deleting the stack ends in `DELETE_COMPLETE`, and a documented check shows no
      instance, volume, security group, role or key pair with the project tag
      remains.
- [ ] The offline suites, the linter and the documentation check pass; no
      component file under `components/` changed.
- [ ] The record states what was spent, as far as AWS shows it on the day.

## Open questions

None for the owner. To settle in the plan, as engineering detail: how the host
reports that set-up finished; how the certificate-authority files are fetched
(`scp` with the session key); whether Keycloak runs in Docker on the host as it
does locally (expected: yes, the same compose file).
