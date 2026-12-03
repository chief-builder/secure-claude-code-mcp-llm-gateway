# Intent: aws-single-host

Date: 2026-12-02
Playbook: feature
Release: 0.5.0 · Roadmap line: aws-single-host · Capability: Hosted identity services

**Problem.** Every service in the lab runs on the developer's Mac: Keycloak, the
authorization server, both gateways, the mock model and the mock tool server. In a
company the laptop would hold only the client pieces. A reader cannot see from the
lab that the design still works when the servers are somewhere else, and the token
signing key sits on the same machine as the program it is meant to constrain.

**Why now.** It is the next step in the roadmap's direction, and the first slice
of [decision 0001](../../../decisions/0001-one-aws-host-reached-by-tunnels-first.md).
MCP in the local lab was finished in 0.4.0, and the defects it left were fixed
earlier in this release.

**Success looks like.** With one command the owner creates a host on AWS that runs
Keycloak, the authorization server, the LLM gateway, the MCP gateway, the mock model
and the mock tool server. On the Mac only Claude Code, the broker and the signer
run. The documented MCP run then ends as it does locally, with Claude Code calling
`lab_echo` and printing its result. With one more command everything on AWS is
gone.

**Constraints.**

- No change to component code. Every address stays pinned to `127.0.0.1`; tunnels
  make those addresses valid on both machines.
- Synthetic identities and disposable keys only. Private keys are created where
  they are used and never copied between machines; nothing secret enters the
  repository.
- The owner runs every AWS command. Claude does not use the owner's AWS
  credentials.
- A spending ceiling, set in the spec, and a host that turns itself off.
- The token signing key stays a file
  ([decision 0002](../../../decisions/0002-token-signing-key-stays-a-file.md)).
