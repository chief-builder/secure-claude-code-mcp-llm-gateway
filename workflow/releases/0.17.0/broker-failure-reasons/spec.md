# Spec: broker-failure-reasons

Consumes: [intent.md](intent.md)
Status: **approved** (by the owner, 2026-12-15)

**Behavior.** Whenever the broker ends with `session_failed`, it first prints one
line on standard error:

```text
The broker stopped: <reason>
```

The log line `event=session_failed` and exit code 1 stay as they are. The reason
is always one of the phrases below, written in the code. Nothing is ever put into
a phrase from an error, a file, an option or a server.

| When | The reason says |
|---|---|
| Signing helper | it did not start, or gave no usable key; run it by itself to see its own message |
| Signing helper, built for other addresses | the advice printed today, to build it again |
| Claude Code | it was not found: `claude` is not on the `PATH`, or `--claude` names no program |
| Client key | it was refused: the folder or file is missing, is open to others, is a link, is inside the repository, or holds no RSA key of 2048 bits or more; make a new one |
| A certificate authority file | the file given for one of the four servers is missing or is not a certificate |
| One of the four servers | it gave no answer; is it running? |
| One of the four servers | its certificate has expired; lab certificates last seven days |
| One of the four servers | its certificate is not one the given authority file vouches for, or is for another address |
| One of the four servers | its certificate is not valid yet; check the clock |
| One of the four servers | it did not answer as an HTTPS server |
| One of the four servers | it answered with an error |
| Keycloak | its settings or keys are not what the lab expects |
| Sign-in | the port for the browser's answer is in use |
| Sign-in | the browser could not be opened |
| Sign-in | it was not finished within five minutes |
| Sign-in | it was refused, or Keycloak's reply failed a check |
| Sign-in or token exchange | the signing helper did not sign |
| Sign-in, no refresh token | the advice printed today, to start Keycloak again |
| Token exchange | the authorization server refused it, or the token it gave failed a check |
| Checking the tokens | the authorization server's keys could not be fetched, or are not what the lab expects |
| Before Claude Code | the session's private folder could not be made |
| Before Claude Code | the tokens had expired already |
| Local listener | it did not start, or stopped during the session |
| Claude Code | it could not be started |
| Claude Code | it did not finish a fixed prompt in time |
| End of the session | clearing up after the session did not finish |
| Anything else | an error the broker does not expect, and the stage it happened in |

Five rows were added while building, because no other phrase would have been true:
the authorization server's keys, the private folder, tokens that had expired, and,
after the verifier's findings, a certificate that is not valid yet and a server
that does not speak HTTPS.

When the clearing-up after a failure fails as well, the line names the first
failure.

The four servers are Keycloak, the authorization server, the model gateway and
the MCP gateway; each is named. The two cases that print advice today keep it and
get no second line.

An error of a kind `main` does not name ends today in a Python traceback and no
`session_failed`. It will end like every other failure, with the last row's
phrase. This takes in the backlog line `broker-unnamed-errors`.

**Scope.** The broker; the sign-in code in `components/oauth-lab/login.py`, which
today drops why a sign-in failed; and the pages that say the broker gives no
reason: `docs/broker-failure-points.md`, `docs/concepts/broker-failure-map.md`
with its diagram, `docs/quickstart.md`, `docs/other-addresses.md`,
`deploy/aws/README-windows.md`, the broker's README and the pitfall in
`workflow/PROJECT.md`.

**Non-goals.**

- Saying which rule the client key broke. One phrase names them all, and the
  advice is the same for each: make a new key.
- Passing on what the signing helper prints. The phrase says how to see it.
- A signing helper that dies during a session still ends as `session_cancelled`,
  exit 130. That changes an outcome, not a message, and stays on the backlog as
  `broker-helper-death-exit-code`.
- A slow listener still turns a good session into a failure
  (`broker-slow-listener-fails-session`); now it at least says so.
- Failures of one request during a session: they already have an event name.
- A switch to show the traceback. Accepted loss: the stage is named instead.

**Other requirements.** No secret can be printed. The line is chosen by the stage
the broker was in and by the type of the error, never by its text. One message
changes outside the broker: the stand-alone sign-in program
(`component_02a_login_failed`) names the failed check where it now says "Login
denied or token validation failed"; those messages are fixed words too.

**Acceptance criteria.**

- [ ] Each row of the table is caused in a test through `main`, or through the
      function that raises it where `main` cannot reach it; the test expects its
      exact phrase, `session_failed` and exit 1.
- [ ] A test puts a marker text into the errors, the paths, the options and the
      servers' replies, and the marker appears nowhere in the output.
- [ ] A test shows every reason the broker can print is in the fixed list.
- [ ] The certificate rows are tested with real HTTPS servers on loopback.
- [ ] Every existing test of a refusal passes unchanged, except where it expects
      a message this spec changes.
- [ ] Deliberate mistakes are added (the error's text printed; an unexpected error
      let through; one server named as another) and each is caught; the whole list
      is rerun.
- [ ] On the owner's Mac the real broker is run with a refused key, with Keycloak
      down and with a certificate authority file missing: three different lines.
- [ ] No page says any longer that the broker gives no reason.

**Tried before writing this.** Whether the causes can be told apart by type alone:
yes. With real HTTPS servers on loopback, an expired certificate, one from another
authority, one for another address and a server that is not there each leave a
different type or code under the error, with both of the broker's clients:
`SSLCertVerificationError` with code 10, 20 and 64, and `ConnectionRefusedError`.
A missing authority file is a `FileNotFoundError`, a broken one an `SSLError`.

**Open questions.** None beyond the approval.
