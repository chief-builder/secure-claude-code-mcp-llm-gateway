# Intent: windows-tpm-helper

Release: 0.15.0 · Roadmap line: `windows-tpm-helper` ·
Capability: Windows laptops

**Problem.** Since 0.14.0 the laptop side of the lab runs on Windows 11, but only
with the software DPoP key: a private key that lives in the broker's memory and can
be read out of it by anything running as the same user. On a Mac the lab also shows
the stronger arrangement, a key made inside the Secure Enclave that cannot be
copied off the machine. On Windows the broker refuses `--secure-signer` outright,
so an engineer or security architect whose laptops are Windows machines sees the
weaker of the lab's two profiles and nothing of what the stronger one asks of
Windows. Nearly every managed Windows 11 laptop has the part that could hold such
a key, a Trusted Platform Module (TPM).

**Why now.** The owner chose it as the theme of 0.15.0 on 2026-12-13.
[Decision 0006](../../../decisions/0006-windows-laptops-run-natively-against-the-aws-host.md)
put it second, after the broker ran on Windows, because it could not be tried end
to end before that; 0.14.0 removed that obstacle.

**Success looks like.** On a Windows 11 laptop a person builds a signing helper
with a compiler Windows already has, starts the broker with `--secure-signer`, and
a session works as it does with the software key: sign-in, token exchange, a model
request, a tool call, renewal. The session's private key is made in the TPM and
never exists outside it. Locking the screen ends the session, as on a Mac. A page
says plainly where a TPM-held key gives less or more than a Secure Enclave one. A
Mac's lab, with either key, works exactly as before.

**Constraints.** The helper is C#, built with the compiler that ships with Windows
(the owner's choice on 2026-12-13), so a reader installs nothing. It speaks the
line protocol the Secure Enclave helper speaks; the broker's client for the two is
one piece of code. No server code changes. CI's Windows machines cannot be relied
on to have a TPM. The live run needs the owner at the Windows laptop, costs AWS
time, and the owner runs every AWS command. The plan needs the owner's approval:
this is key-handling code.
