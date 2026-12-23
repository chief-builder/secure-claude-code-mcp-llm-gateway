# Transcript: The whole lab in one picture

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/the-whole-lab/), word for word. It describes release 0.19.0.

Every other video shows one part of this lab. This one shows all of it: every part, where it runs, and who holds which secret.

There are three places. The laptop, where the person works. The server side, which is one Mac in the local lab, or one host on AWS. And outside the lab: two services that the lab does not run.

On the laptop are four parts. A browser, where the person signs in. Claude Code. The credential broker, which holds the tokens. And, as an option, a signing helper, which keeps the signing key in the laptop's hardware.

On the server side are four services. Keycloak checks the password. The authorization server issues the tokens. The model gateway stands in front of the model. The MCP gateway stands in front of the tools. Behind them are a mock model and a mock tool server, so the lab runs with no outside service at all.

Outside are Amazon Bedrock, with a real model, and GitHub's tool server. Both are optional. They are the only connections the lab makes to the outside.

Now follow the lines. First, the sign-in. The person signs in at Keycloak, in the browser. The broker receives an ID token, and exchanges it at the authorization server for two tokens: one for each gateway.

Next, a model request. Claude Code sends it to the broker, with nothing but a session secret. The broker adds the model token and a fresh proof, and sends it on to the model gateway. The gateway checks both, and calls the model. For Bedrock, it uses AWS credentials that only the gateway's side holds.

A tool call takes the same path on the other side. From Claude Code, to the broker, to the MCP gateway, and on to a tool server, with a secret that only that gateway holds.

So, who holds what? Claude Code holds a session secret, which works at this broker only. The broker holds the two tokens, for five minutes each. The signing helper holds the private key. The model gateway holds the AWS credentials. The MCP gateway holds the tool servers' secrets, and the policy that says who may use which tool.

Three things follow. A token alone is not enough: every request needs a fresh proof from the key. Each token works at one gateway only. And a secret for something downstream stays at its gateway.

That is the whole lab. Every other video zooms in on one part of this picture.
