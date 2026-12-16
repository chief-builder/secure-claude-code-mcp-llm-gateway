"""Does the broker's lock keep one person's model requests from meeting at the Bedrock adapter?

    uv run python workflow/releases/0.17.0/broker-timing/probe_busy.py

The broker's real listener, its lock in place, in front of the real gateway and adapter in
this process, with a stand-in for Amazon Bedrock that takes two seconds to answer. First two
requests at once; then a caller who leaves after half a second, and the next request.
Found by this task's verifier.
"""

import asyncio
import secrets
import socket
import tempfile
import time
from pathlib import Path

import certifi
import httpx
import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa

import broker
import gateway
from foundation import public_jwk
from lab_fixtures import Client, reply, routes


class Slow(Client):
    def converse(self, **args):
        time.sleep(2)
        return super().converse(**args)

    def converse_stream(self, **args):
        time.sleep(2)
        return super().converse_stream(**args)


async def check(client, session, stream):
    async def ask():
        return (await client.post("/v1/messages", json={
            "model": "lab-claude-text", "max_tokens": 32, "stream": stream,
            "messages": [{"role": "user", "content": "x"}]})).status_code

    kind = "streamed" if stream else "plain"
    print(kind, "| two at once:", await asyncio.gather(ask(), ask()))
    leaves = asyncio.create_task(ask())
    await asyncio.sleep(0.5)
    leaves.cancel()
    await asyncio.gather(leaves, return_exceptions=True)
    await asyncio.sleep(0.3)
    print(kind, "| after a caller left: lock held:", session.lock.locked(), "| next request:", await ask())
    await asyncio.sleep(2.2)


async def main():
    proof, now = broker.ProofClient(), int(time.time())
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = public_jwk(key.public_key())
    token = jwt.encode({
        "iss": gateway.ISSUER, "aud": gateway.TARGET, "sub": "synthetic", "client_id": gateway.CLIENT,
        "scope": gateway.SCOPE, "iat": now, "exp": now + 120, "jti": secrets.token_urlsafe(24),
        "cnf": {"jkt": proof.jkt}}, key, algorithm="RS256", headers={"typ": "at+jwt", "kid": jwk["kid"]})

    def trust(request):
        return reply({"issuer": gateway.ISSUER, "jwks_uri": gateway.JWKS, "dpop_signing_alg_values_supported": ["ES256"]}
                     if str(request.url) == gateway.DISCOVERY else {"keys": [jwk]})

    with tempfile.TemporaryDirectory() as directory, socket.socket() as listener:
        folder = Path(directory)
        nonce = folder / "nonce.key"
        nonce.write_bytes(secrets.token_bytes(32))
        nonce.chmod(0o600)
        app = gateway.create_app(certifi.where(), "", trust_transport=httpx.MockTransport(trust), dpop_nonce_key=nonce,
                                 dpop_replay_dir=folder, bedrock_routes=routes(),
                                 bedrock_client_factory=lambda region: Slow())
        listener.bind(("127.0.0.1", 0))
        host = f"127.0.0.1:{listener.getsockname()[1]}"
        async with (app.router.lifespan_context(app),
                    httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as upstream):
            session = broker.Session(token, proof, now + 120)
            server = broker.BrokerServer(uvicorn.Config(broker.create_app(session, upstream, host),
                                                        access_log=False, log_config=None))
            serving = asyncio.create_task(server.serve(sockets=[listener]))
            while not server.started:
                await asyncio.sleep(0.01)
            async with httpx.AsyncClient(base_url=f"http://{host}", trust_env=False, timeout=20,
                                         headers={"authorization": f"Bearer {session.secret}"}) as client:
                for stream in (False, True):
                    await check(client, session, stream)
            server.should_exit = True
            await serving


if __name__ == "__main__":
    asyncio.run(main())
