# Release record: 0.15.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-13

**Scope.** The one task the release was planned with on 2026-12-13,
`windows-tpm-helper`, shipped (pull request 116). Nothing slipped. Five videos
were brought up to date as well (pull request 117; no code). The owner asked for
the release on 2026-12-13, after both merges.

**Verification.** On 2026-12-13. The code is the same at `139966d` (the merge of
pull request 116) and at `5003806` (the merge of pull request 117, which changes
five videos and four lengths in `docs/README.md`). Continuous integration passed
on both pull requests (sixteen lines each). The release branch adds this record,
the changelog and the version number, corrects one status line in the task's
outcome page, and changes no code.

Since 0.14.0 the code outside tests changed in four files:
`components/broker/broker.py` (the refusal of `--secure-signer` on Windows is
removed), `components/broker/hardware_signer.py` (the helper's client, which
reads on a thread on Windows), `components/broker/native/build_signer.py`
(builds either helper) and the new `components/broker/native/TpmSigner.cs`.

- Offline, locally (Python 3.14.7), on `main` at `139966d`: mock model 27
  passed; mock tool server 33; sign-in 143 passed and 23 skipped (need
  Keycloak); authorization server 275 passed and 16 skipped (Windows only);
  gateway 660; broker 293 passed and 64 skipped (49 need a hardware signer, 15
  Windows only); tools 185. Lint and `shellcheck` pass. The documentation check
  passes at `5003806`.
- The three offline checks with the installed Claude Code 2.1.337, at
  `139966d`: the first printed `Offline Claude Code adapter check passed`, the
  others `MOCK_TOOL_OK` and `BEDROCK_TOOL_OK`.
- The property tests' list of deliberate mistakes, whole, at `139966d`: 261 of
  261 caught. It has one entry fewer than in 0.14.0: the entry that weakened the
  refusal of `--secure-signer` on Windows went with that refusal.
- The broker's suite with the Secure Enclave helper built afresh by
  `native/build_signer.py`, at `139966d`: 334 passed, 23 skipped (Windows
  only); 41 hardware tests against the real Secure Enclave, 19 of them new.
- On Linux with Python 3.12, in a container, at `143332f` (the task's code; one
  test and documents changed after it): the broker's suite 293 passed, 64
  skipped.
- On Windows, in continuous integration (Python 3.12 and 3.14), on pull request
  117: both jobs passed. As counted in the task's run at `143332f`: the broker's
  suite 286 passed and 71 skipped, each skip named; the tests of private files
  24 passed; the helper's tests against the variant with the software key store
  48 passed and 1 skipped (the secret); 17 of 17 deliberate mistakes in the
  Windows-only code and 15 of 15 in the helper caught.
- On the owner's Windows 11 laptop with a TPM 2.0, as an ordinary user, at
  `a797337` with the test fix of `02a1cf2`: the helper's 49 hardware tests
  passed; the broker's suite 330 passed and 27 skipped; 16 of 16 deliberate
  mistakes in the helper caught, the one about the key's secret among them,
  which only a TPM can show. In full:
  [the laptop check](windows-tpm-helper/laptop-check.md).
- Live, on 2026-12-13: the laptop joined to an AWS host that the Mac created,
  every broker run with `--secure-signer`. A fixed prompt with tools, a fixed
  prompt with `--text-only`, a typed session renewed twice and ended by locking
  the screen, the host's logs, and then the host's gateway switched to Amazon
  Bedrock, where Claude Haiku 4.5 called a tool through both gateways. The stack
  was deleted and nothing was left. In full:
  [the task's live run](windows-tpm-helper/live-run.md).
- The task had an independent verifier pass: seven findings, six fixed and one
  filed as an accepted risk, answered in
  [its outcome page](windows-tpm-helper/outcome.md). None was made for the
  videos or for the release branch: neither changes code. The videos were
  reviewed by their on-screen text; the spoken narration was not checked.
- Not verified for this release: the models (TLA+) and their list of deliberate
  mistakes (no file a model describes changed since 0.14.0); the live Keycloak
  suite (23 tests; nothing under `components/oauth-lab` changed, and the live
  run signed in and renewed against the host's Keycloak); a Mac as the laptop
  in a live run; a sign-out or shutdown during a Windows session; a Windows
  laptop without a TPM; Windows 10, Windows on ARM, `cmd.exe`, PowerShell 7, a
  user folder with a space; the two checks deferred from 0.2.0.

**Upgrade path.** From 0.14.0, read from the difference between the two
versions and from the suites, not exercised in a lab made under 0.14.0.

- The Secure Enclave helper's source, the dependencies (`pyproject.toml` and
  `uv.lock` apart from the version), `docs/quickstart.md`, the AWS template,
  host script and Mac guide, and all of `components/gateway`,
  `components/oauth-as`, `components/oauth-lab`, `components/mock-llm` and
  `components/mock-mcp` are the same in `v0.14.0` and `139966d`. No rebuild, no
  new install, no changed command on a Mac.
- On a Mac the helper's client waits on the helper's pipe as before; the thread
  is used only on Windows. Every Mac suite passes, the hardware tests among
  them, with a helper built from the unchanged source.
- On Windows a laptop set up under 0.14.0 keeps working with the software key
  and the same commands. The one change in behaviour is that `--secure-signer`
  is accepted; using it needs the helper built once, with one command.
- Nothing a lab folder holds changed its form.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem returns to `v0.14.0` with
`git checkout v0.14.0` and `uv sync --locked`; the lab folder needs nothing, and
on Windows the broker is run without `--secure-signer`. This direction was not
exercised. The signal would be a Mac or Linux run that behaves differently from
0.14.0 for a reason the changelog does not give, a key found left in a Windows
user's key store after its helper ended, a signature made while the screen was
locked, or a secret or a local detail found in the tagged history. For a defect,
the normal course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-13. The release pull request
(118) was merged after its sixteen checks passed; its head was `047750d`. The
merge commit `45cc8ec` on `main` was tagged `v0.15.0` after continuous
integration passed on it (all eight jobs), and the GitHub release was published
with the 0.15.0 changelog section, its links pointed at the tag. Nothing is
deployed.

**Hygiene pass, after the ship.** The roadmap's one row for this release reads
shipped. The six accepted decisions were listed; the one this release's area
touches, 0006 on Windows laptops, still describes what was built: the software
key first, then the helper for the Trusted Platform Module as its own task. The
capability map carries both Windows lines as shipped. `workflow/PROJECT.md` was
brought up to date in the task's pull request (the helper in the architecture,
the test counts, and the pitfalls met in this release); this pass added and
dropped nothing there. The backlog gained two lines in the task,
`signer-write-without-limit` (an accepted risk) and
`console-keys-after-ended-session`, and `windows-broker-loose-ends` lost the one
item the live run did; this pass dropped none. The task's folder had no working
notes left: its record is the outcome page, whose status line the release pull
request corrected. The branches of the task, the videos and the release are
deleted.

Not done by this pass: the roadmap still shows 0.15.0 as the current release.
Choosing the next release's tasks is release planning. With both build tasks of
decision 0006 done, the tentative line is splitting identity and the gateway
onto separate hosts.

## Next action

None. The release is shipped. Next is planning the release after it.
