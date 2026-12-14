# Outcome: sdk-error-category

Status: in its pull request, opened on 2026-12-14.

A bug fix small enough that this page is its whole record: the problem, the
cause, the fix, the proof and the verifier's findings.

## The problem

When Bedrock refuses a request (a throttle, access denied, a model that is not
ready), the gateway's adapter logs one line, `bedrock event=sdk_error category=…
code=…`. The category was `UnexpectedError` for every such refusal.
[The page on failed requests](../../../../docs/concepts/when-a-request-fails.md)
gives that word another meaning: a reply that lacks a member. Someone reading the
log could not tell a refusal from a malformed reply by its category. The status
the gateway answered was right; only the log line was wrong.

## Root cause

`sdk_error` in `components/gateway/bedrock.py` compared the error's own class name
with its list of categories, which holds `ClientError`. The AWS library does not
raise `ClientError` itself for a refusal it knows: it raises a class named after
the refusal, such as `ThrottlingException`, made from `ClientError`. The name
never matched. No test noticed, because the tests raised a stand-in class of
their own.

## The fix

`sdk_error` looks at the names of the error's class and of the classes it is made
from, and logs the first one that is in its list. Two lines in one function. The
status answered is chosen as before.

## How it was proven

All on 2026-12-14, offline. No live call to Bedrock was made.

- Reproduced with the AWS library itself: a real `bedrock-runtime` client was
  handed a refusal as a reply, in place of the network, for four known refusals
  and one made-up name. Before the fix the four known ones logged
  `category=UnexpectedError`; after it all five log `category=ClientError`.
- The existing test that feeds the real library a `ModelNotReadyException` reply,
  for an ordinary and a streamed request, now also expects
  `category=ClientError code=ModelNotReadyException`. It failed for both kinds
  before the fix and passes after. The verifier put the old file back in a copy
  and saw the same two failures.
- The seven suites: mock-llm 27 passed; mock-mcp 33 passed; oauth-lab 143 passed,
  23 skipped (live Keycloak); oauth-as 275 passed, 16 skipped (Windows only);
  gateway 660 passed; broker 293 passed, 64 skipped (hardware signer and Windows
  only); tools 185 passed. Lint passed.
- The whole list of deliberate mistakes was rerun, because it names
  `bedrock.py`: 261 mistakes, 261 caught. No entry quotes the changed line.
- Not run: the three checks with the installed Claude Code. The change is to one
  log line and alters nothing the broker asks or a route allows.

## Where else the same mistake could be

`sdk_error` and `stream_failure` compare a class's own name in three more places:
timeouts, missing credentials, and an error event in a stream. The verifier
raised each with the real library (a read timeout, a connect timeout, no
credentials through the adapter's own client, error events built as real stream
bytes). Each arrives as a class with exactly the expected name, and none of
those classes has a class made from it in the library.

## The verifier's findings

An independent verifier tried to refute the fix and could not; it sent 108
refusals through both calls and all logged `category=ClientError` with the status
unchanged, and no name chosen by the service or a caller reached the log line.
It left four caveats.

1. *`UnexpectedError` is also logged for a connection cut part-way through a
   reply and for a stream message with a bad checksum, as it was before.* The
   page on failed requests now says the word covers everything the adapter has
   no category for.
2. *The category is chosen by a class's ancestors and the status by its own
   name.* No error the library raises makes them disagree. Filed on the backlog.
3. *A read timeout part-way through a stream is answered 504 only because two
   libraries' classes share a name.* Unchanged by this fix. Filed with caveat 2.
4. *The roadmap row still said `backlog`.* Set to `shipped` in this pull request.

Not checked by the verifier: partial credentials and a credential-retrieval
failure (the classes exist under those names, with nothing made from them), a
real TLS failure, and a real network timeout.
