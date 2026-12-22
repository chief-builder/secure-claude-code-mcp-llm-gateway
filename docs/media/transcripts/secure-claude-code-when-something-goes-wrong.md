# Transcript: When something goes wrong

The narration of [`secure-claude-code-when-something-goes-wrong.mp4`](../secure-claude-code-when-something-goes-wrong.mp4), word for word. It describes release 0.19.0.

Most of this lab's code is about saying no. No to a missing token. No to a stale proof. No to a tool a person may not use. This video is about what happens next: how a failure is reported, and how you find the reason.

When a service cannot serve a request, it does the same three things. First, it stops. Nothing goes onward: a request that fails a check is not passed on to the next service. Second, it keeps the reply vague, on purpose. Third, it makes the log exact.

The reply carries a status code, a fixed short message, and a request ID. It does not say which check failed. That would help an attacker who is testing for weak spots.

The log has one line, with a precise event name, and the same request ID. It never holds a token, a key, or a prompt. So the caller learns that the request failed. The person running the service learns why.

The status says what kind of failure it was. 401: no valid credential. 403: valid, but not allowed. 502: the service behind this one gave a bad answer, or none. 503: something this service depends on is unavailable. 504: the service behind this one took too long to answer.

One refusal is not a fault at all. The first request of a session is always answered with a 401, and a nonce. The broker repeats it with a fresh proof. That is normal operation.

A service tells a caller only about problems the caller can fix. If a gateway refuses the broker's credential, the coding tool cannot fix that. It holds no token to renew. So the broker answers 502, and none of the gateway's headers reach the coding tool.

The MCP gateway answers in the formats its protocol defines. A problem with the message itself comes back as a JSON-RPC error, with the caller's call ID. A missing credential gets a 401, and a challenge header. That header says what to ask for, and where the gateway's metadata is. And a tool that ran and failed comes back as a result, marked as an error, for the model to read. A tool that does not exist, and a tool the person may not use, get the same answer.

An example. The signing helper stops because the screen locked. The broker marks the session as over. Nothing is sent to the gateway. The coding tool gets a 503, and a request ID. The log says: signer unavailable. Then the broker stops the coding tool, and says why.

To find out what happened, take the request ID from the failed reply. Search that service's output for it. The event name on that line is the reason. The broker's line also carries the gateway's own ID, so you can follow the request into the gateway's log.

Three limits. Normally, the request ID in the reply leads you to the log line. Two failures have no ID in the reply. One is an error nobody planned for: the caller gets a plain 500. The other is a reply that fails after it has started to stream. For both, you find the log line by the time it happened. And the logs stay on each service's terminal. Nothing collects or keeps them. Tell the caller little. Record the exact reason in the log.
