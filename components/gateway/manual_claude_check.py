"""Offline CLI compatibility check using the shared synthetic fixtures.

With no option it checks the text-only Bedrock profile. With --mcp it checks MCP
mode: the real `claude` program through the broker, both gateways, the mock model,
the mock tool server and a stand-in for GitHub's tool server, all in this process,
with no Keycloak and no internet. With --bedrock-mcp it checks MCP mode with the
Bedrock adapter in place of the mock model, a stand-in for Bedrock that answers
with a tool call and then with the tool's result, and the mock tool server alone.
Each takes --addresses FILE, as the lab's programs do.
"""

import argparse
import asyncio
import contextlib
import importlib
import io
import json
import logging
import os
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path

import certifi
import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

import broker
import gateway
import lab_addresses
import mcp_gateway
import mock_mcp
from foundation import MCP_RESOURCE, MCP_SCOPE, public_jwk
from lab_fixtures import Client, GitHubStandIn, Stream, events, reply, routes, tool_events

LOG = logging.getLogger("uvicorn.error")


async def check(claude):
    print("Using offline signing metadata and synthetic Converse responses", flush=True)
    proof = broker.ProofClient()
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = public_jwk(key.public_key())
    now = int(time.time())
    token = jwt.encode({
        "iss": gateway.ISSUER, "aud": gateway.TARGET, "sub": "synthetic-cli-check",
        "client_id": gateway.CLIENT, "scope": gateway.SCOPE,
        "iat": now, "exp": now + 120, "jti": secrets.token_urlsafe(24),
        "cnf": {"jkt": proof.jkt},
    }, key, algorithm="RS256", headers={"typ": "at+jwt", "kid": jwk["kid"]})

    def trust(request):
        if str(request.url) == gateway.DISCOVERY:
            return reply({"issuer": gateway.ISSUER, "jwks_uri": gateway.JWKS,
                          "dpop_signing_alg_values_supported": ["ES256"]})
        assert str(request.url) == gateway.JWKS
        return reply({"keys": [jwk]})

    calls = []

    def sdk(region):
        fixture = Client()
        calls.append(fixture)
        return fixture

    with tempfile.TemporaryDirectory(prefix="offline-claude-") as directory:
        directory = Path(directory)
        directory.chmod(0o700)
        nonce = directory / "nonce.key"
        nonce.write_bytes(secrets.token_bytes(32))
        nonce.chmod(0o600)
        app = gateway.create_app(
            certifi.where(), "", trust_transport=httpx.MockTransport(trust),
            dpop_nonce_key=nonce, dpop_replay_dir=directory,
            bedrock_routes=routes(max_output_tokens=broker.PROFILE_OUTPUT_TOKENS), bedrock_client_factory=sdk,
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         trust_env=False) as upstream:
                async with asyncio.timeout(15):
                    code = await broker.launch(claude, "lab-claude-text",
                                               broker.Session(token, proof, now + 120),
                                               upstream, text_only=True)
                if code != 0 or not any(client.calls for client in calls):
                    raise ValueError("CLI did not complete a supported Converse invocation")
    print("Offline Claude Code adapter check passed")


class ToolCallingClient(Client):
    """A stand-in for Bedrock: offered the tool it calls it, and given a result it repeats it."""

    def converse_stream(self, **args):
        last = args["messages"][-1]["content"][0]
        if "toolResult" in last:
            self.events = Stream(events())
            self.events.values[1]["contentBlockDelta"]["delta"]["text"] = "BEDROCK_TOOL_OK — lab_echo returned: "
            self.events.values[2]["contentBlockDelta"]["delta"]["text"] = last["toolResult"]["content"][0]["text"]
        elif "toolConfig" in args:
            self.events = Stream(tool_events(pieces=('{"text": "LAB', '_TOOL_CALL"}')))
        return super().converse_stream(**args)


async def check_mcp(claude, with_bedrock=False):
    print("Using offline signing metadata, the", "Bedrock adapter with a stand-in for Bedrock and the mock tool server"
          if with_bedrock else "mock model, the mock tool server and a stand-in for GitHub's", flush=True)
    secret = secrets.token_urlsafe(32)
    os.environ["MOCK_LLM_TOKEN"] = secret
    sys.path.insert(0, str(broker.REPO / "components" / "mock-llm"))
    mock_model = importlib.import_module("app.main").app
    proof = broker.ProofClient()
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = public_jwk(key.public_key())
    now = int(time.time())
    subject = "synthetic-cli-check"

    def token(audience, scope):
        return jwt.encode({
            "iss": gateway.ISSUER, "aud": audience, "sub": subject, "client_id": gateway.CLIENT,
            "scope": scope, "iat": now, "exp": now + 120, "jti": secrets.token_urlsafe(24),
            "cnf": {"jkt": proof.jkt},
        }, key, algorithm="RS256", headers={"typ": "at+jwt", "kid": jwk["kid"]})

    def trust(request):
        if str(request.url) == gateway.DISCOVERY:
            return reply({"issuer": gateway.ISSUER, "jwks_uri": gateway.JWKS,
                          "dpop_signing_alg_values_supported": ["ES256"]})
        assert str(request.url) == gateway.JWKS
        return reply({"keys": [jwk]})

    with tempfile.TemporaryDirectory(prefix="offline-claude-") as directory:
        directory = Path(directory)
        directory.chmod(0o700)
        nonce = directory / "nonce.key"
        nonce.write_bytes(secrets.token_bytes(32))
        nonce.chmod(0o600)
        options = {"trust_transport": httpx.MockTransport(trust), "dpop_nonce_key": nonce,
                   "dpop_replay_dir": directory}
        tool_server = mock_mcp.create_app(secret)
        calls = []

        def sdk(region):
            calls.append(ToolCallingClient())
            return calls[-1]

        if with_bedrock:
            model_app = gateway.create_app(certifi.where(), "", bedrock_routes=routes(tool_use=True, max_output_tokens=broker.PROFILE_OUTPUT_TOKENS),
                                           bedrock_client_factory=sdk, **options)
        else:
            model_app = gateway.create_app(certifi.where(), secret,
                                           mock_transport=httpx.ASGITransport(app=mock_model), **options)
        # The synthetic user may use lab_echo; lab_add exists on the tool server and is hidden.
        # With the mock model the user also has one of GitHub's tools, and a made-up token
        # for it; GitHub's other tools are hidden in the same way.
        github_token = "github_pat_" + secrets.token_hex(20)
        github = GitHubStandIn([github_token])
        owners, allowed = {"lab_echo": "mock", "lab_add": "mock"}, {"lab_echo"}
        if not with_bedrock:
            owners.update(get_file_contents="github", list_commits="github")
            allowed.add("get_file_contents")
        tools_app = mcp_gateway.create_app(
            certifi.where(), secret, mcp_gateway.ToolPolicy(owners, {subject: frozenset(allowed)}),
            github_tokens={subject: github_token}, upstream_transport=httpx.ASGITransport(app=tool_server),
            github_transport=httpx.MockTransport(github), **options)
        async with (tool_server.router.lifespan_context(tool_server),
                    model_app.router.lifespan_context(model_app),
                    tools_app.router.lifespan_context(tools_app),
                    httpx.AsyncClient(transport=httpx.ASGITransport(app=model_app), trust_env=False) as model,
                    httpx.AsyncClient(transport=httpx.ASGITransport(app=tools_app), trust_env=False) as tools):
            session = broker.Session(token(gateway.TARGET, gateway.SCOPE), proof, now + 120,
                                     mcp_token=token(MCP_RESOURCE, MCP_SCOPE))
            printed = io.StringIO()
            async with asyncio.timeout(60):
                with contextlib.redirect_stdout(printed):
                    code = await broker.launch(claude, "lab-claude-text" if with_bedrock else "sonnet", session,
                                               model, text_only=with_bedrock, mcp_gateway=tools)
    print(printed.getvalue(), end="")
    expected = ["MCP tools: mcp__lab__lab_echo", 'BEDROCK_TOOL_OK — lab_echo returned: {"result":"LAB_TOOL_CALL"}']
    if not with_bedrock:
        expected = ["MCP tools: mcp__lab__get_file_contents, mcp__lab__lab_echo",
                    'MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}',
                    "MOCK_TOOL_OK — get_file_contents returned: "]
    lines = printed.getvalue().splitlines()
    if with_bedrock:
        complete = lines == expected
    else:
        # GitHub's result is a text and a file, which Claude Code hands the model as several
        # lines: the third line starts as expected, and the file's text is in what follows.
        complete = (lines[:2] == expected[:2] and len(lines) > 2 and lines[2].startswith(expected[2])
                    and github.FILE_TEXT in "\n".join(lines[2:]))
    if code != 0 or not complete:
        raise ValueError("CLI did not list exactly the allowed MCP tools, call each and print its result")
    if not with_bedrock:
        asked = [json.loads(request.content) for request in github.requests]
        called = [sent["params"] for sent in asked if sent["method"] == "tools/call"]
        if (not called or any(request.headers["authorization"] != f"Bearer {github_token}" for request in github.requests)
                or any((params["name"], params["arguments"]) != (
                    "get_file_contents", {"owner": "octocat", "repo": "Hello-World", "path": "README"})
                    for params in called)):
            raise ValueError("GitHub's stand-in was not asked for the one file with the user's token")
    elif github.requests:
        raise ValueError("GitHub's stand-in was asked although no user has one of its tools")
    if with_bedrock:
        sent = [client.calls[0] for client in calls if client.calls]
        offered = [[tool["toolSpec"]["name"] for tool in call["toolConfig"]["tools"]] for call in sent]
        if (len(sent) != 2 or offered != [["mcp__lab__lab_echo"]] * 2
                or sent[0]["messages"][-1]["content"][-1] != {"text": broker.MCP_PROMPT}
                or "toolResult" not in sent[1]["messages"][-1]["content"][0]):
            raise ValueError("The adapter did not send Bedrock one tool, then the tool's result")
    print("Offline Claude Code MCP check passed" + " with the Bedrock adapter" * with_bedrock)


def chosen(arguments):
    """Return which check the arguments ask for: None, "--mcp" or "--bedrock-mcp"."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mcp", dest="mode", action="store_const", const="--mcp")
    mode.add_argument("--bedrock-mcp", dest="mode", action="store_const", const="--bedrock-mcp")
    lab_addresses.option(parser)
    return parser.parse_args(arguments).mode


def main(arguments):
    mode = chosen(arguments)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        executable = shutil.which("claude")
        if executable is None:
            raise ValueError("Claude Code unavailable")
        asyncio.run(check_mcp(executable, mode == "--bedrock-mcp") if mode else check(executable))
    except (ValueError, OSError, TimeoutError):
        print("Offline Claude Code adapter check incomplete", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
