# Outcome: limitations-by-importance

Status: done on 2026-12-20. `docs/limitations.md` and the README's list of known
limitations. No code, test or command changed, and no item's words changed.

The task, from the roadmap: the limitations grouped, security first, where they
were in the order they were found; the same groups in the README. Finding D5 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

Both lists keep "lab use only" first and put the other 26 in five groups, in the
same order in both files:

| Group | Items |
|---|---|
| Who can get a key or a token | 9 |
| What a server or a host is trusted with | 5 |
| What the lab does not do | 8 |
| On Windows | 3 |
| What was and was not checked | 1, followed by the four checks still open |

Within a group the heaviest item is first. "One AWS host holds everything" was
20th and now opens its group; the detail about stop sequences was 13th and is
now well down "What the lab does not do".

The groups are headings in `docs/limitations.md` and bold lines in the README.

## Decided on the owner's behalf

- **The group names.** The review suggested five; these are the same five in
  plainer words.
- **The Windows TPM key is under "On Windows"**, not under keys and tokens, so
  that a reader with a Windows laptop finds all three Windows items together.
- **The last group has one item.** It sits straight above the four open checks,
  which are the rest of that subject.

## Checks

- A script moved the items; it stops unless it finds 27 in each file and every
  one is placed once. Comparing each file's sorted lines before and after shows
  only the new headings and one new sentence.
- `uv run python tools/check_docs.py`: 0 problems.
- No test suite needed running and no verifier pass was made: wording only.
