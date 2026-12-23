# Transcript: For architects

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/for-architects/), word for word. It describes release 0.19.0.

Claude Code needs credentials to reach models and tools. The usual answer is a bearer token, or a cloud key, on the developer's laptop. A bearer token works for whoever holds it, so the gateway cannot tell the owner from a thief.

This reference implementation composes a set of open standards into one working path, from browser sign-in to Amazon Bedrock. Two properties fall out. A stolen access token cannot be replayed. And AWS credentials never reach the laptop.

It starts with OpenID Connect and PKCE, against Keycloak. A local broker then trades the ID token at a separate authorization server, using token exchange. It authenticates with a signed client assertion, and attaches a DPoP proof from a fresh session key. The result is an access token for one audience, valid for five minutes, carrying that key's thumbprint. In an interactive session, the broker renews it before it runs out, for up to one hour.

Claude Code never holds any of this. The broker starts Claude Code and gives it two things: an address that only this laptop can reach, and a random secret that stops working when the session ends. Claude Code sends every request to that address, where the broker is listening. The gateway token and the signing key stay inside the broker.

Every request to the gateway carries the token and a fresh proof. The proof covers the method, the address, the time, a unique identifier, a server nonce, and a hash of the token. The gateway verifies the token, matches the proof to the key the token names, and records the proof so it cannot be used twice. A DPoP-bound token sent as a bearer token is refused, so there is no downgrade.

Key custody is the other half. The session key can live in the Apple Secure Enclave, or in a Windows laptop's TPM, where it can sign, but cannot be exported. And only the gateway host holds AWS credentials: temporary instance role credentials, used to call Bedrock.

The same pattern guards tools. One sign-in yields a second token, with its own audience and scope, issued only in DPoP mode. The MCP gateway applies a per-user tool policy, and calls each tool server with a credential that only the gateway holds. The lab has two tool servers behind that gateway: its own, and GitHub's. For GitHub's, the gateway holds a separate GitHub token for each user. A hidden tool is answered exactly as if it did not exist.

So what would a thief need? The access token alone is refused. The token plus a captured proof is refused too: a proof is single use. The token and a software session key do work, for up to five minutes, or for up to an hour if the session's refresh token is copied from the same memory. A key held in hardware closes that last route: it cannot be copied off the machine.

The limits are stated just as plainly. Code running as the same user can still drive the broker. A compromised gateway or identity provider is out of scope. The exchange client's key still sits on the laptop. And while a session is renewed, a refresh token sits in the broker's memory, for up to an hour. This is a lab with synthetic identities, not a product.

What you get is running code, tests you can read, a threat model, and a record of what was actually verified. Enough to judge what carries over to your own environment.
