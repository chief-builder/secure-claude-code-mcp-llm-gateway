# Release record: 0.11.0

What was decided, what proved this release, and how to undo it.

Status: verifying

**Scope.** The five tasks the release was planned with on 2026-12-09, all shipped,
none slipped: `signer-keycloak-endpoint`, `broker-token-refresh`,
`bedrock-rejected-reason`, `signer-invalid-json-close` and
`hardware-proof-nonblocking`. The owner was shown the list on 2026-12-10 and said
to start the release. The release was planned to close with a live run on AWS in
which an interactive session lasts longer than five minutes; that run is part of
the verification below.

**Verification.** In progress.

**Upgrade path.** Not yet exercised.

**Rollback plan.** Not yet written.

**Ship.** Not approved yet.

## Next action

Offline release checks on `main` at `a177274`, then the upgrade path from 0.10.0
in a throwaway clone, then the closing run on AWS with the owner.
