# Glossary

Terms used across this project, in plain language. Each entry says what the term
means here and links to the standard that defines it.

## Identity and sign-in

### Identity provider

The service that knows who the user is and signs them in. In
the lab this is Keycloak. It issues ID tokens; it never sees inference requests.

### OpenID Connect (OIDC)

A sign-in protocol built on OAuth 2.0. The user signs in
through a browser, and the application receives a signed ID token describing them.
[OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html)

### ID token

A signed statement from the identity provider that a particular user
signed in, for a particular application, at a particular time. Here it is the input
to token exchange. It is accepted once for each kind of token the lab issues: once
for a model token and once for an MCP token.

### PKCE (Proof Key for Code Exchange)

A protection for browser sign-in. The
application sends a hash of a random secret when sign-in starts and the secret itself
when it finishes, so an intercepted authorization code is useless on its own.
[RFC 7636](https://www.rfc-editor.org/rfc/rfc7636.html)

### Keycloak

The open-source identity provider the lab runs in Docker. It signs the synthetic user
in and issues the ID token. [Keycloak](https://www.keycloak.org/)

### Realm

Keycloak's name for one isolated set of users, clients and keys. The lab
uses a single realm called `claude-security-lab`.

## Tokens and authorization

### Authorization server (AS)

The service that decides whether to issue an access
token and signs it. In the lab it is a separate service from Keycloak, at
`https://127.0.0.1:8081`. Keycloak says who the user is; the authorization server
says what they may call.

### Issuer

The URL that identifies whoever signed a token. A verifier accepts a
token only if its `iss` claim names the issuer it trusts and the signature checks
against that issuer's published keys.

### Access token

A short-lived signed credential that authorizes calls to one
service. Here it is a JWT naming the gateway as its audience, valid for at most five
minutes. [RFC 9068](https://www.rfc-editor.org/rfc/rfc9068.html)

### Refresh token

A credential a client keeps to get new tokens without the person signing in
again. Here Keycloak issues one at sign-in, tied to the session's DPoP key and
replaced at each use. The broker keeps it in memory during an interactive
session and uses it to get the next ID token.
[RFC 6749, section 1.5](https://www.rfc-editor.org/rfc/rfc6749.html#section-1.5)

### JWT (JSON Web Token)

A compact signed JSON document made of a header, a set of
claims and a signature. [RFC 7519](https://www.rfc-editor.org/rfc/rfc7519.html)

### Claim

One named field inside a token, such as `iss` (issuer), `aud` (audience),
`sub` (subject), `exp` (expiry) or `scope`.

### Audience

The service a token is meant for. A service must reject a token whose
audience is somebody else.

### Scope

What a token permits. The lab has two scopes: `llm:invoke` for model calls and
`mcp:invoke` for the MCP gateway. A token carries one of them.

### JWKS (JSON Web Key Set)

The public keys a service publishes so others can check
its signatures. [RFC 7517](https://www.rfc-editor.org/rfc/rfc7517.html)

### Token exchange

Trading one token for another with a different audience or
purpose. Here the broker trades the Keycloak ID token for a gateway access token, so
the gateway never has to trust Keycloak directly.
[RFC 8693](https://www.rfc-editor.org/rfc/rfc8693.html)

### Subject token

The token handed in during token exchange — here, the ID token.

### Client assertion (`private_key_jwt`)

How the exchange client proves its own
identity to the authorization server: it signs a short-lived JWT with its private
key instead of sending a shared password.
[RFC 7523](https://www.rfc-editor.org/rfc/rfc7523.html), as updated by
[RFC 10070](https://www.rfc-editor.org/rfc/rfc10070.html): the assertion names the
authorization server's issuer as its only audience, and the lab's clients mark it
with the type `client-authentication+jwt`, as the RFC recommends.

### Bearer token

A token that works for whoever holds it. If it is stolen, the
thief can use it. DPoP exists to remove that property.

## Sender-constrained tokens

### Sender-constrained token

A token that only works together with proof that the
caller holds a particular private key. Stealing the token alone is not enough.

### DPoP (Demonstrating Proof of Possession)

The mechanism used here to
sender-constrain tokens. The client holds a key pair, the access token records that
key's thumbprint, and every request carries a freshly signed proof.
[RFC 9449](https://www.rfc-editor.org/rfc/rfc9449.html)

### DPoP proof

A small JWT, signed by the client's DPoP key and sent in the `DPoP`
header, that names the HTTP method and URL of this one request, when it was made and
a unique identifier. Where the server asks for one it also carries the server's
nonce, and when it accompanies an access token, a hash of that token.

### Key thumbprint (`jkt`)

A hash of a public key, used as its short identity. The
access token carries it in the `cnf.jkt` claim; the gateway checks that the proof was
signed by the key with that thumbprint.
[RFC 7638](https://www.rfc-editor.org/rfc/rfc7638.html)

### Nonce

A short-lived value the server hands to the client, which the client must
include in its next proof. It shows the proof was made recently and for this server.
The first request without one is answered with a challenge and retried.

### Replay protection

Refusing a credential that has been used before. The
authorization server records used client assertions, subject tokens and proofs, and
each gateway records used proofs, each in a small SQLite database until they expire.
[The replay stores](concepts/replay-stores.md) shows what each one holds.

## The lab's own parts

### Model gateway

The service in front of the model. It checks the access token, the DPoP
proof, the nonce and replay state, then forwards the request. It is the only place
that holds AWS credentials. Elsewhere such a service is often called an LLM
gateway, which is where the project's name comes from; these pages say model
gateway, and "the gateways" for this one and the MCP gateway together.

### Credential broker

A local process that signs in, exchanges tokens, holds the
gateway tokens (one for the model, and one for the MCP gateway in MCP mode) and the
DPoP key, and launches Claude Code. Claude Code talks only to the
broker, on loopback, with a random secret that is valid for one session. With `--secure-signer` the key
is in the Mac's Secure Enclave or the Windows laptop's TPM, and the broker holds only the means to ask for a proof.

### Session secret

A random value the broker makes for one session and hands to Claude Code, which
sends it with every request to the broker. It is the only credential Claude Code
holds. It is good at the broker's loopback address alone and only while that
broker runs; no gateway accepts it.

### Fixed prompt and interactive session

The two ways the broker runs Claude Code. By default it gives Claude Code one
prompt written in the broker's code, waits up to five minutes for the answer and
ends. With `--interactive` a person types, for up to an hour.
[How a typed session works](concepts/interactive-session.md)

### Exchange client

The one client the authorization server accepts token exchanges from: the
broker. It proves who it is with a client assertion signed by an RSA key, the
exchange client's key, which is a file on the laptop.

### Model token and MCP token

The two access tokens the authorization server issues in exchange for a
sign-in, each for one gateway and no other: the model token for the model
gateway (scope `llm:invoke`), the MCP token for the MCP gateway (scope
`mcp:invoke`). Each lasts five minutes and is bound to the DPoP key. The broker
holds them; Claude Code never sees either.
[Which token is used where](concepts/tokens-and-modes.md)

### Secure Enclave

Hardware in Apple devices that can create a private key and sign
with it without ever revealing the key to software. The lab can keep the DPoP key
there. [Apple documentation](https://support.apple.com/guide/security/secure-enclave-sec59b0b31ff/web)

### Trusted Platform Module (TPM)

A chip, or a protected part of the processor, in a Windows laptop that can
create a private key and sign with it without revealing the key to software. On
Windows the lab can keep the DPoP key there, as it keeps it in the Secure
Enclave on a Mac.
[Microsoft documentation](https://learn.microsoft.com/windows/security/hardware-security/tpm/trusted-platform-module-overview)

### Signing helper

A small program that keeps the DPoP key in hardware and signs a proof when the
broker asks: one written in Swift for the Mac's Secure Enclave, one in C# for a
Windows laptop's TPM. The broker uses one when started with `--secure-signer`.
[How the broker talks to it](concepts/signing-helper.md).
[Its README](../components/broker/native/README.md)

### Mock LLM

A stand-in for a model that speaks the Anthropic Messages API and
answers `MOCK_OK`, or, when offered the lab's `lab_echo` tool, asks for it once, then for
GitHub's `get_file_contents` if that is offered too, and reports the results. It lets the whole security path be tested without calling a
real model.

### MCP (Model Context Protocol)

The protocol Claude Code uses to ask a server which tools it has and to run one.
The lab uses revision 2026-07-28, which keeps no sessions: every request stands
alone. [MCP specification](https://modelcontextprotocol.io/specification/2026-07-28)

### Tool

Something an MCP server can do when asked, such as look something up or perform a
calculation. The model decides when to call one; Claude Code sends the call.

### Tool server

A program that offers tools over MCP. The lab has its own mock, and the MCP
gateway can add GitHub's, which runs on the internet.

### MCP gateway

The service between a caller and the tool servers: the lab's mock and, when the
tool policy names it, GitHub's. It accepts only a DPoP-bound MCP token, applies
the tool policy, and forwards allowed calls with a credential it holds for that
server.
[How it works](concepts/mcp-gateway.md)

### MCP mode (of the broker)

The broker started with `--mcp-gateway-ca`. Besides relaying model calls it then
acts as Claude Code's MCP server on loopback and relays MCP requests to the MCP
gateway with a DPoP-bound token.
[The whole path](concepts/claude-code-to-tool-server.md)

### Tool policy

A file the MCP gateway reads at startup. It says which tool server owns each
tool, and lists, for each user, the tools they may see and call. A tool not listed for a user is hidden from them and refused as
unknown.

### Mock MCP server

A stand-in tool server with two harmless tools, `lab_echo` and `lab_add`, built with
the official MCP software kit. It is what the MCP gateway sits in front of, alone or beside GitHub's server.

### Anthropic Messages API

The HTTP API Claude Code uses to talk to a model. The
gateway accepts this format and, for Bedrock, translates it.

### Bedrock Converse

The AWS API the gateway calls for real inference. The adapter
converts Messages requests to Converse and the replies back again.

### Bedrock route

The one entry of the file the model gateway reads when it is started with the
Bedrock backend. It ties the model name a request may ask for to a Region, a
Bedrock model, the AWS resources that may be called, the most output tokens, and
whether tool calls are carried. A request for any other name is refused.
[The gateway's README](../components/gateway/README.md)

### Stop sequence

A piece of text a request can name so that the model stops writing as soon as it
produces it. The reply then says that a stop sequence ended it.

### Instance role

Temporary AWS credentials given to a virtual machine by AWS
itself. The gateway host uses one, so no long-lived AWS key exists on the
host or reaches the gateway.

### Permissions boundary

An AWS policy attached to a role as a ceiling: the role can do only what both the
ceiling and its own policy allow. The lab's AWS user may create a role only under
one, so it cannot grant itself more. See
[the AWS procedure](../deploy/aws/lab-user.md).

### Wait condition

A place in an AWS CloudFormation stack that waits for a message from a machine
and keeps what the message says. Sending needs no AWS credentials, only a long
web address the stack makes for it. The lab's identity host uses one to hand
its two public pieces to the stack, which gives them to the gateway host. See
[the two roles](../deploy/aws/README.md#the-two-roles-of-the-set-up-script).

### Loopback

The address `127.0.0.1`, reachable only from the same machine. Every
lab service listens there and nowhere else.

### SSH tunnel

An encrypted SSH connection that carries a port on one machine to a port on
another. With the servers on AWS, the laptop's loopback ports are carried to the
two hosts', so the broker uses the same addresses as in the local lab. A second
tunnel, between the hosts, carries the gateways' fetch of the public keys.
[The lab on AWS](concepts/servers-on-aws.md)

### Addresses file

A file, named with `--addresses` when a program starts, that gives the six
service addresses other values than the lab's own. Every program of one lab is
started with the same file. [How](other-addresses.md)

### Lab CA

A throwaway certificate authority created per service so the lab can use
real HTTPS. Its certificates last seven days.
