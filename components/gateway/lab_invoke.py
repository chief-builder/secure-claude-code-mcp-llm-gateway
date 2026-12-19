"""Invoke the lab gateway through Component 3 browser sign-in and exchange."""

import argparse
import json
import secrets
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import lab_addresses
from gateway import CLIENT, ENDPOINT as GATEWAY, ISSUER, SCOPE, TARGET
from dpop import encode, token_hash, thumbprint
from exchange import ASSERTION, ASSERTION_TYPE, GRANT
from foundation import CANDIDATE, MCP_RESOURCE, MCP_SCOPE, public_jwk
from lab_exchange import ExchangeLogin, LoginError, login, tls_client

MCP_VERSION = "2026-07-28"
REQUEST = {"model": "synthetic-lab", "max_tokens": 32,
           "messages": [{"role": "user", "content": "Return the synthetic lab response."}]}


class ProofClient:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        public = self.key.public_key().public_numbers()
        self.jwk = {"kty": "EC", "crv": "P-256", "x": encode(public.x.to_bytes(32, "big")),
                    "y": encode(public.y.to_bytes(32, "big"))}
        self.jkt = thumbprint(self.jwk)
        self.nonces = {}

    def sign(self, endpoint, token=None):
        claims = {"htm": "POST", "htu": endpoint, "iat": int(time.time()),
                  "jti": secrets.token_urlsafe(24)}
        if endpoint in self.nonces:
            claims["nonce"] = self.nonces[endpoint]
        if token is not None:
            claims["ath"] = token_hash(token)
        return jwt.encode(claims, self.key, algorithm="ES256",
                          headers={"typ": "dpop+jwt", "jwk": self.jwk})

    def remember_nonce(self, endpoint, response):
        values = response.headers.get_list("dpop-nonce")
        if len(values) != 1 or not values[0] or len(values[0]) > 256 or "," in values[0]:
            raise ValueError("Invalid nonce challenge")
        self.nonces[endpoint] = values[0]


def exchange_token(args, subject, proof, *, signing_key=None, mcp=False):
    endpoint = ISSUER + "/token"
    key = signing_key
    if key is None:
        key = serialization.load_pem_private_key((args.client_dir / "assertion.key").read_bytes(), None)
    kid = public_jwk(key.public_key())["kid"]
    with tls_client(args.as_ca) as authority:
        for attempt in range(2):
            now = int(time.time())
            assertion = jwt.encode(
                {"iss": CLIENT, "sub": CLIENT, "aud": ISSUER, "iat": now,
                 "exp": now + 30, "jti": secrets.token_urlsafe(24)},
                key, algorithm="RS256", headers={"kid": kid, "typ": ASSERTION_TYPE},
            )
            headers = {"DPoP": proof.sign(endpoint)} if proof is not None else {}
            response = authority.post(endpoint, headers=headers, data={
                "grant_type": GRANT, "subject_token": subject,
                "subject_token_type": CANDIDATE["subject_token_type"],
                **({"resource": MCP_RESOURCE, "scope": MCP_SCOPE} if mcp
                   else {"audience": TARGET, "scope": SCOPE}),
                "client_assertion_type": ASSERTION, "client_assertion": assertion,
            })
            if (proof is not None and attempt == 0 and response.status_code == 400
                    and response.json().get("error") == "use_dpop_nonce"):
                proof.remember_nonce(endpoint, response)
                continue
            result = response.raise_for_status().json()
            token = result["access_token"]
            if proof is not None:
                if result.get("token_type") != "DPoP":
                    raise ValueError("Expected a DPoP access token")
                keys = authority.get(ISSUER + "/jwks").raise_for_status().json()["keys"]
                header = jwt.get_unverified_header(token)
                jwk, = [entry for entry in keys if entry["kid"] == header["kid"]]
                audience, scope = (MCP_RESOURCE, MCP_SCOPE) if mcp else (TARGET, SCOPE)
                claims = jwt.decode(token, jwt.PyJWK.from_dict(jwk).key, algorithms=["RS256"],
                                    audience=audience, issuer=ISSUER)
                # The library accepts a list containing the audience; require it alone.
                if (claims["aud"] != audience or claims.get("cnf") != {"jkt": proof.jkt}
                        or claims.get("scope") != scope):
                    raise ValueError("Unexpected access token audience, binding or scope")
            return token


@contextmanager
def invoke(client, token, payload, proof):
    for attempt in range(2):
        headers = {"authorization": f"DPoP {token}" if proof is not None else f"Bearer {token}"}
        if proof is not None:
            headers["DPoP"] = proof.sign(GATEWAY, token)
        with client.stream("POST", GATEWAY, headers=headers, json=payload) as response:
            if (proof is not None and attempt == 0 and response.status_code == 401
                    and response.headers.get("www-authenticate") == 'DPoP error="use_dpop_nonce"'):
                proof.remember_nonce(GATEWAY, response)
                continue
            yield response.raise_for_status()
            return


def mcp_call(client, token, proof, method, params=None, name=None):
    """One MCP request, revision 2026-07-28, answering the gateway's first nonce challenge."""
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": {**(params or {}), "_meta": {
        "io.modelcontextprotocol/protocolVersion": MCP_VERSION,
        "io.modelcontextprotocol/clientCapabilities": {}}}}
    for attempt in range(2):
        headers = {"authorization": f"DPoP {token}", "DPoP": proof.sign(MCP_RESOURCE, token),
                   "MCP-Protocol-Version": MCP_VERSION, "Mcp-Method": method,
                   **({"Mcp-Name": name} if name else {})}
        response = client.post(MCP_RESOURCE, json=body, headers=headers)
        if (attempt == 0 and response.status_code == 401
                and response.headers.get("www-authenticate", "").startswith('DPoP error="use_dpop_nonce"')):
            proof.remember_nonce(MCP_RESOURCE, response)
            continue
        return response.raise_for_status().json()


def mcp_probe(client, token, proof):
    """The lab policy allows lab_echo and hides lab_add; check the gateway shows exactly that.

    A lab that has added GitHub's server lists its tools after the mock's. They are
    not called here: this client checks the lab's own tools.
    """
    discovered = mcp_call(client, token, proof, "server/discover")["result"]
    if set(discovered["capabilities"]) != {"tools"}:
        raise ValueError("MCP gateway offers more than tools")
    listed = mcp_call(client, token, proof, "tools/list")["result"]
    names = [tool["name"] for tool in listed["tools"]]
    if names[:1] != ["lab_echo"] or "lab_add" in names or listed["cacheScope"] != "private":
        raise ValueError("Unexpected MCP tool list")
    echoed = mcp_call(client, token, proof, "tools/call",
                      {"name": "lab_echo", "arguments": {"text": "MCP_OK"}}, "lab_echo")
    if echoed["result"]["content"] != [{"type": "text", "text": "MCP_OK"}]:
        raise ValueError("Unexpected MCP tool result")
    hidden = mcp_call(client, token, proof, "tools/call",
                      {"name": "lab_add", "arguments": {"a": 1, "b": 2}}, "lab_add")
    if hidden.get("error") != {"code": -32602, "message": "Unknown tool"}:
        raise ValueError("MCP gateway did not refuse a hidden tool")


# For the Bedrock backend: a reply that a stop sequence must cut short. The model is
# asked to count past a digit it is told to stop at.
STOP_AT = "5"
STOP_REQUEST = {"model": "lab-claude-text", "max_tokens": 64, "stop_sequences": [STOP_AT],
                "messages": [{"role": "user", "content": "Count from 1 to 10. Write only the digits, "
                              "separated by commas, on one line."}]}


def plain_outcome(reply):
    """From an ordinary reply: why it stopped, the sequence it names, and its text."""
    text = "".join(block.get("text", "") for block in reply["content"] if block.get("type") == "text")
    return reply.get("stop_reason"), reply.get("stop_sequence"), text


def stream_outcome(lines):
    """The same three facts from a streamed reply. A stream that does not finish has no outcome."""
    reason = sequence = None
    text, finished = "", False
    for line in lines:
        if not line.startswith("data: "):
            continue
        event = json.loads(line[6:])
        if event.get("type") == "content_block_delta":
            text += event["delta"].get("text", "")
        elif event.get("type") == "message_delta":
            reason, sequence = event["delta"].get("stop_reason"), event["delta"].get("stop_sequence")
        finished |= event.get("type") == "message_stop"
    return (reason, sequence, text) if finished else (None, None, text)


def stopped_as_asked(outcome):
    """The reply says a stop sequence matched, names ours, and its text ends before it."""
    reason, sequence, text = outcome
    return reason == "stop_sequence" and sequence == STOP_AT and bool(text.strip()) and STOP_AT not in text


def stop_sequence_check(client, token, proof):
    """Ask twice, plain and streamed. Print what each reply said about stopping; never its text."""
    def report(name, outcome):
        # As soon as each reply is in, so the first is on record if the second request fails.
        print(f"{name}: stop_reason={outcome[0]} stop_sequence={outcome[1]} "
              f"text_ends_before_it={bool(outcome[2].strip()) and STOP_AT not in outcome[2]}", flush=True)
        return stopped_as_asked(outcome)

    with invoke(client, token, STOP_REQUEST, proof) as response:
        plain = report("plain", plain_outcome(json.loads(response.read())))
    with invoke(client, token, {**STOP_REQUEST, "stream": True}, proof) as response:
        streamed = report("streamed", stream_outcome(response.iter_lines()))
    return plain and streamed


# For the Bedrock backend on a route with tool use: the model is offered one tool and
# asked for something only the tool can do. Nothing is called; the check is what the
# model's request for a call looks like when it arrives.
TOOL_WORD = "LAB_TOOL_CALL"
PIECE_LIMIT = 1000
STOP_REASONS = ("tool_use", "end_turn", "max_tokens", "stop_sequence", None)
TOOL_REQUEST = {"model": "lab-claude-text", "max_tokens": 128,
                "tools": [{"name": "lab_echo", "description": "Return the text it is given.",
                           "input_schema": {"type": "object", "properties": {"text": {"type": "string"}},
                                            "required": ["text"]}}],
                "messages": [{"role": "user", "content": f"Echo the text {TOOL_WORD} with the tool you have "
                              "been given."}]}


def plain_call(reply):
    """From an ordinary reply: why it stopped, and the name and input of the first call in it."""
    calls = [block for block in reply["content"] if block.get("type") == "tool_use"]
    return (reply.get("stop_reason"), *((calls[0].get("name"), calls[0].get("input")) if calls else (None, None)))


def stream_call(lines):
    """The same three facts from a streamed reply. A stream that does not finish has no outcome."""
    reason = name = block = None
    pieces, finished = None, False
    for line in lines:
        if not line.startswith("data: "):
            continue
        event = json.loads(line[6:])
        if event.get("type") == "content_block_start" and event["content_block"].get("type") == "tool_use":
            if pieces is None:
                # The first call is the one judged; a reply may hold more.
                name, pieces, block = event["content_block"].get("name"), [], event.get("index")
        elif event.get("type") == "content_block_delta" and event["delta"].get("type") == "input_json_delta":
            if pieces is not None and event.get("index") == block and len(pieces) < PIECE_LIMIT:
                pieces.append(event["delta"].get("partial_json", ""))
        elif event.get("type") == "message_delta":
            reason = event["delta"].get("stop_reason")
        finished |= event.get("type") == "message_stop"
    if not finished:
        return None, None, None
    try:
        return reason, name, None if pieces is None else json.loads("".join(pieces) or "{}")
    except ValueError:
        return reason, name, None


def called_as_asked(outcome):
    """The model stopped to wait for the tool, named ours, and gave it the word in an object."""
    reason, name, given = outcome
    return reason == "tool_use" and name == "lab_echo" and isinstance(given, dict) and given.get("text") == TOOL_WORD


def tool_check(client, token, proof):
    """Ask twice, plain and streamed. Print the facts of each reply; never the model's own words."""
    def report(name, outcome):
        # Only words from fixed lists are printed, whatever the reply holds.
        safe = outcome[1] if outcome[1] in ("lab_echo", None) else "another"
        reason = outcome[0] if isinstance(outcome[0], (str, type(None))) and outcome[0] in STOP_REASONS else "another"
        print(f"{name}: stop_reason={reason} tool={safe} "
              f"input_holds_the_word={isinstance(outcome[2], dict) and outcome[2].get('text') == TOOL_WORD}",
              flush=True)
        return called_as_asked(outcome)

    with invoke(client, token, TOOL_REQUEST, proof) as response:
        plain = report("plain", plain_call(json.loads(response.read())))
    with invoke(client, token, {**TOOL_REQUEST, "stream": True}, proof) as response:
        streamed = report("streamed", stream_call(response.iter_lines()))
    return plain and streamed


def probe(args):
    # In Bearer mode there is no session key, and the sign-in makes a key of its own.
    proof = ProofClient() if args.dpop else None
    with tls_client(args.keycloak_ca) as keycloak_client:
        keycloak = ExchangeLogin(keycloak_client, proof)
        login(keycloak)
    token = exchange_token(args, keycloak.subject_token, proof)
    if args.stop_sequence_check:
        with tls_client(args.gateway_ca) as client:
            return stop_sequence_check(client, token, proof)
    if getattr(args, "tool_check", False):
        with tls_client(args.gateway_ca) as client:
            return tool_check(client, token, proof)
    mcp_token = None
    if args.mcp:
        # The same sign-in yields one token per target. Ask straight away: the
        # authorization server accepts a sign-in token only while it is fresh.
        mcp_token = exchange_token(args, keycloak.subject_token, proof, mcp=True)
    with tls_client(args.gateway_ca) as client:
        with invoke(client, token, REQUEST, proof) as response:
            result = response.read()
            if not any("MOCK_OK" in block.get("text", "")
                       for block in json.loads(result)["content"]):
                raise ValueError("Unexpected mock JSON result")

        found_text = completed = False
        with invoke(client, token, {**REQUEST, "stream": True}, proof) as response:
            if not response.headers.get("content-type", "").startswith("text/event-stream"):
                raise ValueError("Unexpected mock SSE type")
            for line in response.iter_lines():
                if line.startswith("data: "):
                    event = json.loads(line[6:])
                    found_text |= "MOCK_OK" in event.get("delta", {}).get("text", "")
                    completed |= event.get("type") == "message_stop"
        if not (found_text and completed):
            raise ValueError("Incomplete mock stream")

        if mcp_token is not None:
            # The model gateway must refuse a token issued for the MCP gateway. Check the
            # token is still within its lifetime, so the refusal is not for expiry.
            expiry = jwt.decode(mcp_token, options={"verify_signature": False})["exp"]
            if expiry - time.time() < 30:
                raise ValueError("MCP token too close to expiry to test the refusal")
            refused = client.post(GATEWAY, json=REQUEST, headers={
                "authorization": f"DPoP {mcp_token}", "DPoP": proof.sign(GATEWAY, mcp_token)})
            if (refused.status_code != 401
                    or refused.headers.get("www-authenticate") != 'DPoP error="invalid_token"'):
                raise ValueError("Model gateway accepted an MCP token")
    if args.mcp_gateway_ca is not None:
        with tls_client(args.mcp_gateway_ca) as client:
            mcp_probe(client, mcp_token, proof)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    lab_addresses.option(parser)
    parser.add_argument("client_dir", type=Path)
    parser.add_argument("--keycloak-ca", required=True)
    parser.add_argument("--as-ca", required=True)
    parser.add_argument("--gateway-ca", required=True)
    parser.add_argument("--dpop", action="store_true")
    parser.add_argument("--mcp", action="store_true",
                        help="Also obtain an MCP token and check the model gateway refuses it")
    parser.add_argument("--mcp-gateway-ca",
                        help="Also use the MCP token at the MCP gateway; requires --mcp")
    parser.add_argument("--stop-sequence-check", action="store_true",
                        help="With the Bedrock backend: check that a matched stop sequence is reported")
    parser.add_argument("--tool-check", action="store_true",
                        help="With the Bedrock backend and a route with tool use: check that a model's "
                             "request for a tool call arrives, plain and streamed")
    args = parser.parse_args()
    if args.stop_sequence_check and (not args.dpop or args.mcp):
        parser.error("--stop-sequence-check requires --dpop and cannot be combined with --mcp")
    if args.tool_check and (not args.dpop or args.mcp or args.stop_sequence_check):
        parser.error("--tool-check requires --dpop and cannot be combined with --mcp or --stop-sequence-check")
    check = "tool_check" if args.tool_check else "stop_sequence_check" if args.stop_sequence_check else None
    if args.mcp and not args.dpop:
        parser.error("--mcp requires --dpop")
    if args.mcp_gateway_ca is not None and not args.mcp:
        parser.error("--mcp-gateway-ca requires --mcp")
    try:
        stopped = probe(args)
    except (httpx.HTTPError, jwt.PyJWTError, LoginError, OSError, ValueError, TypeError,
            KeyError, AttributeError, RecursionError):
        if check:
            # A request that did not complete: refused, throttled, or not a reply at all.
            print(f"{check}_failed: a request did not complete", file=sys.stderr)
        else:
            print("component_05_failed" if args.dpop else "component_04_failed", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    if check:
        print(f"{check}_succeeded" if stopped else f"{check}_failed",
              file=sys.stdout if stopped else sys.stderr)
        return 0 if stopped else 1
    print("component_05_succeeded" if args.dpop else "component_04_succeeded")
    if args.mcp:
        print("mcp_token_succeeded")
    if args.mcp_gateway_ca is not None:
        print("mcp_gateway_succeeded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
