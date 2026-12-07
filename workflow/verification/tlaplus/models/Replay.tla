------------------------------- MODULE Replay -------------------------------
(* The replay store shared by several processes.

   Describes: ReplayStore.reserve in components/oauth-as/exchange.py, and the
   time check its three callers run inside the transaction (check_time in
   Exchange.authenticate and in the gateway's record_proof, mint in
   Exchange.issue).

   Each process opens a transaction, reads the clock, and commits or is
   refused. The clock is not a variable: every reading may be any value from
   0 to MaxClock, so it can differ between processes and jump either way.

   Each protection the code has is a constant. All TRUE is the code as it is.
   FixedUntil is different: it is an assumption about the callers, and the
   code does not enforce it. See the end of this comment.

     Immediate   BEGIN IMMEDIATE: one transaction at a time
     ClockGuard  a clock more than Skew behind the stored one is refused
     HighWater   the stored clock only ever rises
     Grace       a key is kept until Skew after its expiry
     TimeCheck   the caller's action refuses a key whose expiry has passed
     Rollback    a refused call writes nothing

     FixedUntil  (an assumption) a key is always offered with the same expiry.
                 It holds for a client assertion and for a DPoP proof, whose
                 key and expiry come from one signed object. It does not hold
                 for a sign-in: the key is the nonce, and the expiry comes
                 from whichever ID token carries that nonce. With it FALSE the
                 accept-once rule breaks (Replay.weak-expiry-varies.cfg).
                 Since 2026-12-07 the caller keeps a sign-in's record for as
                 long as its session can last, so that no ID token with the
                 nonce can be offered after the record is gone (finding L-1).

   Left out: a process that dies inside a transaction, the two-second wait for
   the lock (a waiting process simply waits), the file checks when the store
   is opened, and how a key and its expiry are derived from a token. *)
EXTENDS Integers, Sequences

CONSTANTS Procs, Keys, MaxClock, Skew,
          Immediate, ClockGuard, HighWater, Grace, TimeCheck, Rollback, FixedUntil,
          Track    \* which happenings a configuration wants remembered

VARIABLES spent,   \* key -> the time it is kept until, or -1 when not stored
          high,    \* the stored clock
          lock,    \* the process inside a transaction, or "none"
          pc,      \* process -> "idle" or "tx"
          snap,    \* process -> what it read when its transaction began
          req,     \* process -> the call it is making
          acc,     \* key -> how often it was accepted (stops counting at 2)
          seen     \* things that have happened, for the rules and reachability

vars == <<spent, high, lock, pc, snap, req, acc, seen>>

Clock    == 0..MaxClock
UntilOf(k) == 7 * k - 6   \* far enough apart that one key can be purged while another is still good
Untils   == {UntilOf(k) : k \in Keys}
Calls    == {<<k>> : k \in Keys} \cup {c \in Keys \X Keys : c[1] # c[2]}
Max(a, b) == IF a > b THEN a ELSE b
None     == [k \in Keys |-> -1]

Init == /\ spent = None /\ high = 0 /\ lock = "none"
        /\ pc = [p \in Procs |-> "idle"]
        /\ snap = [p \in Procs |-> [high |-> 0, spent |-> None]]
        /\ req = [p \in Procs |-> [keys |-> <<>>, now |-> 0, untils |-> <<>>]]
        /\ acc = [k \in Keys |-> 0]
        /\ seen = {}

Begin(p) ==
  /\ pc[p] = "idle"
  /\ Immediate => lock = "none"
  /\ \E ks \in Calls, now \in Clock, us \in [1..2 -> Untils] :
       /\ FixedUntil => \A i \in 1..Len(ks) : us[i] = UntilOf(ks[i])
       /\ Len(ks) = 1 => us[2] = us[1]
       /\ req' = [req EXCEPT ![p] = [keys |-> ks, now |-> now, untils |-> us]]
  /\ snap' = [snap EXCEPT ![p] = [high |-> high, spent |-> spent]]
  /\ lock' = IF Immediate THEN p ELSE lock
  /\ pc' = [pc EXCEPT ![p] = "tx"]
  /\ UNCHANGED <<spent, high, acc, seen>>

Commit(p) ==
  /\ pc[p] = "tx"
  /\ LET r == req[p]
         s == snap[p]
         n == Len(r.keys)
         behind  == r.now < s.high - Skew
         newHigh == IF HighWater THEN Max(s.high, r.now) ELSE r.now
         purged  == [k \in Keys |-> IF s.spent[k] # -1 /\ s.spent[k] < r.now THEN -1 ELSE s.spent[k]]
         firstBad == IF purged[r.keys[1]] # -1 THEN 1
                     ELSE IF n = 2 /\ purged[r.keys[2]] # -1 THEN 2 ELSE 0
         kept(i) == r.untils[i] + (IF Grace THEN Skew ELSE 0)
         inserted(m) == [k \in Keys |->
                           IF m >= 1 /\ k = r.keys[1] THEN kept(1)
                           ELSE IF m >= 2 /\ k = r.keys[2] THEN kept(2)
                           ELSE purged[k]]
         late    == TimeCheck /\ \E i \in 1..n : r.now > r.untils[i]
         refused == (ClockGuard /\ behind) \/ firstBad # 0 \/ late
         written == IF ~refused THEN inserted(n)
                    ELSE IF Rollback \/ (ClockGuard /\ behind) THEN spent
                    ELSE inserted(IF firstBad # 0 THEN firstBad - 1 ELSE n)
         clock   == IF ~refused THEN newHigh
                    ELSE IF Rollback \/ (ClockGuard /\ behind) THEN high
                    ELSE newHigh
     IN /\ spent' = written
        /\ high' = clock
        /\ acc' = IF refused THEN acc
                  ELSE [k \in Keys |-> IF \E i \in 1..n : r.keys[i] = k
                                       THEN (IF acc[k] < 2 THEN acc[k] + 1 ELSE 2) ELSE acc[k]]
        /\ seen' = seen \cup (Track \cap (
             (IF refused /\ (written # spent \/ clock # high) THEN {"refusal wrote"} ELSE {})
             \cup (IF refused /\ \E k \in Keys : written[k] # -1 /\ spent[k] = -1 THEN {"part spent"} ELSE {})
             \cup (IF ~refused /\ behind THEN {"accepted behind"} ELSE {})
             \cup (IF ~refused /\ purged # s.spent THEN {"purge"} ELSE {})
             \cup (IF firstBad # 0 THEN {"replay refused"} ELSE {})
             \cup (IF ClockGuard /\ behind THEN {"behind refused"} ELSE {})
             \cup (IF ~refused /\ n = 2 THEN {"two keys accepted"} ELSE {})))
  /\ lock' = IF lock = p THEN "none" ELSE lock
  /\ pc' = [pc EXCEPT ![p] = "idle"]
  /\ req' = [req EXCEPT ![p] = [keys |-> <<>>, now |-> 0, untils |-> <<>>]]
  /\ snap' = [snap EXCEPT ![p] = [high |-> 0, spent |-> None]]

Next == \E p \in Procs : Begin(p) \/ Commit(p)
Spec == Init /\ [][Next]_vars

\* The rules.
AcceptOnce            == \A k \in Keys : acc[k] <= 1          \* T-REPLAY-1
RefusalChangesNothing == "refusal wrote" \notin seen          \* T-REPLAY-2
BehindRefused         == "accepted behind" \notin seen        \* T-REPLAY-3
AllOrNone             == "part spent" \notin seen             \* T-REPLAY-4

\* Reachability: each of these must be broken, or the model never gets there.
NeverPurge             == "purge" \notin seen
NeverReplayRefused     == "replay refused" \notin seen
NeverBehindRefused     == "behind refused" \notin seen
NeverTwoKeys           == "two keys accepted" \notin seen
NeverTwoInTransaction  == \A p \in Procs, q \in Procs : p # q => ~(pc[p] = "tx" /\ pc[q] = "tx")
=============================================================================
