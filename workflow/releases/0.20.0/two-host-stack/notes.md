# Notes: two-host-stack

## Decisions made in flight

- 2026-12-25. The task's work is on branch `two-host-stack`, in a working copy
  of its own under `.claude/worktrees/two-host-stack`, so that the shared
  checkout stays on `main`.
- The trial is written before the spec is approved, on the spec's three
  recommended answers, because the roadmap line says the task starts with it.
  Another answer changes the trial first. Decided on the owner's behalf.

## Discoveries

Read in AWS's pages on 2026-12-25, not tried:

- A wait condition's `Data` attribute is JSON text, a name and a value:
  `{"pieces":"..."}`. The name is the signal's ID.
- No size limit is given for a signal's data. A host's start-up data is limited
  to 16 KB before base64. The two pieces together are under 2 KB.
- `cfn-signal` sends to a wait condition with no credentials:
  `cfn-signal --id NAME --data TEXT 'URL'`; `--exit-code N` sends failure for
  a number other than 0.
- `Fn::Sub` allows `Fn::Base64` and `Fn::GetAtt` in its list of values, which
  is how the message can reach a start-up script as base64.
- A host given `PrivateIpAddress` cannot also be given a network interface of
  its own. AWS's page does not say whether such a host still gets a public
  address in a default subnet; the trial asks.

- 2026-12-26. The trial ran and answered yes to all four questions
  ([result](trial/README.md#result)). The spec stands as approved and the
  operator policy needs no change.

## Next action

`plan.md` is written and waits for the owner's approval; nothing is built
before it. Also ask the owner to confirm that the trial's stack is deleted and
the three checks printed nothing. After approval, start at the plan's unit 2.
