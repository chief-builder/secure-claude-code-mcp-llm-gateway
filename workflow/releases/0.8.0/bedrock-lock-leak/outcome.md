# Outcome: bedrock-lock-leak

Release: 0.8.0 · Roadmap line: `bedrock-lock-leak` · A bug fix · Written 2026-12-06

## The bug

Finding TF-1 of [`verify-tlaplus`](../verify-tlaplus/outcome.md).
`handle_async_request` in `components/gateway/bedrock.py` takes the
one-at-a-time lock and then starts a worker thread, and only the worker freed
the lock. If the thread could not start, which Python reports with
`RuntimeError` when the process is out of threads, nothing freed it: the
request ended in a 500 and every later Bedrock request got a 429 until the
gateway was restarted.

## The fix

When starting the thread raises `RuntimeError`, the handler frees the lock,
writes `bedrock event=worker_not_started` and answers 503. The gateway already
passes an adapter's 503 on as `bedrock_rejected`, so the caller gets the usual
503 with a request ID, and the next request runs.

One object the worker needs is now made before the lock is taken, so that
nothing but the start itself stands between taking the lock and the worker.

No change to token validation, DPoP, replay protection, key handling or the
broker's local boundary.

## How it was shown

- The test that was marked as expected to fail is an ordinary test:
  the refused request gets a 503, the log line is written, the lock is free, and
  the next three requests get 200. The second test, which showed the three
  429s, is gone with the behavior it showed.
- With the release removed (`O-BEDROCK-2a` in the model checking mutant list)
  the test fails: 5 mutants, 5 caught.
- The model has the new protection as a switch, `FreeOnStartFailure`. The main
  configuration now lets a start fail and holds every rule, at 21,147 states.
  With the switch off, "the lock is free when everything has ended" breaks, as
  before the fix. `check.py Bedrock`: 13 checks, 13 as expected.

## The independent verifier

Verdict: "holds with caveats". Through the gateway, streamed or not, the caller
gets a 503 with the usual body and headers and one audit line with the event
name and request ID only; the next request succeeds. After a start that
succeeded the worker always frees the lock, and nothing frees it twice.

| Finding | Answer |
| --- | --- |
| The lock still leaks if the start fails with something other than `RuntimeError`. The realistic case is `MemoryError`; a failed allocation one line earlier was another | The earlier allocation now happens before the lock is taken. `MemoryError` is accepted and said in the model's header: a process that cannot allocate a thread's few objects has larger problems, and catching every error would free the lock in cases where the thread did start |
| Nothing in the log said why the 503 happened; before the fix a traceback did | Fixed: the adapter writes `bedrock event=worker_not_started`, and the test checks it. The page on failed requests now says where to look |
| The model frees the lock for every failed start; the code for one kind | Said in the model's header |
| The roadmap row still described two tests that are gone | Fixed with the row |
| Not confirmed, Python 3.12 only, by simulation: if the start raised after the thread had in fact started, the lock would be freed twice, and for a moment a second inference could run. It needs a failed allocation inside a window of microseconds | Noted here only |

## Checks run

Offline, on this Mac (Python 3.14.7), 2026-12-06: gateway 357 passed and 2
expected failures (finding TI-1, still open); broker 152 passed, 15 skipped and
2 expected failures; lint and the documentation check pass. The Bedrock model
ran in Docker.

Not run: Linux with Python 3.12 before the pull request, whose continuous
integration runs it; a live Bedrock call. What a request gets when the process
is out of threads is not an accepted protocol behavior.
