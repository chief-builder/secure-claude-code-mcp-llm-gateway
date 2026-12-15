# Intent: broker-failure-map

Release: 0.17.0 · Roadmap line: `broker-failure-map` ·
Capability: Local credential broker

**Problem.** The broker is the part of the lab that holds the tokens and the
key on the laptop, and nobody can say today, without reading its thousand lines,
where it can fail, which of those failures a test would notice, or which of its
rules a server also enforces. The owner asked three questions on 2026-12-14:
what are the broker's failure points, can a person stop the broker and run
their own, and can a person change its configuration. The answers given then
came from reading and were not checked against the tests.

**Why now.** The next release runs long sessions with real models through the
broker. A failure there costs money and is hard to diagnose, because the
broker ends almost every failure with one line, `session_failed`, and no
reason. Knowing beforehand which failures are untested is cheaper than meeting
them in a live run.

**Success looks like.** Someone who did not write the broker can open one page
and see every place it can fail, what a person sees when it does, and the test
that proves each check that protects a token, a key or the local boundary. For
each rule the broker applies they can see whether a server refuses the same
thing when the broker is replaced, or that none does. No check that protects
something is left without a test that is known to fail when the check is
removed.

**Constraints.** No deliberate load on the owner's Mac. A change to a check of
the broker's local boundary, a token or a key needs plan approval; a new test
of an existing check does not change behavior.
