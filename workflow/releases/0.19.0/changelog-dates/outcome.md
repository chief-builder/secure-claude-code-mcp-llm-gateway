# Outcome: changelog-dates

Status: done on 2026-12-20. The changelog only. No code, test or command changed.

The task, from the roadmap: a date and a link to its tag on every release
heading of `CHANGELOG.md`, and the older releases moved to an archive file.
Finding D12 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

- **Every release heading has its date**, in the form
  `## 0.18.0 (2026-12-19) — title`, and a line under it that links the release's
  tag on GitHub. The date is the day the tag was made, read from the tags.
- **Releases 0.1.0 to 0.9.0 moved** to a new file beside the changelog,
  `CHANGELOG-archive.md`, with the same headings. `CHANGELOG.md` keeps 0.10.0 to
  0.18.0 and says where the older ones are. It went from 70 KB to 31 KB.
- The split is where the review suggested. The archive is at the repository's
  root, not under `docs/`, so that no link in the moved text had to change.

The next release's section follows the same form: the changelog's opening says
what a heading holds.

## Checks

- A script took the dates and tag lines out of the two files again, joined
  them, and compared the result with the changelog as it was: identical, so no
  release text was lost or changed.
- 18 headings were changed, one for each of the 18 tags. Four of the tag links
  were asked for (0.1.0, 0.9.0, 0.10.0, 0.18.0) and answered.
- `uv run python tools/check_docs.py`: 0 problems. `uv run ruff check`: passed.
- No verifier pass: nothing but headings and one file's place changed, and the
  comparison above covers it. No test suite was run.

Not looked at: how the two files look on GitHub.
