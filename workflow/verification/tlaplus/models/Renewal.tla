------------------------------ MODULE Renewal ------------------------------
(* An interactive session kept alive by renewal.

   Describes: keep_alive in components/broker/broker.py.

   One task watches the clock. When the session's tokens are close to their
   end it asks for new ones, and while it waits the clock goes on. The clock
   may also jump, as when the computer sleeps; then even the limit the task
   puts on its wait does not fire in time. An answer is new tokens, a refusal,
   no answer, or a signer that failed.

   Each protection the code has is a constant. All TRUE is the code as it is.

     Guard         tokens that arrive after the old ones expired are dropped
     Cap           an expiry is cut to the hour
     HourStop      no renewal is started once the tokens reach the hour
     ProgressStop  tokens that expire no later than the old ones are the last
     RefusalStops  a refusal is not tried again
     SignerStops   a signer that failed ends the session at once
     GiveUp        a wait that outlasts the tokens is given up

   ServiceEnd is when the services cut a sign-in's tokens: at the hour, a
   little before it, or never.

   Left out: the 15 seconds between two tries after no answer, requests (a
   request reads the tokens in one step of the event loop, and the swap is
   one step), and that the task ends: the model shows that nothing is asked
   after a stop, not that a wait ends, which a test on the real code shows. *)
EXTENDS Integers

CONSTANTS MaxClock, Life, Before, Hour, ServiceEnd,
          Guard, Cap, HourStop, ProgressStop, RefusalStops, SignerStops, GiveUp

VARIABLES clock, expiry,
          phase,     \* "watching", "asking" or "ended"
          renewing,  \* whether another renewal may be started
          reason,    \* what the task will say when it ends
          last,      \* the last answer: "none", "tokens", "late", "nothing new", "refused", "unreachable", "signer"
          slept,     \* the clock jumped while the task was waiting for an answer
          seen

vars == <<clock, expiry, phase, renewing, reason, last, slept, seen>>

Min(a, b) == IF a < b THEN a ELSE b

Init == /\ clock = 0 /\ expiry = Life /\ phase = "watching" /\ renewing = TRUE
        /\ reason = "expired" /\ last = "none" /\ slept = FALSE /\ seen = {}

Tick == /\ clock < MaxClock /\ phase # "ended"
        /\ clock' = clock + 1
        /\ UNCHANGED <<expiry, phase, renewing, reason, last, slept, seen>>

Sleep == /\ clock + 2 <= MaxClock /\ phase # "ended"
         /\ \E to \in (clock + 2)..MaxClock : clock' = to
         /\ slept' = (phase = "asking")
         /\ UNCHANGED <<expiry, phase, renewing, reason, last, seen>>

Expire == /\ phase = "watching" /\ clock >= expiry
          /\ phase' = "ended"
          /\ UNCHANGED <<clock, expiry, renewing, reason, last, slept, seen>>

ReachHour == /\ phase = "watching" /\ clock < expiry
             /\ HourStop /\ renewing /\ expiry >= Hour
             /\ reason' = "hour" /\ renewing' = FALSE
             /\ UNCHANGED <<clock, expiry, phase, last, slept, seen>>

Ask == /\ phase = "watching" /\ clock < expiry /\ renewing
       /\ ~(HourStop /\ expiry >= Hour)
       /\ clock >= expiry - Before
       /\ phase' = "asking" /\ slept' = FALSE
       /\ seen' = seen \cup (IF last \in {"refused", "signer", "nothing new"} \/ expiry >= Hour
                             THEN {"asked after a stop"} ELSE {})
       /\ UNCHANGED <<clock, expiry, renewing, reason, last>>

\* The wait's own limit fires when the tokens end, unless the computer slept through it.
InTime == clock < expiry
MayAnswer == InTime \/ slept \/ ~GiveUp

Tokens ==
  /\ phase = "asking" /\ MayAnswer
  /\ LET given  == Min(clock + Life, ServiceEnd)
         capped == IF Cap THEN Min(given, Hour) ELSE given
     IN IF Guard /\ ~InTime
        THEN /\ phase' = "ended" /\ reason' = "expired" /\ last' = "late"
             /\ UNCHANGED <<expiry, renewing, seen>>
        ELSE IF ProgressStop /\ capped <= expiry
        THEN /\ phase' = "watching" /\ reason' = "hour" /\ renewing' = FALSE /\ last' = "nothing new"
             /\ UNCHANGED <<expiry, seen>>
        ELSE /\ phase' = "watching" /\ expiry' = capped /\ reason' = "expired"
             /\ last' = IF capped <= expiry THEN "nothing new" ELSE "tokens"
             /\ seen' = seen \cup (IF ~InTime THEN {"revived"} ELSE {})
             /\ UNCHANGED renewing
  /\ UNCHANGED <<clock, slept>>

Refused == /\ phase = "asking" /\ MayAnswer
           /\ phase' = "watching" /\ reason' = "refused" /\ last' = "refused"
           /\ renewing' = ~RefusalStops
           /\ UNCHANGED <<clock, expiry, slept, seen>>

NoAnswer == /\ phase = "asking"
            /\ phase' = "watching" /\ reason' = "unreachable" /\ last' = "unreachable"
            /\ UNCHANGED <<clock, expiry, renewing, slept, seen>>

Signer == /\ phase = "asking" /\ MayAnswer
          /\ reason' = "signer" /\ last' = "signer"
          /\ phase' = IF SignerStops THEN "ended" ELSE "watching"
          /\ UNCHANGED <<clock, expiry, renewing, slept, seen>>

Done == phase = "ended" /\ UNCHANGED vars
Stuck == clock = MaxClock /\ phase # "ended" /\ ~ENABLED (Expire \/ ReachHour \/ Ask \/ Tokens \/ Refused \/ NoAnswer \/ Signer)
         /\ UNCHANGED vars

Next == Tick \/ Sleep \/ Expire \/ ReachHour \/ Ask \/ Tokens \/ Refused \/ NoAnswer \/ Signer \/ Done \/ Stuck
Spec == Init /\ [][Next]_vars

\* The rules.
EndedStaysEnded  == "revived" \notin seen                         \* T-RENEW-1
WithinTheHour    == expiry <= Hour                                \* T-RENEW-2
NothingAfterStop == "asked after a stop" \notin seen              \* T-RENEW-3 and the second half of T-RENEW-5
TrueReason       == phase = "ended" =>                            \* T-RENEW-4
                      /\ reason = "hour" => expiry >= Min(Hour, ServiceEnd)
                      /\ reason = "refused" => last = "refused"
                      /\ reason = "unreachable" => last = "unreachable"
                      /\ reason = "signer" => last = "signer"
                      /\ reason = "expired" => last \in {"none", "tokens", "late"}

\* Reachability: each of these must be broken, or the model never gets there.
NeverHour        == ~(phase = "ended" /\ reason = "hour")
NeverLate        == last # "late"
NeverNothingNew  == last # "nothing new"
NeverRenewedTwice == ~(expiry > 2 * Life)
NeverSleptOut    == ~(phase = "ended" /\ reason = "expired" /\ last = "tokens")
=============================================================================
