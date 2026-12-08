# Intent: broker-interactive-session

Release: 0.10.0 (not yet planned; this is its first task) · Capability: Local
credential broker

## The problem

The owner wants to record a demo of the lab in which they start Claude Code
and hold a session themselves, with a real model on Bedrock and the lab's
tools. Today the broker starts Claude Code with one fixed prompt, with no
terminal attached, and Claude Code exits after its answer. Nobody can type.

Agreed with the owner on 2026-12-07: the demo is a recording, the model is the
real one on the AWS host, and a session of up to five minutes is enough. Token
refresh stays on the backlog.

## What a probe showed (2026-12-07, offline)

The installed Claude Code 2.1.337 was started in a terminal of its own with
the broker's environment and options, without `--print` and the prompt,
against a stand-in for the gateway that recorded every request.

1. **First-run screens.** With the empty configuration folder the broker makes,
   Claude Code shows three screens before anything else: a choice of theme,
   security notes, and "is this folder trusted", where the default answer is
   "No, exit". Written into that private folder beforehand, three settings skip
   all three: onboarding done, a theme, and trust for the working folder. This
   is the broker's own throwaway folder, not the user's Claude Code settings.
2. **It downloads its plugin list from the internet.** About 940 files arrived
   in the configuration folder, from a server that is not the broker. Setting
   `CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL=1` stops it: 4 files
   were left. Whether the fixed-prompt mode does the same was not checked.
3. **One model request for each message, two for a turn with a tool call.**
   Nothing else reached the stand-in: no second model, no request to count
   tokens, no request for a session title. All were for the model name the
   broker gave, streamed, with `max_tokens` 128.
4. **The default permission mode adds a field the Bedrock adapter refuses.**
   Interactive Claude Code starts in "auto" mode and then sends a member
   `safeguards` with every request. It holds local paths, among them the home
   folder's. The adapter refuses the request for it, with a 400. Started with
   `--permission-mode default` or `dontAsk`, the member is not sent, and the
   captured requests, with and without tools, pass the broker's rewrite and the
   adapter's request check. Someone in the session can still switch to auto
   mode with a key; requests are then refused, which is the safe direction.
5. **A tool call needs no approval on screen.** With the lab's tool server
   attached and the tools allowed as the broker allows them, a call ran and its
   result came back without a prompt.
6. **Two warnings stay on screen** at the start: that prompt caching is off,
   and that the model name `lab-claude-text` is not recognised.
7. **The session is saved to disk,** in the private configuration folder, which
   the broker deletes at the end. The option that prevents saving works only in
   the fixed-prompt mode.
8. Ending the session with Ctrl-C twice gave exit code 0.

Decided by the owner on 2026-12-07:
the limit rises to 10,000 tokens, no auto mode, the five-minute end stands.

Not probed: the real broker in the middle, a real model, the five-minute end,
and what the screen looks like when a request is refused.

## Choices for the spec

- The output limit of 128 tokens, about 90 words: keep it, or raise it for the
  route the demo uses.
- Which permission mode the broker starts Claude Code in.
- What the broker says when the five minutes end.
