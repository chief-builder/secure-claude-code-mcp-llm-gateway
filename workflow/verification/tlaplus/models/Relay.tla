-------------------------------- MODULE Relay --------------------------------
(* The broker's MCP relay and its exit code.

   Describes: the /mcp handler in create_app and the exit-code decision in
   launch, both in components/broker/broker.py.

   Claude Code (the child) sends tool calls through the broker, several at
   once if it likes, and may end at any moment. Claude Code reports a turn as
   a success even when a tool call in it failed, so the broker keeps a flag of
   its own and uses it for the exit code.

   Each call goes: sent, judged (the broker knows how it ended and marks the
   flag), answered (the reply leaves the broker). It ends as "ok", as
   "planned" (refused, failed or timed out: an error the handler names) or as
   "unplanned" (an error of no known kind).

   Each protection the code has is a constant. All TRUE is the code as it is,
   except ResetOnSuccess, which is FALSE.

     MarkBeforeAnswer  the flag is set before the answer leaves
     MarkUnplanned     an error of no known kind also sets the flag
     UseFlag           the exit code looks at the flag
     ResetOnSuccess    (a mistake) a call that succeeds clears the flag

   A "call" here is a request that passed the broker's own checks and whose
   Mcp-Method header says tools/call. That header is the only thing the broker
   goes by. A request the broker refuses itself (a wrong secret, an Origin
   header, a repeated header) and a tool call sent without the header never
   mark the flag, and are not in this model.

   Left out: those requests, the session secret and its
   expiry, the report Claude Code prints, and the time limits. *)
EXTENDS Integers, FiniteSets

CONSTANTS Calls, MarkBeforeAnswer, MarkUnplanned, UseFlag, ResetOnSuccess

VARIABLES st,        \* call -> "new", "sent", "judged", "answered", "marked"
          how,       \* call -> "none", "ok", "planned", "unplanned"
          flag,      \* the broker's "a tool call failed" flag
          child,     \* "running" or "ended"
          exit,      \* -1 until the broker has decided, then 0 or 1
          early      \* calls answered before the child ended

vars == <<st, how, flag, child, exit, early>>

Bad(c) == how[c] \in {"planned", "unplanned"}
Marks(o) == o = "planned" \/ (o = "unplanned" /\ MarkUnplanned)
After(o) == IF Marks(o) THEN TRUE ELSE IF o = "ok" /\ ResetOnSuccess THEN FALSE ELSE flag

Init == /\ st = [c \in Calls |-> "new"] /\ how = [c \in Calls |-> "none"]
        /\ flag = FALSE /\ child = "running" /\ exit = -1 /\ early = {}

Send(c) ==
  /\ child = "running" /\ st[c] = "new"
  /\ st' = [st EXCEPT ![c] = "sent"]
  /\ UNCHANGED <<how, flag, child, exit, early>>

Judge(c) ==
  /\ st[c] = "sent"
  /\ \E o \in {"ok", "planned", "unplanned"} :
       /\ how' = [how EXCEPT ![c] = o]
       /\ flag' = IF MarkBeforeAnswer THEN After(o) ELSE flag
  /\ st' = [st EXCEPT ![c] = "judged"]
  /\ UNCHANGED <<child, exit, early>>

Answer(c) ==
  /\ st[c] = "judged"
  /\ st' = [st EXCEPT ![c] = IF MarkBeforeAnswer THEN "marked" ELSE "answered"]
  /\ early' = IF child = "running" THEN early \cup {c} ELSE early
  /\ UNCHANGED <<how, flag, child, exit>>

\* Only when the flag is set after the answer: the late marking.
MarkLate(c) ==
  /\ st[c] = "answered"
  /\ flag' = After(how[c])
  /\ st' = [st EXCEPT ![c] = "marked"]
  /\ UNCHANGED <<how, child, exit, early>>

ChildEnds ==
  /\ child = "running"
  /\ child' = "ended"
  /\ UNCHANGED <<st, how, flag, exit, early>>

\* The child's own exit code is 0 or not; the broker adds its flag.
Decide ==
  /\ child = "ended" /\ exit = -1
  /\ \E own \in {0, 1} : exit' = IF own = 1 \/ (UseFlag /\ flag) THEN 1 ELSE 0
  /\ UNCHANGED <<st, how, flag, child, early>>

Step == ChildEnds \/ Decide \/ \E c \in Calls : Send(c) \/ Judge(c) \/ Answer(c) \/ MarkLate(c)
Quiet == exit # -1 /\ (\A c \in Calls : st[c] \in {"new", "marked"}) /\ UNCHANGED vars
Next == Step \/ Quiet
Spec == Init /\ [][Next]_vars

\* The rules.
ZeroMeansAllSucceeded == exit = 0 => \A c \in early : ~Bad(c)                       \* T-RELAY-1
MarkedBeforeAnswer    == \A c \in Calls : st[c] \in {"answered", "marked"} /\ Bad(c) => flag  \* T-RELAY-2

\* Reachability: each of these must be broken, or the model never gets there.
NeverZeroAfterCalls  == ~(exit = 0 /\ early # {})
NeverOneFromFlag     == ~(exit = 1 /\ flag)
NeverTwoAtOnce       == Cardinality({c \in Calls : st[c] \in {"sent", "judged"}}) <= 1
NeverFailsAfterExit  == ~(exit = 0 /\ \E c \in Calls : Bad(c))
NeverEndsMidCall     == ~(child = "ended" /\ \E c \in Calls : st[c] = "sent")
=============================================================================
