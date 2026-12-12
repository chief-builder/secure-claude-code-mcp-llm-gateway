# ADR-0006: Windows laptops run the laptop side natively, against the AWS host

Date: 2026-12-12
Status: **accepted**

**Context.** The lab's laptop side (Claude Code, the broker and the signing
helper) runs on macOS only. The owner wants it to guide an enterprise whose
laptops are a mix of Macs and Windows machines. Three things had to be chosen
before any task could be written: what "Windows" means, where the server side
runs for a Windows laptop, and in what order to build. The owner has a real
Windows 11 machine with a TPM 2.0 chip for the live runs.

What is Mac-only or Unix-only today, found by reading the code on 2026-12-12:

- The signing helper is Swift and uses the Secure Enclave
  (`components/broker/native`).
- The broker (`components/broker/broker.py`) saves and restores the terminal
  with `termios`, stops Claude Code by process group (`os.killpg`,
  `start_new_session`), handles `SIGTERM` through the event loop, and checks the
  client key's owner and mode with `os.getuid`, `O_NOFOLLOW` and `dir_fd`.
- The broker's helper client (`components/broker/hardware_signer.py`) waits on
  the helper's pipe with `selectors`, which on Windows works for sockets only.
- `lab_exchange.py init-client`, which makes a laptop's client key, checks owner
  and mode the same Unix way.

**Decision.** Windows means native Windows: the broker under Windows Python,
started from PowerShell, with the DPoP key held in the machine's Trusted
Platform Module (TPM). A Windows laptop uses the server side on the AWS host
(`deploy/aws`) through SSH tunnels, as a second Mac does. The broker with the
software key is built first; the TPM helper follows as its own task.

**Alternatives considered.**

- *Windows Subsystem for Linux.* The broker would run unchanged, but the key
  would be a software key, the weaker of the lab's two profiles, and it is not
  what a managed Windows laptop runs.
- *The whole lab locally on Windows.* Every service's file checks and every
  README block would need a Windows form, about twice the work, for an
  arrangement the Mac already shows.
- *The TPM helper first, or both in one task.* The helper cannot be tried end to
  end until the broker runs on Windows, and one task for both is a large unit of
  key-handling code under one plan.

**Consequences.**

- No server code changes. The server side on Windows is not supported and is not
  planned.
- A Windows laptop needs an AWS host to do anything. There is no all-local
  Windows lab, so every Windows live run costs AWS time and needs the owner to
  run the AWS commands.
- The broker gains code that differs by operating system, in its local boundary
  and its key handling. Each such task needs an approved plan, and its checks
  must be shown able to fail on Windows as well as on the Mac.
- CI gains a Windows runner. It has no TPM to rely on, so the hardware tests
  will skip there as they do without the Secure Enclave, and a green run will
  not cover them.
- File protection on Windows is by access control list, not by owner and mode.
  "Only this user can read the client key" has to be stated and checked again in
  Windows terms; it is not a translation of the Unix check.
- What the TPM gives is close to what the Secure Enclave gives: the key cannot
  be copied, and that does not decide who may use it. The helper's task says
  where the two differ.
