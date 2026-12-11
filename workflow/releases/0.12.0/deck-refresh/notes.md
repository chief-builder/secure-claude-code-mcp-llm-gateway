# Notes: deck-refresh

Next action: the owner exports the deck from the Slides artifact as a PDF. Then
read all sixteen pages, check the two blurred details are still blurred, put the
file at `docs/media/secure-claude-code-deck.pdf`, set the roadmap row to
`shipped`, write `outcome.md` and open the pull request.

## What was decided

On 2026-12-11 the owner chose to correct the wording and keep the screenshots of
the run on 2026-12-08. No new recording and no AWS host.

## Where the deck's source is

The PDF in the repository is printed from the owner's Slides artifact, "Secure
Claude Code: one sign-in, no secrets on the laptop", on claude.ai. Its source is
not in the repository. Only the owner can open it.

## What was changed in the artifact, on 2026-12-11

- Slide 8 (the Secure Enclave): the helper signs for four addresses, not three:
  Keycloak's token endpoint, the authorization server and the two gateways.
- Slide 14 (the session's end): the title was "Five minutes, then it is over" and
  is now "A session ends by itself". The text says a token still lasts five
  minutes, the broker gets the next ones for one hour at most, and the screenshot
  is from 8 December, when nothing was renewed. The speaker note says the same.
- Slide 15 (the limits): "five-minute session" twice became a session of one
  hour at most.

Left as they are, because they are still true: "five-minute gateway tokens" on
slide 3, the title of slide 5, the last line of slide 7, and on slide 9 the line
the broker printed that day.

## Not done

The three narrated videos under `docs/media` tell the same run and were not
looked at for the same two statements.
