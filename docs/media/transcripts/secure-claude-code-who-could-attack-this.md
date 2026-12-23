# Transcript: Who could attack this, and what stops them

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/who-could-attack-this/), word for word. It describes release 0.19.0.

This video goes through the lab one attacker at a time. For each one: what they try, and what stops them. Then, what the lab does not stop.

Two things are protected. The model and the tools behind the gateways. And the credentials that open them: the tokens, the key they are tied to, the GitHub tokens, and the AWS credentials. Prompts and replies are not protected. That is why the lab takes test data only.

In the lab, there are three lines that no credential crosses. Between the coding tool and the broker. Between the laptop and the servers. And between the servers and the outside. Every attacker stands on one side of one of them.

First, someone who copied a token, from a log or the network. They use it alone. The gateway asks for a proof, signed by the token's key. They use it at the other gateway. Each gateway accepts only tokens made for it. They wait. A token lasts five minutes.

Second, someone who also captured a proof. They send it again. A proof is accepted only once. They use it for another address. A proof names its address, and its token. They keep it for later. A proof carries a fresh challenge from the gateway, and that expires.

Third, someone who copied a sign-in token. They exchange it for a gateway token. The exchange also needs a statement signed by the broker's own key. What remains: a person who is disabled keeps access for up to five minutes.

Fourth, the model itself. Text that a tool returns can try to steer it. It looks for a credential. The coding tool is given none. It runs a command. The built-in tools are off. It calls a tool the person may not use. The gateway refuses. What remains: the lab does not read what a tool returns.

Fifth, a signed-in person who wants another person's tools. The gateway decides from the name in the signed token, never from the request. The other person's GitHub token is out of reach for the same reason.

Sixth, a tool server that misbehaves. It offers a tool the policy does not name. That tool is dropped. It sends a reply of an unexpected form. The reply is refused. It tries to learn who the person is. Nothing that names the person is sent to it.

Seventh, someone on the network. They connect to a service. Every service listens on its own machine only. They stand in for a server. The broker checks each server's certificate. They read a log. A log never holds a token or a prompt.

Eighth, someone who copies the key to another machine. With a hardware key, they cannot. The key is made inside the chip, and cannot be exported. With a software key, a debugger can read it.

And four things the lab does not stop. Another program running as you. A broker that someone changed. An attacker who controls a server. And too many requests at once. Know what stops each attacker. And know where the protection ends.
