"""Offline CLI compatibility check using the shared synthetic fixtures.

With no option it checks the text-only Bedrock profile. With --mcp it checks MCP
mode: the real `claude` program through the broker, both gateways, the mock model
and the mock tool server, all in this process, with no Keycloak.
"""

import asyncio
import contextlib
import importlib
import io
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
import mcp_gateway
import mock_mcp
from foundation import MCP_RESOURCE, MCP_SCOPE, public_jwk
from lab_fixtures import Client, reply, routes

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
            bedrock_routes=routes(), bedrock_client_factory=sdk,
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


async def check_mcp(claude):
    print("Using offline signing metadata, the mock model and the mock tool server", flush=True)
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
        model_app = gateway.create_app(certifi.where(), secret,
                                       mock_transport=httpx.ASGITransport(app=mock_model), **options)
        # The synthetic user may use lab_echo; lab_add exists on the tool server and is hidden.
        tools_app = mcp_gateway.create_app(certifi.where(), secret, {subject: frozenset({"lab_echo"})},
                                           upstream_transport=httpx.ASGITransport(app=tool_server), **options)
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
                    code = await broker.launch(claude, "sonnet", session, model, mcp_gateway=tools)
    print(printed.getvalue(), end="")
    if code != 0 or printed.getvalue().splitlines() != [
            "MCP tools: mcp__lab__lab_echo", 'MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}']:
        raise ValueError("CLI did not list exactly the allowed MCP tool, call it and print its result")
    print("Offline Claude Code MCP check passed")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        executable = shutil.which("claude")
        if executable is None:
            raise ValueError("Claude Code unavailable")
        asyncio.run(check_mcp(executable) if sys.argv[1:] == ["--mcp"] else check(executable))
    except (ValueError, OSError, TimeoutError):
        print("Offline Claude Code adapter check incomplete", file=sys.stderr)
        raise SystemExit(1)
