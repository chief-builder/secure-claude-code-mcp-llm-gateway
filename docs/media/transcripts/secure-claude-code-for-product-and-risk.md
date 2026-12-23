# Transcript: For product and risk managers

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/for-product-and-risk-managers/), word for word. It describes release 0.19.0.

Your developers want AI coding assistants. Your risk register asks a fair question: what credentials end up on their laptops, and what happens when one is stolen?

In a typical setup, the answer is uncomfortable. A reusable credential sits on the laptop: a cloud key, or an access token. Anyone who copies it can use it, from anywhere, and it looks like the developer did it.

This project is a working lab that shows a different design. It asks one question: can Claude Code reach company models and tools, so that cloud keys never leave the server, and a stolen token is useless on its own?

It puts four controls in place. First, cloud keys stay on the server, and never reach a laptop. Second, access tokens expire in five minutes. Third, each token is tied to a signing key that can be locked in the laptop's hardware, so a copied token fails on its own. Fourth, each person sees only the tools they are allowed to use.

Now look at each one as a risk manager would. First, a cloud key leaked from a laptop. Before, possible. Now, there is no cloud key there to leak. Second, how long a token lasts. Before, until someone replaces it. Now, five minutes. Third, a stolen token. Before, full access. Now, refused. Fourth, a person asking for a tool that is not theirs. Before, allowed. Now, the tool is hidden from them.

What makes it useful for governance is the evidence. Every component has an approved design, automated tests, and a verification record. That record separates what the AI assistant ran, what a human ran, and what is still pending. And the threat model names the test behind each defence, and lists what the design does not defend against.

So the residual risk is on the table, in the same order. First, a compromised server is out of scope. Second, a person who is disabled at the identity provider keeps a running session for up to five minutes. Third, malicious code running as the developer can still act as the developer, and one application key still sits on the laptop. Fourth, nothing inspects what a tool sends back to the model.

For planning, here is the status. Working today: sign-in, protected model calls, and real models on Amazon Bedrock choosing and calling tools. Two users, each with their own tools, including a tool server that the lab did not write. Sessions that renew themselves, for up to an hour. Mac and Windows laptops, each with the key held in hardware. And the server side, running on a hardened AWS host. Planned: identity services on a host of their own.

It is not a product you can buy or deploy. It is a reference: a way to see what good looks like, to ask sharper questions of vendors, and to decide which controls your own rollout needs.
