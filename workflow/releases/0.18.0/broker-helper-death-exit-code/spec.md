# Say that the signing helper stopped, and end with the right exit code

Status: approved by the owner on 2026-12-16 · Release 0.18.0 · Roadmap line: `broker-helper-death-exit-code`

## The problem

With `--secure-signer`, a separate program, the signing helper, holds the key. If it
stops during a session, the session must end, and it does. But the broker then
behaves as if the person had pressed Ctrl-C: the log says `session_cancelled`, the
exit code is 130 and no line says why. On a Mac the helper stops by itself when the
screen locks, so a person who comes back to a locked Mac finds a session that ended
for no stated reason.

## What was seen

On 2026-12-16, on the owner's Mac, with the broker's real `main` and the real client
of the helper, and stand-ins for the helper, the sign-in, the servers and Claude
Code ([`probe.py`](probe.py)). Three runs of each, all alike, with a fixed prompt and
interactively:

| What was done | What the broker did |
|---|---|
| The helper was killed | `session_cancelled`, exit 130, no reason |
| The helper gave a wrong answer, so its client closed it | the same |
| The broker was told to stop (SIGTERM) | the same, which is right here |
| Ctrl-C, which a terminal sends to the helper as well | the same, after a Python traceback |

The traceback was not known before. Ctrl-C sent to the broker alone gives none.

## The cause

`supervise_signer` watches the helper and ends the run by cancelling it, which is
also how a person's stop arrives, and nothing records which of the two it was. It
also cancels a run that is already ending: after Ctrl-C that breaks off the
clearing-up, which is the traceback.

## What changes

1. **The helper stops or answers wrongly during a session.** The broker stops Claude
   Code and clears up as today, then prints one line, logs `session_failed` and exits
   with code 1, with a fixed prompt and interactively alike:

   > The broker stopped: the signing helper stopped, or gave an answer the broker
   > cannot use. It stops when the screen locks. Start the broker again for a new session.

2. **The person stops the broker.** `session_cancelled` and exit 130, as today, also
   when the helper dies of the same Ctrl-C. One stop gives no traceback. A second one,
   during the clearing-up, still can, as before (narrowed after the verifier's pass).
3. **The helper stops after Claude Code has left, or while a session that has ended is
   being cleared up.** The clearing-up goes on, and the session's own result stands.

The closing line "This session is over: the signing helper failed.", with exit code
0, goes: the line above replaces it. The other four closing lines stay.

## What does not change

- When a session ends: at once when the helper stops, and no request is signed
  afterwards. No check of a key, a token or the local boundary is touched.
- The line for a helper that fails before the session, at its start or the sign-in.
- The helpers themselves. The broker cannot tell a locked screen from another cause,
  because what the helper prints is thrown away; the line says only what is always true.

## How it is built

- The watcher looks once more, a tenth of a second after it sees the helper gone. If
  the run is already being stopped or cleared up, it does nothing. Otherwise it
  notes that the helper was the cause, and cancels.
- `run` turns a cancel with that note into an error marked for the new phrase in
  `broker_reasons.py`. If a person's stop arrives as well, the person's stop wins.
- `keep_alive` finding a failed signer ends in the same error, so it no longer
  matters which of the two notices first.

## Accepted when

- The probe's helper cases give the new line, `session_failed` and exit 1 in every
  run, and its Ctrl-C and SIGTERM cases give exit 130 and no traceback.
- Tests for each of the three behaviors fail on today's code and pass on the new.
- Deliberate mistakes are added for them and caught, and the whole main list is
  rerun, because it names `broker.py`.
- The broker's README, `docs/broker-failure-points.md` and the two diagrams in
  `docs/concepts/` that show this ending say what now happens.
- All suites pass on the Mac and on Linux with Python 3.12, the Windows job passes,
  and an independent verifier's findings are answered.
- Live, with the owner: an interactive session with the Secure Enclave key, ended by
  locking the screen. A test with a stand-in does not show this.
