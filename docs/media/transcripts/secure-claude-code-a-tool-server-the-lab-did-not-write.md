# Transcript: A tool server the lab did not write

The narration of [`secure-claude-code-a-tool-server-the-lab-did-not-write.mp4`](../secure-claude-code-a-tool-server-the-lab-did-not-write.mp4), word for word. It describes release 0.19.0.

So far, the lab's tools came from a server the lab wrote. This video adds one it did not write: GitHub's tool server, on the internet. The coding tool still sees one address, and one list of tools.

Every secret for a tool server stays at the gateway. The laptop holds none of them. The gateway keeps one GitHub token for each person. Each token can read public repositories, and nothing else.

A policy file says which server each tool comes from. Two tools come from the lab's mock server. Three come from GitHub's. The gateway checks that file when it starts. If a tool is listed under both servers, or under neither, the gateway does not start. The same if a person has no GitHub token. And the two server addresses are written in the code. A policy file cannot add a third.

When the coding tool asks for its tools, the gateway asks both servers at the same time. GitHub's server offers twenty-nine tools. The gateway keeps only the ones the policy gives to that server, and to this person. The other twenty-six are dropped.

A tool counts only when it comes from the server the policy names for it. If GitHub's server offered a tool with the name of a lab tool, it would be dropped. An outside server cannot put a tool on the list by naming it.

For a call, the person's rule comes first. Then the gateway looks up which server the tool comes from, and sends the call there, with this person's own GitHub token. A tool the person may not use is refused, and nothing is sent anywhere.

How does the gateway pick the right GitHub token? The person signs in by name. The authorization server turns that into a lab identity, and signs it into the token. The gateway keeps each GitHub token under that identity. Nothing in the request can choose it. In the lab, that is a file for each person, made by hand. For thousands of people, it would be each person's own consent at GitHub, kept in a secrets manager.

What goes to GitHub is the GitHub token, the tool's name, and its arguments. What does not go is the lab's token, the proof, and the person's name. But a model wrote those arguments, and they can hold words from the prompt.

GitHub's server answers as a stream of events. The gateway accepts exactly one event, holding one complete result. A progress message, a second event, or a request for the person's input is refused.

If both servers answer, the person gets one list. If GitHub does not answer, the person still gets the lab's tools, and the failure is logged. If neither answers, the request fails. And if one person's GitHub token is refused, only that person loses GitHub's tools.

Three limits. The gateway checks the shape of a reply, not its words, so text that anyone on GitHub wrote goes to the model as it is. The gateway cannot check how narrow a token is. That is up to whoever makes it. And these are the only real secrets the lab holds. One gateway, two servers, and a secret for each stays in one place.
