# Release record: 0.17.0

What was decided, what proved this release, and how to undo it.

Status: verifying

**Scope.** The four tasks the release was planned with on 2026-12-14 are all
shipped, and nothing slipped. The owner asked for the release on 2026-12-15, with
this state in front of them.

| Task | How it ended | Pull request |
|---|---|---|
| `claude-code-release-check` | shipped | 130, 131 |
| `broker-failure-map` | shipped | 132 |
| `broker-timing` | measured, no code change | 133 |
| `broker-failure-reasons` | shipped | 134 |

## Next action

Verify `105dfbb`: a lab made under 0.16.0 and upgraded, with the owner's sign-in.
