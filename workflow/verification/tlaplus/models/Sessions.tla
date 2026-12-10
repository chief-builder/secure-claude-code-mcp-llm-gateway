------------------------------ MODULE Sessions ------------------------------
(* The record of a sign-in at the authorization server.

   Describes: the session check in ReplayStore.reserve in
   components/oauth-as/exchange.py, as Exchange.issue calls it.

   One sign-in. Its ID tokens are offered by several processes, each with a
   proof from some key, from time 0 until the sign-in service stops issuing
   them (IssuedFor). The first accepted exchange with a key writes that key's
   row: the time. Later exchanges with the key are checked against its row.
   Rows older than Keep are removed.

   Each protection the code has is a constant. All TRUE is the code as it is.

     Immediate  BEGIN IMMEDIATE: one transaction at a time. With a row per
                key no rule here depends on it any more (two transactions
                that both find no row write the same time); the Replay
                model shows what it is for
     HourCheck  an exchange Lifetime or more after the row's time is refused
     PerKey     each key has a row of its own; FALSE is one row for the sign-in
     Rollback   a refused call writes nothing

   Keep and IssuedFor are sizes, and the rule about the hour depends on them:
   it holds only while Keep is at least IssuedFor. The code keeps a row for a
   day and the lab's sign-in service issues for an hour.

   Left out: clock jumps and the stored clock (the Replay model has them), the
   one-use record of each ID token (also Replay), and time passing inside a
   transaction: a transaction takes milliseconds and the clock here counts
   much longer steps, so the clock moves only while no transaction is open. *)
EXTENDS Integers

CONSTANTS Procs, Keys, MaxClock, Lifetime, Keep, IssuedFor,
          Immediate, HourCheck, PerKey, Rollback

VARIABLES clock,
          row,     \* key -> the time in its row, or -1 when there is none
          lock, pc,
          snap,    \* process -> the rows it read when its transaction began
          req,     \* process -> the key of its proof, and whether minting fails
          start,   \* key -> time of the first accepted exchange with it, or -1
          keys,    \* keys of accepted exchanges
          seen

vars == <<clock, row, lock, pc, snap, req, start, keys, seen>>

NoRow == [k \in Keys |-> -1]
\* Where a key's row is kept. Without PerKey every key shares one place.
Slot(k) == IF PerKey THEN k ELSE CHOOSE one \in Keys : TRUE

Init == /\ clock = 0 /\ row = NoRow /\ lock = "none"
        /\ pc = [p \in Procs |-> "idle"]
        /\ snap = [p \in Procs |-> NoRow]
        /\ req = [p \in Procs |-> [key |-> 0, fails |-> FALSE]]
        /\ start = [k \in Keys |-> -1] /\ keys = {} /\ seen = {}

Tick == /\ clock < MaxClock
        /\ \A p \in Procs : pc[p] = "idle"
        /\ clock' = clock + 1
        /\ UNCHANGED <<row, lock, pc, snap, req, start, keys, seen>>

Begin(p) ==
  /\ pc[p] = "idle"
  /\ clock <= IssuedFor
  /\ Immediate => lock = "none"
  /\ \E k \in Keys, f \in BOOLEAN : req' = [req EXCEPT ![p] = [key |-> k, fails |-> f]]
  /\ snap' = [snap EXCEPT ![p] = row]
  /\ lock' = IF Immediate THEN p ELSE lock
  /\ pc' = [pc EXCEPT ![p] = "tx"]
  /\ UNCHANGED <<clock, row, start, keys, seen>>

Commit(p) ==
  /\ pc[p] = "tx"
  /\ LET r == req[p]
         at == Slot(r.key)
         read == snap[p][at]
         kept == IF read # -1 /\ read < clock - Keep THEN -1 ELSE read
         fresh == kept = -1
         first == IF fresh THEN clock ELSE kept
         tooLate == ~fresh /\ HourCheck /\ clock >= kept + Lifetime
         refused == tooLate \/ r.fails
         after == [row EXCEPT ![at] = first]
         own == start[r.key]
     IN /\ row' = IF ~refused THEN after ELSE IF Rollback THEN row ELSE after
        /\ start' = IF ~refused /\ own = -1 THEN [start EXCEPT ![r.key] = clock] ELSE start
        /\ keys' = IF refused THEN keys ELSE keys \cup {r.key}
        /\ seen' = seen
             \cup (IF ~refused /\ own # -1 /\ clock >= own + Lifetime THEN {"late accepted"} ELSE {})
             \cup (IF refused /\ row' # row THEN {"refusal wrote"} ELSE {})
             \cup (IF tooLate THEN {"hour refused"} ELSE {})
             \cup (IF tooLate /\ (own = -1 \/ clock < own + Lifetime) THEN {"refused for another key"} ELSE {})
             \cup (IF ~refused /\ own # -1 THEN {"second accepted"} ELSE {})
  /\ lock' = IF lock = p THEN "none" ELSE lock
  /\ pc' = [pc EXCEPT ![p] = "idle"]
  /\ req' = [req EXCEPT ![p] = [key |-> 0, fails |-> FALSE]]
  /\ snap' = [snap EXCEPT ![p] = NoRow]
  /\ UNCHANGED clock

Done == /\ clock = MaxClock /\ \A p \in Procs : pc[p] = "idle" /\ UNCHANGED vars

Next == Tick \/ Done \/ \E p \in Procs : Begin(p) \/ Commit(p)
Spec == Init /\ [][Next]_vars

\* The rules.
WithinTheHour         == "late accepted" \notin seen    \* T-SESSION-1
OwnHour               == "refused for another key" \notin seen   \* T-SESSION-2
RefusalChangesNothing == "refusal wrote" \notin seen    \* T-SESSION-3

\* Reachability: each of these must be broken, or the model never gets there.
NeverHourRefused    == "hour refused" \notin seen
NeverTwoKeys        == \A a \in keys, b \in keys : a = b
NeverSecondAccepted == "second accepted" \notin seen
=============================================================================
