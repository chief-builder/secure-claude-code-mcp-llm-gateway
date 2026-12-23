# Transcript: Watch it run

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/watch-it-run/), word for word. It describes release 0.19.0.

This is a recorded run, from early December. Claude Code on a Mac, working with a real model on Amazon Bedrock, while holding no cloud key, and no gateway token. Here is what happened, screen by screen.

It starts in a browser. A small program on the Mac, the broker, opens the sign-in page. The person types a password there, and nowhere else. Not into the broker. Not into Claude Code.

In the broker's log, two lines matter. Login succeeded. Exchange verified. That one sign-in has been traded for two tokens, one for each gateway. Each lasts five minutes, and each is tied to a key that the broker holds.

In another session of the same run, that key was made inside the Mac's Secure Enclave. There it can sign, but it cannot be copied out.

Then Claude Code starts. It looks ordinary. But it talks only to the broker, on this Mac, with a throwaway secret that means nothing anywhere else. And its built-in tools are switched off.

The person asks a question, and a real model answers: Claude Haiku 4.5, on Bedrock. On the right, the broker's log shows every request going out, signed, and coming back. It holds event names and request numbers. Never the question, and never the answer.

Now, tools. The first person asks for some text to be echoed with a tool, and it is. Then: add two and three with a tool. The model says it has no tool for adding. For this person, that tool was never on the list.

A second person signs in. Same Mac, same services, same request. This time the model calls the adding tool, and answers five. The token says who is asking. The rules at the gateway say what they may use.

Afterwards, the gateway's own record has one line for each tool call: which person, and which tool. Not what was asked, and not what came back.

And a stolen token? That was tested as well. One valid token, presented five ways. With a proof signed by the right key: accepted. As a plain bearer token, with no proof, with a proof from another key, and replayed unchanged: refused, every time.

In this run, five minutes after sign-in, the token expired, and the broker ended the session. Nothing renewed in the background. That has changed since. The broker now renews the tokens while the person works, and one sign-in lasts up to an hour.

It is a lab, with made-up identities, and one short-lived host. But everything you just saw was run, and recorded. The script is in the repository, so you can run it yourself.
