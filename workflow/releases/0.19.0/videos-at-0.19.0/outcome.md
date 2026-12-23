# Outcome: videos-at-0.19.0

Status: done on 2026-12-22. Documentation only. No code, test or command changed.

The task: bring the explainer videos up to release 0.19.0 and stop keeping them
in this repository. It answers the video findings of
[the review of the documentation and the videos](../docs-and-videos-review/report.md):
V2 (what the videos said that was no longer true), V3 (subjects with no video),
V4 (the videos made up nearly all of a clone), V5 (a transcript for each),
V6 (which release a video describes) and V7 (a list of the facts they state).
The owner made the videos and this branch outside the 0.19.0 plan; this record
is written by the session that brought the branch to a pull request.

## What changed

- **The videos play on a site, not from this repository.** The seven `.mp4`
  files under `docs/media` are deleted. The Watch section of `docs/README.md`
  and the picture in the root `README.md` link to
  <https://chief-builder.github.io/explainers/secure-claude-code/>, where a
  video plays in the browser with its transcript beside it. The poster picture
  and the slides stay in `docs/media`.
- **Fourteen videos where there were seven.** The seven older ones were made
  again for 0.19.0, and seven are new: the whole lab in one picture, keys held
  in hardware, from lab to deployment, a tool server the lab did not write,
  when something goes wrong, who could attack this, and the daily check with
  the newest Claude Code.
- **A transcript for every video**, in `docs/media/transcripts/`.
- **One page of the facts the videos state**, `docs/media/video-facts.md`: every
  number, date and status, whether it is spoken or only on screen, and the page
  or file that backs it. A release checks this page when a source changes.
- The pages say that the videos describe release 0.19.0.

## Checks

All on 2026-12-22, on the branch as it is pushed.

- No commit of the branch adds or changes an `.mp4` file; the last one deletes
  the seven. No file under `docs/media` ends in `.mp4`, and no page links to
  one. The review's report still names them: it is a frozen record.
- All 15 addresses on the site that the pages link to (the section's page and
  14 videos) answered with status 200.
- `uv run python tools/check_docs.py`: 341 Markdown files, 1293 relative links,
  0 problems, with this record and its roadmap line counted. `uv run ruff check`: passed. The tools suite: 188 passed.
- Two counts of the facts page were compared with their sources: 431 deliberate
  mistakes in `mutants.toml` and 48 rules in the property tests' `rules.md`.
  Both match.
- No verifier pass: no code and no documented procedure changed. No component's
  test suite was run.

Not checked: the videos themselves were not watched, so that each transcript
matches what its video says, and that the rest of the facts page is right, rests
on the owner's work. The site is a separate repository and was not looked at
beyond its answering.

## Not done here

- The video files of earlier commits are still in this repository's history
  (about 130 MB packed), so a clone is no smaller yet. Removing them means
  rewriting pushed history, which is the owner's decision (review finding V4).
- The videos' source, the narration scripts and the site are not in this
  repository (review finding V1).
- A local branch `videos-at-0.19.0-with-video-files` holds the video files as a
  backup. It is never pushed or merged; the owner deletes it when this is merged.

## For the changelog

Release 0.19.0 was prepared in pull request 160 before this work, and its
changelog section does not mention it. The suggested line, for the 0.19.0
section if this is merged before the tag and the owner wants it there, and
otherwise for the next release:

> Docs: seven new explainer videos, a transcript for every video and a page of
> the facts they state. The videos now play on
> https://chief-builder.github.io/explainers/ and are no longer stored in this
> repository.

The videos describe 0.19.0.
