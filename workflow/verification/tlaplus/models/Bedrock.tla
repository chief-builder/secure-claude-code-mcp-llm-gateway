------------------------------ MODULE Bedrock ------------------------------
(* The Bedrock worker thread and its one-at-a-time lock.

   Describes: BedrockTransport.handle_async_request and WorkerStream in
   components/gateway/bedrock.py.

   Each request has a handler (a task on the event loop) and, if it got the
   lock, a worker thread. The worker calls the model service and hands what it
   gets to the handler through a queue of two places: chunks numbered 1 to
   Chunks, then an end mark, or an error mark in place of the rest. The caller may stop
   reading at any moment, which sets the stop flag the worker looks at while
   it waits for room in the queue.

   Each protection the code has is a constant. As the code is today:
   UseLock, ReleaseLock, StopOnClose and FreeOnStartFailure are TRUE,
   ReleaseOnRefusal and Resubmit are FALSE, and StartCanFail is TRUE: Python
   raises when a thread cannot be started.

     UseLock           a request that finds the lock taken is refused
     ReleaseLock       the worker frees the lock when it has cleaned up
     StopOnClose       closing the response sets the stop flag
     ReleaseOnRefusal  (a mistake) the refused request frees the lock
     Resubmit          (a mistake) a put that timed out is sent again
     StartCanFail      starting the worker thread may raise
     FreeOnStartFailure  the handler frees the lock when the start raised.
                       Added on 2026-12-06 with the fix for finding TF-1;
                       before it the lock stayed taken for good.

   The model frees the lock for every failed start. The code does so when
   starting the thread raises RuntimeError, which is what Python raises when
   the process is out of threads. A start that fails for want of memory
   raises MemoryError and still leaves the lock taken.

   Left out: what is in a chunk, the 4 MiB limit (it is one of the ways the
   worker fails), the event loop closing under the worker, and requests the
   handler refuses before it tries the lock. *)
EXTENDS Integers, Sequences, FiniteSets

CONSTANTS Reqs, Chunks,
          UseLock, ReleaseLock, StopOnClose, ReleaseOnRefusal, Resubmit, StartCanFail,
          FreeOnStartFailure

VARIABLES lock,     \* TRUE while taken
          h,        \* request -> where its handler is
          w,        \* request -> where its worker is
          queue,    \* request -> what the worker has put and the handler not yet taken
          got,      \* request -> the chunks the caller received
          stopped,  \* request -> the stop flag
          next,     \* request -> the chunk the worker hands over next
          seen      \* things that have happened, for the rules and reachability

vars == <<lock, h, w, queue, got, stopped, next, seen>>

End == 0    \* in the queue: the worker has nothing more
Err == -1   \* in the queue: the worker failed
Room(r)  == Len(queue[r]) < 2
Busy     == {"calling", "emit", "emiterr", "cleanup"}  \* the service call is open
HEnded   == {"refused", "ended", "crashed"}
WEnded   == {"none", "done"}
AllEnded == \A r \in Reqs : h[r] \in HEnded /\ w[r] \in WEnded

Init == /\ lock = FALSE
        /\ h = [r \in Reqs |-> "new"]
        /\ w = [r \in Reqs |-> "none"]
        /\ queue = [r \in Reqs |-> <<>>]
        /\ got = [r \in Reqs |-> <<>>]
        /\ stopped = [r \in Reqs |-> FALSE]
        /\ next = [r \in Reqs |-> 1]
        /\ seen = {}

\* ---- the handler ----
Arrive(r) ==
  /\ h[r] = "new"
  /\ IF lock /\ UseLock
       THEN /\ h' = [h EXCEPT ![r] = "refused"]
            /\ lock' = IF ReleaseOnRefusal THEN FALSE ELSE lock
            /\ seen' = seen \cup {"refused"} \cup (IF ReleaseOnRefusal THEN {"refusal touched lock"} ELSE {})
       ELSE /\ h' = [h EXCEPT ![r] = "locked"]
            /\ lock' = TRUE
            /\ seen' = seen
  /\ UNCHANGED <<w, queue, got, stopped, next>>

StartWorker(r) ==
  /\ h[r] = "locked"
  /\ h' = [h EXCEPT ![r] = "waitfirst"]
  /\ w' = [w EXCEPT ![r] = "calling"]
  /\ seen' = seen \cup (IF \E q \in Reqs \ {r} : w[q] = "done" THEN {"lock used again"} ELSE {})
  /\ UNCHANGED <<lock, queue, got, stopped, next>>

StartFails(r) ==
  /\ StartCanFail
  /\ h[r] = "locked"
  /\ h' = [h EXCEPT ![r] = "crashed"]
  /\ lock' = IF FreeOnStartFailure THEN FALSE ELSE lock
  /\ seen' = seen \cup {"start failed"}
  /\ UNCHANGED <<w, queue, got, stopped, next>>

Take(r) ==
  /\ h[r] \in {"waitfirst", "streaming"}
  /\ queue[r] # <<>>
  /\ LET item == Head(queue[r])
     IN /\ queue' = [queue EXCEPT ![r] = Tail(queue[r])]
        /\ IF item \in {Err, End}
             THEN /\ h' = [h EXCEPT ![r] = "ended"]
                  \* Before the first chunk the handler sets the flag itself;
                  \* after it, closing the response does.
                  /\ stopped' = [stopped EXCEPT ![r] = (h[r] = "waitfirst") \/ StopOnClose]
                  /\ got' = got
                  /\ seen' = seen \cup (IF item = End /\ Len(got[r]) = Chunks THEN {"whole response"} ELSE {})
             ELSE /\ h' = [h EXCEPT ![r] = "streaming"]
                  /\ got' = [got EXCEPT ![r] = Append(got[r], item)]
                  /\ UNCHANGED <<stopped, seen>>
  /\ UNCHANGED <<lock, w, next>>

Leave(r) ==
  /\ h[r] \in {"waitfirst", "streaming"}
  /\ h' = [h EXCEPT ![r] = "ended"]
  /\ stopped' = [stopped EXCEPT ![r] = (h[r] = "waitfirst") \/ StopOnClose]
  /\ seen' = seen \cup (IF w[r] = "emit" /\ ~Room(r) THEN {"left while worker waited"} ELSE {})
  /\ UNCHANGED <<lock, w, queue, got, next>>

\* ---- the worker ----
CallReturns(r) ==
  /\ w[r] = "calling"
  /\ w' = [w EXCEPT ![r] = "emit"]
  /\ UNCHANGED <<lock, h, queue, got, stopped, next, seen>>

Fails(r) ==
  /\ w[r] \in {"calling", "emit"}
  /\ w' = [w EXCEPT ![r] = "emiterr"]
  /\ UNCHANGED <<lock, h, queue, got, stopped, next, seen>>

EmitChunk(r) ==
  /\ w[r] = "emit"
  /\ IF stopped[r]
       THEN /\ w' = [w EXCEPT ![r] = "cleanup"]
            /\ UNCHANGED <<queue, next, seen>>
       ELSE /\ Room(r)
            /\ queue' = [queue EXCEPT ![r] =
                 IF Resubmit /\ queue[r] = <<>> THEN <<next[r], next[r]>> ELSE Append(queue[r], next[r])]
            /\ next' = [next EXCEPT ![r] = next[r] + 1]
            /\ w' = [w EXCEPT ![r] = IF next[r] = Chunks THEN "cleanup" ELSE "emit"]
            /\ seen' = seen \cup (IF Len(queue'[r]) = 2 THEN {"queue full"} ELSE {})
  /\ UNCHANGED <<lock, h, got, stopped>>

EmitError(r) ==
  /\ w[r] = "emiterr"
  /\ stopped[r] \/ Room(r)
  /\ queue' = [queue EXCEPT ![r] = IF stopped[r] THEN queue[r] ELSE Append(queue[r], Err)]
  /\ w' = [w EXCEPT ![r] = "cleanup"]
  /\ UNCHANGED <<lock, h, got, stopped, next, seen>>

Cleanup(r) ==
  /\ w[r] = "cleanup"
  /\ lock' = IF ReleaseLock THEN FALSE ELSE lock
  /\ w' = [w EXCEPT ![r] = "emitend"]
  /\ UNCHANGED <<h, queue, got, stopped, next, seen>>

EmitEnd(r) ==
  /\ w[r] = "emitend"
  /\ stopped[r] \/ Room(r)
  /\ queue' = [queue EXCEPT ![r] = IF stopped[r] THEN queue[r] ELSE Append(queue[r], End)]
  /\ w' = [w EXCEPT ![r] = "done"]
  /\ UNCHANGED <<lock, h, got, stopped, next, seen>>

Step == \E r \in Reqs : \/ Arrive(r) \/ StartWorker(r) \/ StartFails(r) \/ Take(r) \/ Leave(r)
                        \/ CallReturns(r) \/ Fails(r) \/ EmitChunk(r) \/ EmitError(r)
                        \/ Cleanup(r) \/ EmitEnd(r)
Finished == AllEnded /\ UNCHANGED vars
Next == Step \/ Finished
Spec == Init /\ [][Next]_vars /\ WF_vars(Step)

\* The rules.
OneAtATime     == Cardinality({r \in Reqs : w[r] \in Busy}) <= 1                  \* T-BEDROCK-1
LockFreeAtEnd  == AllEnded => ~lock                                                \* T-BEDROCK-2
InOrder        == \A r \in Reqs : \A i \in 1..Len(got[r]) : got[r][i] = i          \* T-BEDROCK-3
EveryWorkerEnds == <>AllEnded                                                      \* T-BEDROCK-4
RefusedIsUntouched == /\ "refusal touched lock" \notin seen                        \* T-BEDROCK-5
                      /\ \A r \in Reqs : h[r] = "refused" => w[r] = "none"

\* Reachability: each of these must be broken, or the model never gets there.
NeverRefused          == "refused" \notin seen
NeverQueueFull        == "queue full" \notin seen
NeverLeftWhileWaiting == "left while worker waited" \notin seen
NeverWholeResponse    == "whole response" \notin seen
NeverLockUsedAgain    == "lock used again" \notin seen
NeverStartFailed      == "start failed" \notin seen
=============================================================================
