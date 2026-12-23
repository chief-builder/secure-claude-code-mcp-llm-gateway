# Transcript: Does it still work with today's Claude Code?

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/todays-claude-code/), word for word. It describes release 0.19.0.

The lab's code changes only when someone changes it. Claude Code is different. It updates itself, often several times a week. So the lab can break without anyone touching it.

The broker starts Claude Code, and depends on five things about it. The options it is started with. The variables it is given. The form of its model requests. The form of its tool requests. And the record of the session that Claude Code prints: the tools it found, and its reply. None of these is promised to stay the same.

So a job tries the newest Claude Code against the broker. It runs every day, on every push, or when a person starts it. It installs the newest release, and writes down the version. It needs no account, and no secret: the model is the lab's mock.

It runs three checks, each with the real Claude Code and a fixed prompt. One with text only. One with tools, from both tool servers. And one with tools through the Bedrock adapter.

If all three pass, the run is green: this version works with the broker, for what the checks try. If one fails, the run is red, and the step that failed says which path broke.

A check that cannot fail tells you nothing. So the broker was broken on purpose, twice. Once with a misspelt option. Once by looking for the wrong name in that record. Both times, the two tool checks failed, and the text check passed. So one check would not be enough. The text check alone would have missed both.

The job is not required for a merge, on purpose. A new release could turn it red on a change that has nothing to do with Claude Code. So when it is red, the first question is: is the main branch red too? If yes, a new release broke something. If no, this change did.

A green run does not cover everything. Not a session a person types in. Not Windows. Not an option that Claude Code quietly ignores. Not Claude Code's own traffic to the internet. And not a real model.

One more limit. GitHub sometimes skips a scheduled run. When that happens, nothing fails, and nothing warns you. The only sign is the date of the last run. Claude Code changes every week. So the lab checks it every day.
