# Release record: 0.14.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-13

**Scope.** The one task the release was planned with on 2026-12-12,
`windows-broker-software-key`, shipped (pull request 111). Nothing slipped. The
owner asked for the release on 2026-12-13, after that merge.

**Verification.** On 2026-12-13, on `main` at `2842f6e`, the merge of pull
request 111. Continuous integration passed on that pull request (sixteen lines)
and on the merge commit (eight jobs, the two Windows ones among them). The
release branch adds this record, the changelog and the version number, and
changes no code.

Since 0.13.0 the code outside tests changed in five files, all for Windows:
`components/broker/broker.py`, `components/oauth-as/lab_exchange.py`, and the new
`components/broker/broker_windows.py`, `components/oauth-as/windows_private.py`
and `components/broker/manual_broker_check.py`.

- Offline, locally (Python 3.14.7), on the tree that was merged: mock model 27
  passed; mock tool server 33; sign-in 143 passed and 23 skipped (need Keycloak);
  authorization server 275 passed and 16 skipped (Windows only); gateway 660;
  broker 291 passed and 31 skipped (22 need the hardware signer, 9 Windows only);
  tools 185. Lint, `shellcheck` and the documentation check pass.
- The three offline checks with the installed Claude Code 2.1.337 printed
  `MOCK_OK`, `MOCK_TOOL_OK` and `BEDROCK_TOOL_OK`; each ended with exit code 0.
- Both lists of deliberate mistakes: the property tests' 262 of 262 caught (nine
  more than in 0.13.0), the model checking list 47 of 47.
- On `main` at `2842f6e`: every model, in the pinned Docker image, 73 checks, 73
  as expected. The broker's suite with the Secure Enclave helper built by
  `native/build_signer.py`: 313 passed, 9 skipped (Windows only), the 22 hardware
  tests against the real Secure Enclave.
- On Windows, in continuous integration (Python 3.12 and 3.14): the broker's
  suite 252 passed and 69 skipped, each skip named; the tests of private files 24
  passed; 14 of 14 deliberate mistakes in the Windows-only code caught.
- On the owner's Windows 11 laptop, as an ordinary user: the broker's suite 249
  passed and 70 skipped; the tests of private files 21 passed and 3 skipped; the
  offline check of the broker with the installed Claude Code 2.1.341 in its three
  modes; by hand, three bad client key folders refused and `--secure-signer`
  refused.
- Live, on 2026-12-12 and 13: the laptop joined to an AWS host that the Mac
  created, by the Windows page alone, with the mock model. Sign-in, token
  exchange, a tool list and call as the second user, a typed session still
  answering after three renewals, a closed tab leaving nothing behind, and the
  host's logs. The stack was deleted and nothing was left. In full:
  [the task's live run](windows-broker-software-key/live-run.md).
- The task had an independent verifier pass, answered in
  [its outcome page](windows-broker-software-key/outcome.md). None was made for the
  release branch: it changes no code.
- Not verified for this release: the live Keycloak suite (23 tests; nothing under
  `components/oauth-lab` changed but one count in a test, and the live run signed
  in and renewed against the host's Keycloak); a Mac as the laptop in a live run
  (the Mac only created the host and read its logs); a fixed prompt with
  `--text-only` against a host from Windows; real Bedrock; a sign-out or shutdown
  during a Windows session; Windows 10, Windows on ARM, `cmd.exe`, PowerShell 7,
  a user folder with a space; the two checks deferred from 0.2.0.

**Upgrade path.** From 0.13.0, read from the difference between the two
versions and from the suites, not exercised in a lab made under 0.13.0.

- The Secure Enclave helper's source, the dependencies (`pyproject.toml` and
  `uv.lock` apart from the version), `docs/quickstart.md`,
  `components/gateway/README-mcp.md`, the AWS template and host script, and all
  of `components/gateway`, `components/mock-llm` and `components/mock-mcp` are
  the same in `v0.13.0` and `2842f6e`. No rebuild, no new install, no changed
  command on a Mac.
- On a Mac and on Linux the broker and the key set-up do what they did: the
  verifier read that side of the change and found the Unix check of the client
  key moved, not altered, and the variables given to Claude Code unchanged; every
  Mac suite passes, the hardware tests among them, and Linux with Python 3.12 is
  the `test (3.12)` job.
- Nothing a lab folder holds changed its form.
- There is no earlier Windows version to upgrade from.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem returns to `v0.13.0` with
`git checkout v0.13.0` and `uv sync --locked`; the helper and the lab folder
need nothing. This direction was not exercised. The signal would be a Mac or
Linux run that behaves differently from 0.13.0 for a reason the changelog does
not give, a Windows key or session file found readable by another user, a
Claude Code process left running after the broker on Windows, or a secret or a
local detail found in the tagged history. For a defect, the normal course is a
fix and a new release.

**Ship.** The owner approved the ship on 2026-12-13. The release pull request
(112) was merged after its sixteen checks passed; its head was `b76c64e`. The
merge commit `c3a8d88` on `main` was tagged `v0.14.0` after continuous
integration passed on it (all eight jobs), and the GitHub release was published
with the 0.14.0 changelog section, its links pointed at the tag. Nothing is
deployed.

**Hygiene pass, after the ship.** The roadmap's one row for this release reads
shipped. The six accepted decisions were listed; the one this release's area
touches, 0006 on Windows laptops, still describes what was built (native
Windows, the software key first, against the AWS host). The capability map
carries the Windows broker as shipped and the Trusted Platform Module helper as
planned. Six pitfalls were added to `workflow/PROJECT.md` in the task's pull
request, all met in this release; none was dropped. The backlog gained one line,
`windows-broker-loose-ends`; this pass dropped none. The task's working notes
became its outcome page. The two branches of this release are deleted. The
Windows job's two check lines are required to merge since 2026-12-13, set by the
owner.

Not done by this pass: the roadmap still shows 0.14.0 as the current release.
Choosing the next release's tasks is release planning; `windows-tpm-helper` is
the line the direction points at.

## Next action

None. The release is shipped. Next is planning the release after it.
