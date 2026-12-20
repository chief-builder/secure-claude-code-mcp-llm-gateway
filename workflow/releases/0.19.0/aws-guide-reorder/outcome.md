# Outcome: aws-guide-reorder

Status: done on 2026-12-20. The AWS guide's pages, links to them, one comment in
`template.yaml` and the test that reads the guide changed. No command changed:
all 44 code blocks are the same, byte for byte. Nothing was run on AWS.

The task, from the roadmap: the AWS guide in the order it is used, with the lab's
AWS user, Bedrock, the second machine and the maintainer's section on pages of
their own. Finding D2 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

- **`deploy/aws/README.md`** holds the opening, "Before you start", steps 1 to 6
  in a row, "If creation fails", the list of last runs, and what the lab
  protects. It went from 952 lines to 524. Step 6, delete everything, used
  to come after two optional sections.
- **Four pages of their own**, each saying at its top where it fits:
  `lab-user.md` (before step 1), `second-mac.md` (its first two parts before
  step 2), `bedrock.md` (between steps 5 and 6; with tool calls and changing the
  models) and `maintaining.md` (changing the host scripts).
- **The opening box** gained "One sitting for each host", and a table of the
  optional pages says what each needs done early. Step 5 points to the Bedrock
  page before step 6 deletes the host; the Bedrock page ends by sending the
  reader back to delete it.
- **Links** in 8 other pages point at the new pages. The changelog's two links
  were repointed too; its words are history and stay.
- **The test** `tools/tests/test_deploy_template.py` reads the five pages as one
  text, so a block is found by its content whichever page it is on.

## Whoever runs blocks from the guide

A block is found by its text, never by its place or its page. Each of the three
texts the tests look for occurs once on `README.md` and once on `bedrock.md`.

## Checks

- A script compared the old page with the five new ones: 44 code blocks before,
  44 after, identical; every other line is either unchanged or listed above.
- `cd tools && uv run python -m pytest -q`: 188 passed. `uv run ruff check`:
  passed. `uv run python tools/check_docs.py`: 0 problems.
- Not run: the host rehearsal on this Mac (CI runs it on the pull request; the
  one change to a file it reads is a comment), and anything on AWS.

## The verifier's findings

It compared old and new itself, read each page as a newcomer, and followed every
link. It confirmed that nothing was lost, no link is broken and the tests still
guard their blocks. Its problems, and the answers:

1. **The Bedrock page never sent the reader back to delete the host**, which
   used to follow on the same page. Corrected: it ends with that pointer.
2. **Five sentences still spoke of "this page" or "here"** for something that
   moved, among them a comment in `template.yaml` and a link's text in
   `docs/demo.md`. Corrected.
3. **"Cannot be started again" was stronger than the guide's own evidence**: AWS
   can start a stopped host; what holds is that the lab's AWS user may not, and
   that Keycloak would not come back, which was never tried. Corrected in the
   new note and on the Windows page, and "three hours" is now counted from the
   host's first start.
4. **No record, roadmap row or changelog entry yet**: this file and the row. The
   changelog is written when the release is cut.

## Decided on the owner's behalf

- **The Windows page stays one page.** It is the second machine's own guide and
  already in order of use.
- **"If creation fails" stays on the main page**: it is needed in the middle of
  step 2, by the same reader.
