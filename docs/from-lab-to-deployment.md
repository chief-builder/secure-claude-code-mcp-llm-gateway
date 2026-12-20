# From this lab to a real deployment

The lab shows a design on one Mac with two synthetic users. An organization that
wants the same protection for hundreds or thousands of people keeps the design
and replaces most of the parts. This page says which is which.

It is advice, not a tested procedure. Everything said here about the lab is
true of its code today; nothing said about a larger deployment was built or run
in this project. The lab is not production-ready, and its
[known limitations](limitations.md) are where a real design starts.

## What to keep: five rules

These are the lab's ideas, and each rests on a published standard, so none
depends on the lab's own code.
[The whole lab in one picture](concepts/the-whole-lab.md) shows them together.

| Rule | How the lab does it | Why it is worth keeping |
|---|---|---|
| The coding tool holds nothing worth stealing | Claude Code gets one [session secret](glossary.md#session-secret), good only at a broker on the same machine | Whatever the tool reads, runs or is tricked into doing, there is no token or cloud credential in its reach |
| A token is short and tied to a key | Tokens of five minutes, bound to a [DPoP](glossary.md#dpop-demonstrating-proof-of-possession) key, with a fresh proof on every request | A copied token is useless without the key, and soon useless anyway |
| One token for each destination | [Token exchange](glossary.md#token-exchange) issues one token for the model gateway and another for the MCP gateway | A token taken at one service cannot be used at another |
| A secret for something downstream stays at its gateway | Only the model gateway's side holds AWS credentials; only the MCP gateway holds a tool server's secret | No laptop ever holds a credential for the model provider or for a tool |
| Each person's tools are decided in one place, and written down | The MCP gateway applies a rule for each user and tool, and logs who called which tool | One place to change a rule, and one record to audit |

## What to replace

Each line of this table is something the lab does the simple way so that it runs
on one machine in an afternoon.

| In the lab | In a real deployment | Why |
|---|---|---|
| Keycloak with two users and one password | The organization's own identity provider, with its groups and multi-factor sign-in | People, their groups and their leaving are already managed there |
| The lab's own small authorization server | The identity provider's token exchange where it has one, or a hardened service with its signing key in a key management service | In the lab the signing key is a file on a disk |
| The exchange client's key as a file on the laptop | A credential for each device, issued and withdrawn by device management, or the exchange moved to a service off the laptop | Today whoever can read that file can ask for tokens as the broker does, with their own sign-in. It is the lab's first listed limitation |
| A tool policy file read when the gateway starts | Rules taken from directory groups, changed without a restart | Hundreds of people change teams every month |
| One gateway process on loopback, one Bedrock request at a time for everyone | Several instances behind a load balancer, a shared store for used proofs and nonces, and a limit for each person | The lab's record of used proofs is a local file, and one person can keep its Bedrock adapter busy |
| A GitHub token for each user in a folder | A secrets manager, or each person's own consent to each tool server | Tokens made by hand do not scale and are hard to withdraw |
| Logs on the terminal each service runs in | Central collection, alerts and a retention rule | The lab's logs stay on the machine each service runs on, and nothing collects them |
| Certificates that last seven days, one authority for each service | The organization's own certificate authority | Laptops must trust the gateways without copying files |
| No server asks the laptop for a certificate | Mutual TLS, or another proof of the device, at the gateways | The lab proves the person and the key, not the machine |

## Reaching every laptop

The lab builds its signing helper from source on the machine that uses it and
starts the broker from a terminal. Neither suits a thousand people.

- **Package and sign the laptop side.** The broker and the signing helper as one
  signed installer, pushed by device management. The lab's helper is an unsigned
  local build.
- **Make the hardware key the rule.** The lab can keep the DPoP key in the Mac's
  Secure Enclave or a Windows laptop's TPM, but no server can tell whether a key
  is held in hardware. A deployment that requires it needs the device to prove
  it, which the lab does not do.
- **Decide what the person may do in the tool.** The broker turns the model's
  built-in tools off, yet a person can still run a shell command (`!`) or attach
  a file (`@`). An organization sets Claude Code's managed settings for what it
  wants, and does not rely on the broker for it.
- **Enforce on the servers what matters.** A person who runs a changed broker is
  still held by every server to their own tools, to five-minute tokens tied to
  one key, and to the hour. Everything else is the broker's doing alone
  ([which rules](concepts/broker-failure-map.md#what-stands-behind-the-broker)).
  Before a roll-out, each rule the organization cares about is moved to a
  server or accepted as the laptop's.
- **Roll out in rings.** A pilot team, then by department, with the gateways'
  record of who called what as the measure.

## What the lab does not answer

- **Load and availability.** Nothing here was measured under load, and no part
  runs as more than one instance.
- **How fast a person is cut off.** A person disabled at the identity provider
  keeps a running session for up to five minutes, and a sign-in is good for an
  hour. Both numbers are choices to make again.
- **An unlocked laptop in the wrong hands.** Another program running as the
  person can use the session while it lasts.
- **Spending, and what may be sent to a model.** The lab has no budget for a
  person or a team, and applies no rule to what a prompt says.
- **More than text and tool calls.** Images, thinking and prompt caching are not
  carried to Bedrock.

## A reasonable order of work

1. Run the lab as it is ([quickstart](quickstart.md)), and then with the servers
   on their own host ([on AWS](../deploy/aws/README.md)), to see the design work.
2. Put the organization's identity provider in Keycloak's place, with two real
   test accounts.
3. Move the token signing key and the exchange client's authority off files.
4. Make the gateways a service: several instances, a shared store, central logs.
5. Take the tool rules from directory groups.
6. Package the laptop side, require the hardware key, and pilot with one team.

Each step can be checked the way the lab checks itself: by breaking the rule on
purpose and seeing a test fail ([how](concepts/property-tests.md)).
