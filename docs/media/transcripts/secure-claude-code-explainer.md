# Transcript: The idea in three minutes

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/the-idea-in-three-minutes/), word for word. It describes release 0.19.0.

Two fourteen in the morning. The house is asleep. On the kitchen table, a laptop still glows. Earlier today, its owner used an AI assistant to write code. To do that, the assistant needed a pass: a small secret file that says, let me in.

Across town, someone else is awake. They do not want the laptop. They want the pass. Because in most companies, a pass like this works for anyone who holds it. Copy the file, and you become that developer.

Tonight, they get the file.

They take it to the gate: the one door that every request for the company's AI has to pass through. They hold up the stolen pass. The gate stays shut. This pass was made together with a key. And every time it is used, it has to be signed with that key. The key was not in the file.

So they try an old trick. Present it as the ordinary kind of pass, the kind that needs no signature. But the pass itself says it must be signed. The gate stays shut.

Then, a cleverer idea. Earlier, they recorded a real request, signature and all. Now they play it back, exactly as it was. Shut again. Each signature is good for one request, at one moment. And the gate remembers every signature it has seen. Nothing works twice.

Fine. Forget the pass. Somewhere on that laptop must be the real treasure: the master keys to the company's cloud account. They search every folder. Nothing. The master keys never left the building behind the gate. The laptop never had them.

That leaves the signing key itself. If it is kept in ordinary software, a skilled thief can dig it out. And with the key and the pass together, the gate opens. For five minutes. Then the pass expires, and it is worthless.

But on this laptop, the key is not kept in software. It lives inside a chip that was built to keep secrets. The chip will sign. It will never hand over the key. There is nothing to copy. The theft ends here.

By morning, the developer has no idea that anything happened. The gate does. It logged every refusal. But this is not a fairy tale. A thief already inside the laptop, running their own program as that developer, could ask the chip to sign for them. If the gate itself were broken into, none of this would help. And one long-lived key still sits on the laptop.

What you just watched is a real, working project. Open code, built on open standards, with tests, and a written record of what was checked, and what was not. It guards AI models, and the tools an assistant can reach, so each person can use only the tools they are allowed. It is a lab, built with made-up identities. Not a product.

For the engineers, here is the cast.
