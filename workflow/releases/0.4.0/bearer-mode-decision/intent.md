# Intent: bearer-mode-decision

Date: 2026-11-29
Playbook: feature
Roadmap line: bearer-mode-decision (capability: Sender-constrained access)

**What is wanted.** Bearer mode stays in the lab, but only for someone who asks
for it by name. The authorization server and the model gateway refuse to start
until they are told which mode to run in: DPoP, by giving the DPoP options, or
Bearer, by giving a new `--allow-bearer` option.

**Why.** The two services each run in one of two modes. In DPoP mode a token is
tied to a key and is useless to someone who copies it. In Bearer mode a token
works for whoever holds it. Today the mode is decided by whether the DPoP options
are present, so a reader who forgets `--dpop-nonce-key`, or copies half a command,
gets a working lab that issues and accepts tokens anyone could replay, with
nothing saying so. The project exists to show sender-constrained tokens; its
unprotected mode should not be the one you get by omission.

**The decision.** The owner raised the question on 2026-11-27 with three options:
keep Bearer mode as it is, require an explicit option to run in it, or remove it.
On 2026-11-29 the owner chose the explicit option. Removing the mode would have
meant rewriting about 26 tests of accepted security code and losing the runnable
"without the protection" half of the comparison in
`docs/concepts/tokens-and-modes.md`. Keeping it as it is leaves the problem.

**Why now.** It is the last task of 0.4.0. The MCP gateway, the Bedrock backend
and the broker already work only with DPoP; the model path is the one place left
where the unprotected mode is the default.

**Who it is for.** Readers running the lab from the READMEs, who should never be
in Bearer mode without having typed the word.

**Done looks like.** Starting either service without DPoP options and without
`--allow-bearer` fails at once with a message naming both choices. With
`--allow-bearer`, the Bearer-mode probes pass as they do today. The quickstart,
which uses DPoP, is unchanged.

**Constraints.** This changes how the DPoP requirement is switched on in accepted
security code. The plan needs approval, the task shows the new check is really
tested, and it ends with a live lab run. Token validation, proof checking and
replay protection themselves are not touched.
