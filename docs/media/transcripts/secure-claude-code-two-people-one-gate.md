# Transcript: Two people, one gate

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/two-people-one-gate/), word for word. It describes release 0.19.0.

Two people. The same AI assistant. One gate, in front of every tool. And yet each of them will see something different. One is a developer. The other is an analyst. Every request their assistant makes goes through that gate.

Each of them signs in, as themselves. And each gets a pass of their own, with their own name inside it. Nobody types that name. It is written by the service that checked who they are.

Behind the gate are the tools the assistant can reach. Here there are two. One repeats a piece of text. The other adds numbers. The developer is allowed the first. The analyst is allowed both.

So when each assistant asks which tools it has, the gate gives two different answers. The developer's assistant sees one tool. It never learns that the other one exists.

Suppose it asks for the adding tool anyway. The gate refuses, in the same words it uses for a tool that does not exist.

Could the developer just claim to be the analyst? No. The gate never asks who you say you are. It reads the name inside the pass. And a pass only works with the key of the laptop it was made for.

The gate also keeps a record: which person, and which tool. Never what was asked, and never the answer.

This was run in a lab, with a real model, for both people. They are made-up people, with two small tools. The same gate can also stand in front of GitHub's own tool server, which the lab did not write. Each person's GitHub token stays at the gate, and never reaches a laptop. And the list of who may use what is a file, read when the gate starts. There are no roles or groups yet.

Two people. One gate. Each with only their own tools.
