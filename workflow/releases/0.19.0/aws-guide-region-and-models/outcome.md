# Outcome: aws-guide-region-and-models

Status: done on 2026-12-19. The AWS guide, its Windows page and the test that
reads the guide changed. No script under `deploy/aws` and no component changed.
Nothing here was run on AWS.

The task, from the roadmap: the AWS guide assumed Region `us-east-1` without
saying so; it had no step for changing which models a running host may call; and
the Windows page lacked the command for a real model and the power-off. Finding D2
of [the review of the documentation](../docs-and-videos-review/report.md).

## The fault, shown by reading

No host was made to show it. Two places build the same name, and they disagreed:

- `deploy/aws/use-bedrock.sh` writes the gateway's route with the inference
  profile of **the host's own Region**, read from the host's identity document:
  `arn:aws:bedrock:{region}:{account}:inference-profile/{model_id}`.
- The guide's step 2 wrote the role's permission with a fixed Region:
  `arn:aws:bedrock:us-east-1:…:inference-profile/…`. `template.yaml` puts that
  list into the role's policy as it is.

For a host in `us-west-2` the gateway asks for the `us-west-2` profile and the
role allows the `us-east-1` one, so AWS refuses every request. The verifier read
the same files and agrees. That AWS does refuse is reasoning; it was not tried.

## What changed

- **Step 2 builds the permission from the Region in force**: the variable
  `AWS_REGION`, then `AWS_DEFAULT_REGION`, then the profile's Region, which is
  the order the AWS CLI itself uses. It prints the Region. The block that writes
  the parameters now refuses a list of models without a Region or an account.
- **"Before you start"** says where the Region comes from, that every run whose
  record names its Region was in `us-east-1`, and that the example model's
  inference profile exists only in Regions in the United States.
- **A new section, "Change which models the host may call"** (the backlog line
  `aws-change-models-step`, taken in here): name the models, write the change
  with every other value kept, give it to the stack, run the switch again. The
  example is Claude Sonnet 4.6, which ran on 2026-12-19.
- **The Windows page** says the host turns itself off after 3 hours, and gives
  the broker's command for a real model, as run on 2026-12-13.
- **"When each part was last run"** lists what was never run: a host outside
  `us-east-1`, and the change of models in the form the page gives.
- **Tests** (`tools/tests/test_deploy_template.py`, 85 to 88): the test of the
  changed-address command picks that block by its content, since it is no longer
  the first on the page; three new tests run or read the new blocks.

## Checks

- `cd tools && uv run python -m pytest -q`: 188 passed.
- `uv run ruff check`: passed. `uv run python tools/check_docs.py`: 0 problems.
- The changed shell blocks were pasted into an interactive zsh with a stand-in
  for the `aws` command: with `AWS_REGION=us-west-2` over a profile at
  `us-east-1` they built `us-west-2` names; with no Region they printed
  `NONE SET` and the next block refused and wrote no file.
- Each new test was shown able to fail. With the guide changed in these ways one
  test failed, and passed again with the guide restored: `us-east-1` written
  back into `model_arns`; the refusal removed from the parameters block; either
  block no longer removing an earlier file; a parameter left out of the models
  block. The first form of the refusal test did not fail, because the block
  stopped for a missing file instead; it now gives the block every file.

## Not shown

- **Nothing was run on AWS.** The two `aws` lines of the new section, a host in
  another Region, and the Windows command are for the next live run. The change
  of models was made twice on 2026-12-19, by the lab's AWS user, but with the
  values on the command line; the page reads them from a file so that commas in
  the list need no escaping.
- **The host rehearsal was not run on this Mac.** No script it rehearses
  changed; CI runs it on the pull request.
- **How long the stack update takes**: no record has it, so the page gives no time.

## Decided on the owner's behalf

- **Build the Region, not only state it.** The roadmap line allowed either.
- **The Windows page's `HOST-ADDRESS` placeholder stays.** The review names it;
  the roadmap line does not, and a change there cannot be tried without the
  Windows laptop. It is on the backlog as `windows-page-host-address`.
- **No verifier of the wording alone**: the pass covered the whole diff.

## The verifier's findings

It confirmed the fault, the parameters the new block names, that the lab's AWS
user may make the update, that only the role's policy changes, and the Windows
command. Its problems, and the answers:

1. **A Region set in a variable was ignored**: `aws configure get region` reads
   the profile only, while every other command obeys `AWS_REGION` first, so the
   fault remained for such a reader, silently; and with no Region at all step 2
   went on. Corrected: the variables are read first, and the parameters block
   refuses.
2. **A refused update still waited, or printed "Models changed"**, and a
   refused block left an earlier file to be sent. Corrected: the three commands
   are chained, and each block removes its earlier file first.
3. **Three statements the records do not back**: "every live run was in
   `us-east-1`" (four records name no Region), "about a minute", and the new
   section given as if it had been run. Corrected: the first is narrowed, the
   second removed, the third listed under what was never run.
4. **The check accepted an empty account.** Corrected. It still accepts a
   placeholder word inside an otherwise well-formed name: accepted risk, since
   AWS then refuses the model and the gateway's log says so.
5. **The tests did not notice `us-east-1` written back.** A test now reads both
   lines. The `update-stack` command for the models is still not read by a test:
   its content is one file name.
6. **No record and no roadmap row yet**: this file, and the row.

It could not check without AWS: the CLI's reading of the JSON file, the waiter,
and that `us.` profiles exist only in United States Regions.
