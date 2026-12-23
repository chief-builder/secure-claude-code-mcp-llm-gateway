# Transcript: An overview

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/an-overview/), word for word. It describes release 0.19.0.

AI coding assistants like Claude Code are remarkable. But to do their job, they need access: to your company's AI models, and to its tools.

Usually, that access is a secret sitting on a developer's laptop: a cloud key, or an access token. And most of them work like cash: whoever holds one can spend it. One bad download, one stolen file, and a stranger is inside, looking exactly like you.

This project is an open, working blueprint for a safer way. It rests on three simple ideas.

One: keep the master keys off the laptop. The valuable cloud credentials live in a single guarded place, called a gateway. Your laptop never sees them, so there are no cloud keys there to steal.

Two: tie every pass to a key on your machine. After you sign in, your laptop gets a pass. But every request must also be signed by a key that can be locked inside your laptop's security chip, where it cannot be copied out. Steal the pass, and it is useless without that key.

Three: everything expires fast, and nothing works twice. Each pass lasts five minutes. Each signature is good for exactly one request. Copy a request and send it again, and it gets refused.

The same kind of guard stands in front of tools. Claude Code can see, and call, only the tools that you, personally, are allowed to use. Everything else stays invisible.

It is a learning lab, not a product. It is built on open standards, its claims are backed by tests and written evidence, and its limits are spelled out, including what has not been verified yet. If you are building or reviewing AI access for your team, it shows how the pieces fit, in code you can actually run.
