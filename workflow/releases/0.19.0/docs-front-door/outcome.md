# Outcome: docs-front-door

Status: done on 2026-12-20. The root README, the documentation index and the
quickstart's last two sections. No code, test or command changed.

The task, from the roadmap: the README says who it is for and where to start,
loses what repeats the index, and holds each limitation to one line; the index is
split into Run, Understand, Watch and Evidence, with a reading order and links
to the MCP, AWS and Windows guides; the quickstart's last section points onward.
Finding D4 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

**`README.md`** (22 KB to under 20 KB)

- Two new paragraphs straight after the opening: who it is for, and where to
  start (the video, the whole-lab picture, the quickstart, the index). The first
  link to the quickstart was 146 lines down.
- The warning box no longer spends two lines on the optional GitHub tokens; the
  paragraph about GitHub's tool server says it.
- "Documentation" is four lines that point to the index, where it listed 20
  pages a second time.
- "Tests" says how to run them, that a passing run can include skipped tests,
  and what CI does. The table of skip counts is gone: each component's README
  has its own count, and so has `workflow/PROJECT.md`.
- "Known limitations" has one line for each of the 27, as the project's rule
  asks; they ran to three and four sentences. Nothing was dropped from
  `docs/limitations.md`, which keeps the detail.
- "How this was built" no longer carries the tools' version strings.

**`docs/README.md`**

- Four parts: Run, Understand, Watch, Evidence. "Understand" is in a reading
  order in five groups.
- A "New here?" line with four pages to read first.
- New rows for guides that live beside the code and were not reachable from the
  index: the MCP guide, a typed session, the AWS guide and the Windows page.
- The three-minute video is now listed; it was only on the README.
- Every row the old index had is in the new one: the script that rebuilt it
  stops if one is left over.

**`docs/quickstart.md`**

- "Where to go next" points to a typed session, the whole-lab picture, other
  addresses, AWS and Windows.
- "If something goes wrong" links the list of what the broker says when it stops.

## Decided on the owner's behalf

- **The README keeps its own diagram**, with the link to the whole-lab picture
  above it. The front page's diagram shows what each part checks; the new
  picture shows where each part runs. Both earn their place.
- **The limitations stay in their order.** Grouping them by importance is the
  next task, `limitations-by-importance`.
- **The threat-model section stays as it is** until `threat-model-page`.

## Checks

- `uv run python tools/check_docs.py`: 0 problems. `uv run ruff check`: passed.
- The README's list still has 27 limitations, as `docs/limitations.md` has.
- The statements the shortened Tests section makes were compared with the CI
  workflow's jobs and the two verification pages.
- The three pages were looked at as GitHub draws them, on the pushed branch.
- No test suite needed running and no verifier pass was made: wording only.
