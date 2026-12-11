# Intent: addresses-as-configuration

Release: 0.12.0 · Roadmap line: addresses-as-configuration ·
Capability: Hosted identity services

**Problem.** Every address in the lab is written into the code. The authorization
server's own name, Keycloak's, the two gateways' and the two mock servers' are
constants in Python, and the Secure Enclave helper has its own copy of the four
addresses it signs for, in Swift. The same string is often used three ways at
once: a program connects to it, compares it in a security check (who issued a
token, whom a token is for, which address a DPoP proof was made for), and writes
it into tokens. Some addresses are written in up to four places that must agree,
and nothing checks that they do.

That is why the lab's services can only run where `127.0.0.1` reaches all of
them: on one Mac, or on one AWS host behind tunnels
([decision 0001](../../../decisions/0001-one-aws-host-reached-by-tunnels-first.md)).
Putting the identity services and the gateway on separate hosts, which the
roadmap's direction asks for, cannot start until an address is something a lab
is told and not something the code knows.

**Who it is for.** Someone who runs the lab and wants its services somewhere
other than one loopback address; first of all the next task in this direction,
separate hosts.

**Why now.** It is the next step in the roadmap's direction, and the Windows
signing helper, planned after it, is then written once, for configured
addresses.

**Success looks like.** A lab can be given a different set of addresses in one
file, and the whole flow works with them: sign-in, exchange, a model request and
a tool call, with the Secure Enclave helper. A lab that is given nothing behaves
exactly as today. Every check that compares an address still compares it, now
against the configured value.

**Constraints.** This changes accepted security modules (token validation, DPoP,
the signer's list of addresses), so the plan needs the owner's approval and the
task closes with a live run. Three decisions were made by the owner on
2026-12-10, before the spec: the names become configuration and the listeners
stay on loopback; the addresses are given in one file; the helper's list is
compiled in when it is built.
