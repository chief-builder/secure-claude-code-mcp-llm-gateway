# Outcome: deck-refresh

Status: done; waiting for the owner's word to merge the pull request.

## What was asked

The slide deck, `docs/media/secure-claude-code-deck.pdf`, is a record of one run
of the demo on 2026-12-08. Since then two things it says stopped being true: the
signing helper signs for four addresses, not three, and an interactive session is
renewed for up to one hour instead of ending after five minutes. The roadmap line
said to bring it up to date "when the next demo is recorded".

## What was decided

No new demo was recorded. On 2026-12-11 the owner chose, of three options, to
correct the wording and keep the screenshots of 8 December; the other two were a
dated note beside the deck's links only, and waiting for a new recording.

## Where the deck's source is

The PDF is exported from the owner's Slides artifact on claude.ai, "Secure Claude
Code: one sign-in, no secrets on the laptop". The source is not in the
repository, and only the owner can open it. The wording was edited there, and the
owner exported the PDF.

## What changed

- Slide 8, the Secure Enclave: the helper signs for four addresses: Keycloak's
  token endpoint, the authorization server and the two gateways.
- Slide 14, the session's end: the title "Five minutes, then it is over" is now
  "A session ends by itself". The text says a token still lasts five minutes, the
  broker gets the next ones with no new sign-in for one hour at most, and the
  screenshot is from 8 December, when nothing was renewed. The speaker note,
  which is not in the PDF, says the same.
- Slide 15, the limits: "five-minute session", twice, is now a session of one
  hour at most.
- `docs/README.md`: the deck's line says the screenshots are from that day and
  the wording was brought up to date on 2026-12-11.

Left as they are, because they are still true: "five-minute gateway tokens" on
slide 3, the title of slide 5, the last line of slide 7, and on slide 9 the line
the broker printed that day.

## How it was checked

- All sixteen pages of the new PDF were read. The three slides carry the new
  wording; the other thirteen say what they said before.
- The local folder names blurred in the screenshots on 2026-12-09 are still
  blurred, on slides 5, 8, 9, 12 and 14.
- The file's properties hold a title and no author; a search of the file for the
  owner's name, e-mail address and home folder found nothing.
- The export draws the two tables (slides 7 and 13) with a shaded heading row
  where the earlier file had a ruled one. The words are the same.
- The docs check passes. No code changed, so no suite was run and there was no
  verifier pass: wording-only changes are exempt.

## Not done

The three narrated videos under `docs/media` tell the same run and were not
watched for the same two statements. Filed in the backlog as
`videos-after-renewal`.

## A slip while closing

The first commit of the final step went out without this page: deleting the
notes file emptied the folder, the page could not be written, the docs check
reported the broken link, and the command carried on to commit and open the pull
request. The next commit added the page. The same mistake is already a pitfall in
`workflow/PROJECT.md` (never chain a check and a commit in one command).
