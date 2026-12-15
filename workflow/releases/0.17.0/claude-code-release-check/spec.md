# Spec: claude-code-release-check

Consumes: [intent.md](intent.md)
Status: **approved** — by the owner on 2026-12-14, with the three choices as drafted: daily and on every push, GitHub's own email, and the interactive session and Windows left out and filed

**What was tried first.** On 2026-12-14 a throwaway branch ran one job on
GitHub's Linux and Windows machines: install the newest Claude Code with
`npm install -g @anthropic-ai/claude-code`, then run the three checks.

- Linux: Claude Code 2.1.347 installed and all three checks passed, with no
  account and no secret, in under a minute after the project's own set-up.
- Windows: Claude Code installed, and all three checks stopped before starting
  it, with `module 'os' has no attribute 'O_NOFOLLOW'`. The checks start the
  gateway in the same process, and no server component runs on Windows.
- The same day the three checks passed on the owner's Mac with Claude Code
  2.1.337.

**Behavior.** A new workflow file, `.github/workflows/claude-code.yml`, with one
job on Linux. It installs the newest released Claude Code, prints its version,
and runs the three checks, each as its own step so that one failing does not hide
the others. The version, and which checks passed, are also written to the run's
summary page.

It runs:

- every day, on a schedule;
- on every push, so a change to what the broker asks of Claude Code is tried
  before its pull request merges;
- when started by hand from the Actions page.

When a scheduled run fails, GitHub sends its usual email to the owner. Nothing
else is sent and nothing is opened.

The job is not added to the checks that `main` requires. A Claude Code release
that breaks a check shows as a red line on open pull requests and does not stop
their merge: the pull request did not cause it.

**Scope.**

- The workflow file.
- Proof that the job can fail: on a trial branch, one option the broker passes
  to Claude Code is changed, and the job goes red. Recorded in the task's record.
- The pages that say the checks are run by hand say what is now automatic and
  what is not: `components/gateway/README.md`, `components/broker/README.md`,
  the pitfall in `workflow/PROJECT.md`, and the capability map in
  `workflow/PRODUCT.md`.
- A line in `docs/limitations.md` and the root `README.md` for what the job does
  not cover (see Non-goals).

**Non-goals.**

- An interactive session with the real Claude Code. The three checks run a fixed
  prompt; nothing automatic covers a person typing, where the broker also seeds
  Claude Code's configuration and answers its trust question. It needs a
  pretend terminal and a script of keystrokes. Filed on the backlog.
- Windows. The checks need the gateway in the same process. A check of Claude
  Code on Windows needs a different harness. Filed on the backlog.
- Pinning Claude Code to a version, or keeping a list of versions that passed.
  The run history is the list.
- Opening an issue, or any message other than GitHub's own email.
- Any change to the broker, the gateways or the three checks themselves.

**Other requirements.**

- Security: the job has read-only access to the repository and uses no secret.
  It installs and runs a program downloaded at run time, as the owner's Mac
  does; with no secret and no write access there is nothing for it to take.
- GitHub stops a scheduled workflow in a public repository after 60 days with
  no activity in the repository. The pages say so.

**Acceptance criteria.**

- [x] A run of the new workflow on the task branch installs Claude Code, prints
  its version in the log and on the summary page, and passes all three checks.
- [x] The workflow has the three triggers above. After the merge, a run started
  by hand passes; GitHub starts a workflow by hand only once its file is on `main`.
- [x] On a trial branch with one option the broker passes to Claude Code
  changed, the job fails, and the step that fails is the check that uses that
  option. The trial branch is deleted afterwards.
- [x] The required checks of `main` are unchanged: the eight they were.
- [x] `uv run python tools/check_docs.py` passes, and no page still says the
  three checks are run only by hand.
- [ ] (Not met when the task closed: the run was not yet due; the outcome says so.) After the merge, the first scheduled run on `main` is read and its result
  recorded. If it has not run by the time the task closes, the record says so.

**Open questions.** None.
