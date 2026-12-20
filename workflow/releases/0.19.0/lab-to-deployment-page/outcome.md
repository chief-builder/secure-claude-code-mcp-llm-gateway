# Outcome: lab-to-deployment-page

Status: done on 2026-12-20. One new page and three links to it. No code, test or
command changed.

The task: the owner asked for a page "from this lab to a real deployment", for
an organization that wants the lab's design for hundreds or thousands of
people. It was added to release 0.19.0 on the owner's word, outside the thirteen
tasks that came from the review.

## What was made

[From this lab to a real deployment](../../../../docs/from-lab-to-deployment.md):

- five rules to keep, each with how the lab does it;
- nine lab parts to replace, each with why;
- how the laptop side reaches every machine;
- what the lab does not answer;
- an order of work.

It is linked from the documentation index, from the first of the README's known
limitations, and it links to the whole-lab picture.

## What kind of page this is

It says at its top that it is advice. Every statement about the lab was compared
with the code or with the list of known limitations. Nothing it says about a
larger deployment was built or run here, and it names no product. The product
file's "Not this" list is unchanged: the lab is still not a product.

## Checks

- `uv run python tools/check_docs.py`: 0 problems.
- No test suite was run and no verifier pass was made: wording only.

## Not done

- No diagram: the page describes no new concept of the lab's, and points to the
  whole-lab picture for the design.
- This branch was cut from `lab-big-picture`, because the page links to that
  task's new page. Its pull request holds that task's commit as well until
  pull request 150 is merged.
