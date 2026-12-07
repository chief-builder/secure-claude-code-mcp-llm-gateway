----------------------------- MODULE Invocation -----------------------------
(* A client that leaves while the gateway forwards a response.

   Describes: Invocation.__call__ and Invocation.forward in
   components/gateway/gateway.py, and two things the web server (uvicorn)
   does: a write to a client that has left is dropped without an error, and
   the watcher is told "disconnected" both when the client leaves and when the
   response is complete.

   Three tasks share one request. The forwarding task opens the connection to
   the model server and passes Chunks pieces on. The watcher waits for the
   client to leave. The main task waits for the first of the two, cancels the
   other and writes the audit event.

   Each behaviour is a constant. As the code is today: CloseUpstream,
   NameFailure and AskBeforeLastWrite are TRUE, ReportInForward and
   AwaitAfterLastSend are FALSE, and SilentDrop is TRUE.

     CloseUpstream       the connection to the model server is closed in a finally
     NameFailure         a failed model server sets the event before answering
     ReportInForward     (a mistake) the forwarding task also writes an event
     AwaitAfterLastSend  (a mistake) the forwarding task waits for something
                         between its last write and its end
     AskBeforeLastWrite  before its last write the forwarding task gives the
                         watcher a turn, and after the write it reports a
                         disconnect if the watcher says the client has left.
                         Added on 2026-12-06 with the fix for finding TI-1
     SilentDrop          a write to a client that has left is dropped quietly;
                         FALSE: it raises, as a broken socket does

   "Gone" in this model means the web server knows the client has left. A
   client whose departure the server has not yet seen is, to the gateway, still
   there; no code can tell the difference.

   Left out: the main task itself being cancelled, a failure while the
   connection to the model server is being opened half-way, the size limit,
   and what the error answer looks like. A timeout is one of the ways the
   model server fails. *)
EXTENDS Integers, Sequences

CONSTANTS Chunks, CloseUpstream, NameFailure, ReportInForward, AwaitAfterLastSend, SilentDrop,
          AskBeforeLastWrite

VARIABLES client,    \* "here" or "gone"
          up,        \* connection to the model server: "unopened", "open", "closed"
          work,      \* forwarding task: "start", "sending", "lastsent", "done", "cancelled"
          sent,      \* pieces the forwarding task wrote
          delivered, \* pieces that reached a client who was there
          event,     \* the event the forwarding task has named so far
          upFailed,  \* the model server failed
          complete,  \* the web server considers the response complete
          watcher,   \* "waiting" or "done"
          main,      \* "waiting" or "finished"
          audit      \* the audit events written

vars == <<client, up, work, sent, delivered, event, upFailed, complete, watcher, main, audit>>

Init == /\ client = "here" /\ up = "unopened" /\ work = "start" /\ sent = 0 /\ delivered = 0
        /\ event = "succeeded" /\ upFailed = FALSE /\ complete = FALSE
        /\ watcher = "waiting" /\ main = "waiting" /\ audit = <<>>

Running == main = "waiting"
Closed(now) == IF CloseUpstream THEN "closed" ELSE now

\* The model server cannot be reached, or answers with something unusable.
OpenFails ==
  /\ Running /\ work = "start"
  /\ \E opened \in BOOLEAN : up' = IF opened THEN Closed("open") ELSE "unopened"
  /\ upFailed' = TRUE
  /\ event' = IF NameFailure THEN "failed" ELSE event
  /\ audit' = IF ReportInForward THEN Append(audit, "failed") ELSE audit
  /\ complete' = TRUE      \* the error answer is the whole response
  /\ work' = "done"
  /\ UNCHANGED <<client, sent, delivered, watcher, main>>

OpenOk ==
  /\ Running /\ work = "start"
  /\ up' = "open" /\ work' = "sending"
  /\ UNCHANGED <<client, sent, delivered, event, upFailed, complete, watcher, main, audit>>

\* One piece is passed on. After the last one nothing is awaited: the write,
\* the close of the connection and the end of the task are one step.
Send ==
  /\ Running /\ work = "sending" /\ sent < Chunks
  /\ IF client = "gone" /\ (~SilentDrop \/ (AskBeforeLastWrite /\ sent + 1 = Chunks))
       THEN /\ event' = "disconnected" /\ up' = Closed(up) /\ work' = "done"
            /\ UNCHANGED <<sent, delivered, complete>>
       ELSE /\ sent' = sent + 1
            /\ delivered' = IF client = "here" THEN delivered + 1 ELSE delivered
            /\ complete' = (sent + 1 = Chunks)
            /\ up' = IF sent + 1 = Chunks THEN Closed(up) ELSE up
            /\ work' = IF sent + 1 < Chunks THEN "sending"
                       ELSE IF AwaitAfterLastSend THEN "lastsent" ELSE "done"
            /\ event' = event
  /\ UNCHANGED <<client, upFailed, watcher, main, audit>>

AfterLastSend ==
  /\ Running /\ work = "lastsent"
  /\ work' = "done"
  /\ UNCHANGED <<client, up, sent, delivered, event, upFailed, complete, watcher, main, audit>>

\* The model server breaks off or is too slow, after the response began.
UpstreamFails ==
  /\ Running /\ work = "sending" /\ sent < Chunks
  /\ upFailed' = TRUE
  /\ event' = IF NameFailure THEN "failed" ELSE event
  /\ audit' = IF ReportInForward THEN Append(audit, "failed") ELSE audit
  /\ up' = Closed(up)
  /\ complete' = TRUE      \* the error event ends the response
  /\ work' = "done"
  /\ UNCHANGED <<client, sent, delivered, watcher, main>>

Leave ==
  /\ Running /\ client = "here"
  /\ client' = "gone"
  /\ UNCHANGED <<up, work, sent, delivered, event, upFailed, complete, watcher, main, audit>>

Notice ==
  /\ Running /\ watcher = "waiting"
  /\ client = "gone" \/ complete
  /\ watcher' = "done"
  /\ UNCHANGED <<client, up, work, sent, delivered, event, upFailed, complete, main, audit>>

\* The main task runs again some time after the first of the two has ended,
\* and looks at both as they are by then.
MainEnds ==
  /\ Running
  /\ work = "done" \/ watcher = "done"
  /\ audit' = Append(audit, IF work = "done" THEN event ELSE "disconnected")
  /\ work' = IF work = "done" THEN "done" ELSE "cancelled"
  /\ up' = IF work # "done" /\ up = "open" THEN Closed(up) ELSE up
  /\ main' = "finished"
  /\ UNCHANGED <<client, sent, delivered, event, upFailed, complete, watcher>>

Step == OpenFails \/ OpenOk \/ Send \/ AfterLastSend \/ UpstreamFails \/ Leave \/ Notice \/ MainEnds
Finished == main = "finished" /\ UNCHANGED vars
Next == Step \/ Finished
\* Leaving is the client's choice; everything else happens sooner or later.
Spec == Init /\ [][Next]_vars
             /\ WF_vars(OpenFails \/ OpenOk \/ Send \/ AfterLastSend \/ UpstreamFails \/ Notice \/ MainEnds)

Done == main = "finished"

\* The rules.
OneEvent        == Len(audit) <= 1 /\ (Done => Len(audit) = 1)                   \* T-INVOKE-1
RequestEnds     == <>Done                                                         \* T-INVOKE-1
UpstreamClosed  == Done => up # "open"                                            \* T-INVOKE-2
FailureNotSuccess == Done /\ upFailed => \A i \in 1..Len(audit) : audit[i] # "succeeded"  \* T-INVOKE-3
SuccessMeansDelivered == Done /\ audit = <<"succeeded">> => delivered = Chunks    \* T-INVOKE-4
DeliveredMeansSuccess ==                                                          \* T-INVOKE-5
  Done /\ delivered = Chunks /\ client = "here" => audit = <<"succeeded">>

\* Reachability: each of these must be broken, or the model never gets there.
NeverSuccess          == ~(Done /\ audit = <<"succeeded">>)
NeverFailureLogged    == ~(Done /\ audit = <<"failed">>)
NeverDisconnectLogged == ~(Done /\ audit = <<"disconnected">>)
NeverLeftMidResponse  == ~(client = "gone" /\ sent > 0 /\ sent < Chunks)
NeverCancelledOpen    == ~(Done /\ work = "cancelled" /\ sent > 0)
NeverDropped          == sent = delivered
=============================================================================
