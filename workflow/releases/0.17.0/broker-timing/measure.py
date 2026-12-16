"""Time what the broker adds to a request, with the lab's own programs and the mock model.

    uv run python workflow/releases/0.17.0/broker-timing/measure.py RESULTS.json [--secure-signer PATH]

It starts the real authorization server, both gateways, the mock model and the mock tool
server on the lab's usual addresses, each in its own process and over TLS as the lab runs
them, and the broker's own listener (`broker.create_app`) in one more. Only Keycloak is
stood in for, so nobody signs in. All keys are made in a temporary folder and deleted.

It sends one request at a time, or two where two at once is the question: no load test.
The case that waits out the gateway's nonce makes a run last about eight minutes.
"""

import argparse
import asyncio
import contextlib
import json
import logging
import os
import random
import re
import secrets
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa

import broker
import lab_addresses
from foundation import EXCHANGE_CANDIDATE, MCP_RESOURCE, public_jwk
from gateway import Trust
from hardware_signer import HardwareProofClient
from lab_invoke import GATEWAY, ExchangeLogin
from oidc import CLIENT_ID, ENDPOINTS, ISSUER, Transaction

PARTS = broker.REPO / "components"
PERSON, MAPPED = "9ae7b8d8-cb6a-49f3-924c-2d73c8bd5b95", "synthetic-gateway-subject-01"
VERSION = "2026-07-28"
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": {
    "io.modelcontextprotocol/protocolVersion": VERSION, "io.modelcontextprotocol/clientCapabilities": {}}}}


def message(size=0, stream=False):
    return {"model": "synthetic-lab", "max_tokens": 32, "stream": stream,
            "messages": [{"role": "user", "content": "x" * size or "Return the synthetic lab response."}]}


SMALL, LARGE, STREAM = message(), message(100_000), message(stream=True)


# --- the stand-in for Keycloak ---

async def keycloak(work):
    """Answers the three requests the lab makes of Keycloak after the browser: two for metadata, one for tokens."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = public_jwk(key.public_key())
    metadata = {"issuer": ISSUER, **ENDPOINTS, "id_token_signing_alg_values_supported": ["RS256"]}

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return
        body, more = b"", True
        while more:
            part = await receive()
            body, more = body + part.get("body", b""), part.get("more_body", False)
        if scope["path"].endswith("/openid-configuration"):
            answer = metadata
        elif scope["path"].endswith("/certs"):
            answer = {"keys": [jwk]}
        else:
            form, now = parse_qs(body.decode()), int(time.time())
            claims = {"iss": ISSUER, "sub": PERSON, "aud": CLIENT_ID, "azp": CLIENT_ID, "typ": "ID", "iat": now,
                      "exp": now + 300, "auth_time": now, "sid": "one-sign-in", "jti": secrets.token_urlsafe(16)}
            if "code" in form:
                claims["nonce"] = form["code"][0]
            answer = {"access_token": "unused", "token_type": "DPoP", "expires_in": 300,
                      "refresh_token": secrets.token_urlsafe(16),
                      "id_token": jwt.encode(claims, key, algorithm="RS256", headers={"kid": jwk["kid"]})}
        data = json.dumps(answer).encode()
        await send({"type": "http.response.start", "status": 200, "headers": [
            (b"content-type", b"application/json"), (b"content-length", str(len(data)).encode())]})
        await send({"type": "http.response.body", "body": data})

    await uvicorn.Server(uvicorn.Config(
        app, host=lab_addresses.LOOPBACK, port=lab_addresses.port(ISSUER), access_log=False, lifespan="off",
        ssl_certfile=work / "tls/server.pem", ssl_keyfile=work / "tls/server.key")).serve()


# --- the broker's process ---

async def broker_process(work, signer):
    """The broker's listener with its real session, told what to do by one line of JSON at a time."""
    proof = HardwareProofClient(signer) if signer else broker.ProofClient()
    ca = work / "tls/ca.pem"
    args = argparse.Namespace(as_ca=ca, mcp_gateway_ca=ca, client_dir=work / "client")
    keycloak_client = broker.tls_client(ca)
    identity = ExchangeLogin(keycloak_client, proof)
    transaction = Transaction()
    identity.redeem(transaction.nonce, transaction)
    signing = broker.read_exchange_key(args.client_dir)
    renewal = broker.Renewal(args, keycloak_client, identity, signing, proof)
    async with (broker.https_client(ca) as authority, broker.https_client(ca) as gateway,
                broker.https_client(ca) as tools):
        trust = Trust(authority, dpop=True)
        token, mcp_token = broker.tokens_for(args, identity, proof, signing)
        session = broker.Session(token, proof, await broker.verified(trust, proof, token, mcp_token),
                                 mcp_token=mcp_token)
        # As `broker.run` does just before it starts Claude Code; it leaves a connection open.
        (await gateway.get(GATEWAY.removesuffix("/v1/messages") + "/health")).raise_for_status()
        (await tools.get(MCP_RESOURCE.removesuffix("/mcp") + "/health")).raise_for_status()
        with socket.socket() as listener:
            listener.bind((lab_addresses.LOOPBACK, 0))
            host = f"{lab_addresses.LOOPBACK}:{listener.getsockname()[1]}"
            server = broker.BrokerServer(uvicorn.Config(broker.create_app(session, gateway, host, tools),
                                                        proxy_headers=False, access_log=False, log_config=None))
            serving = asyncio.create_task(server.serve(sockets=[listener]))
            while not server.started:
                await asyncio.sleep(0.01)
            print(json.dumps({"host": host, "secret": session.secret}), flush=True)
            one_at_a_time = session.lock
            # Tokens got in advance, each put in place between a proof and the request it is for.
            ready, made = [], broker.sign

            async def sign_then_swap(session, endpoint, token):
                proof = await made(session, endpoint, token)
                if ready:
                    session.token, session.mcp_token, session.expiry = ready.pop()
                return proof

            broker.sign = sign_then_swap

            async def told(order):
                if order["do"] == "sign":
                    began = time.perf_counter()
                    await broker.sign(session, GATEWAY, session.token)
                    return time.perf_counter() - began
                if order["do"] == "direct":
                    # The same request with the broker left out: the proof is ready before the clock starts.
                    headers = {"authorization": f"DPoP {session.token}", "content-type": "application/json",
                               "accept": "application/json", "accept-encoding": "identity",
                               "dpop": await broker.sign(session, GATEWAY, session.token)}
                    content = json.dumps(LARGE if order["large"] else SMALL).encode()
                    began = time.perf_counter()
                    (await gateway.post(GATEWAY, headers=headers, content=content)).raise_for_status()
                    return time.perf_counter() - began
                if order["do"] == "get ready":
                    for _ in range(3):
                        new, new_mcp = await asyncio.to_thread(renewal.renew)
                        ready.append((new, new_mcp, await broker.verified(trust, proof, new, new_mcp)))
                if order["do"] == "left over":
                    return len(ready)
                if order["do"] == "forget":
                    proof.nonces.pop(GATEWAY, None)
                    proof.nonces.pop(MCP_RESOURCE, None)
                if order["do"] == "lock":
                    session.lock = one_at_a_time if order["on"] else contextlib.nullcontext()
                if order["do"] == "renew":
                    began = time.perf_counter()
                    renewed, renewed_mcp = await asyncio.to_thread(renewal.renew)
                    expiry = await broker.verified(trust, proof, renewed, renewed_mcp)
                    session.token, session.mcp_token, session.expiry = renewed, renewed_mcp, expiry
                    return time.perf_counter() - began

            while line := await asyncio.to_thread(sys.stdin.readline):
                print(json.dumps({"took": await told(json.loads(line))}), flush=True)
            server.should_exit = True
            await serving
    if signer:
        proof.close()


class Broker:
    """The broker's process as the measuring side sees it."""

    def __init__(self, work, signer):
        self.command = [sys.executable, __file__, "broker", str(work), *([str(signer)] if signer else [])]
        self.log = open(work / "broker.log", "ab")

    async def __aenter__(self):
        self.process = await asyncio.create_subprocess_exec(
            *self.command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=self.log)
        at = json.loads(await asyncio.wait_for(self.process.stdout.readline(), 30))
        self.client = httpx.AsyncClient(base_url=f"http://{at['host']}", trust_env=False, timeout=30,
                                        headers={"authorization": f"Bearer {at['secret']}"})
        await self.client.__aenter__()
        return self

    async def __aexit__(self, *_):
        await self.client.aclose()
        self.process.stdin.close()
        try:
            await asyncio.wait_for(self.process.wait(), 10)
        except TimeoutError:
            self.process.kill()
            await self.process.wait()

    async def tell(self, do, **more):
        self.process.stdin.write(json.dumps({"do": do, **more}).encode() + b"\n")
        return json.loads(await asyncio.wait_for(self.process.stdout.readline(), 30))["took"]

    async def ask(self, body=SMALL):
        """One model request through the broker, to the last byte."""
        began = time.perf_counter()
        (await self.client.post("/v1/messages", json=body)).raise_for_status()
        return time.perf_counter() - began

    async def tools(self):
        began = time.perf_counter()
        answer = await self.client.post("/mcp", json=LIST, headers={
            "MCP-Protocol-Version": VERSION, "Mcp-Method": "tools/list"})
        answer.raise_for_status()
        assert [tool["name"] for tool in answer.json()["result"]["tools"]] == ["lab_echo"]
        return time.perf_counter() - began


# --- the measuring ---

async def swaps(work, signer, mock_token):
    """With the lock taken out, replace the tokens between a request's proof and its sending.

    `measure` starts a renewal beside four requests, but the new tokens arrive after every
    proof has been asked for. This puts them in place at the worst moment.
    """
    sent = accepted = swapped = 0
    async with Broker(work, signer) as b:
        await b.ask(), await b.tools(), await b.tell("lock", on=False)
        for _ in range(10):
            await b.tell("forget"), await b.tell("get ready")
            answers = await asyncio.gather(b.ask(), b.ask(STREAM), b.tools(), b.tools(), return_exceptions=True)
            sent, accepted = sent + len(answers), accepted + sum(isinstance(answer, float) for answer in answers)
            swapped += 3 - await b.tell("left over")
    return {"four at once without the lock, tokens replaced after a proof": {
        "sent": sent, "accepted": accepted, "tokens replaced": swapped}}


async def measure(work, signer, mock_token):
    found = {}

    def note(name, seconds):
        found.setdefault(name, []).append(round(seconds * 1000, 2))

    for _ in range(5):
        async with Broker(work, signer) as b:
            await asyncio.sleep(1)  # Claude Code takes about this long to start.
            note("first request of a session", await b.ask())

    async with (Broker(work, signer) as b, httpx.AsyncClient(trust_env=False) as plain):
        async def mock(body):
            began = time.perf_counter()
            (await plain.post(lab_addresses.MOCK_MODEL + "/v1/messages", json=body,
                              headers={"authorization": f"Bearer {mock_token}"})).raise_for_status()
            return time.perf_counter() - began

        await b.ask(), await b.tools(), await mock(SMALL)
        cases = {
            "mock model alone": lambda: mock(SMALL),
            "gateway, no broker": lambda: b.tell("direct", large=False),
            "gateway, no broker, 100 KB": lambda: b.tell("direct", large=True),
            "through the broker": b.ask,
            "through the broker, 100 KB": lambda: b.ask(LARGE),
            "one proof": lambda: b.tell("sign"),
            "tool list through the broker": b.tools,
        }
        # In another order each round: the first call after a pause is slower, whatever it is.
        order = random.Random(17)
        for _ in range(30):
            for name in order.sample(list(cases), len(cases)):
                note(name, await cases[name]())
            await asyncio.sleep(0.05)
        for _ in range(10):
            await b.tell("forget")
            note("no nonce yet, connection open", await b.ask())
            note("directly after", await b.ask())
        print("quiet waits, about six minutes", flush=True)
        for _ in range(5):
            await asyncio.sleep(7)
            note("after 7 quiet seconds", await b.ask())
            await asyncio.sleep(7)
            note("after 7 quiet seconds, no broker", await b.tell("direct", large=False))
        for _ in range(5):
            await b.tell("renew")
            await b.ask()
            await asyncio.sleep(62)
            note("after 62 quiet seconds", await b.ask())

        for _ in range(10):
            await b.tell("renew"), await b.ask()
            renewing = asyncio.create_task(b.tell("renew"))
            await asyncio.sleep(0)
            while not renewing.done():
                took = await b.ask()
                note("during a renewal", took)
            note("the renewal itself", renewing.result())
            await asyncio.sleep(0.2)

        for lock in (True, False):
            await b.tell("renew"), await b.tell("lock", on=lock)
            how = "one at a time" if lock else "lock taken out"
            for _ in range(10):
                note(f"stream alone, {how}", await b.ask(STREAM))
                for name, second in (("a second stream", lambda: b.ask(STREAM)), ("a tool list", b.tools)):
                    first = asyncio.create_task(b.ask(STREAM))
                    await asyncio.sleep(0.03)  # The first is on its way.
                    note(f"{name} during a stream, {how}", await second())
                    note(f"that stream, with {name}, {how}", await first)
        # Without the lock, is every request still accepted? The worst case for nonces: none
        # has one. A renewal runs beside them; for its worst case see `swaps`.
        sent = accepted = 0
        for _ in range(10):
            await b.tell("forget")
            renewing = asyncio.create_task(b.tell("renew"))
            answers = await asyncio.gather(b.ask(), b.ask(STREAM), b.tools(), b.tools(), return_exceptions=True)
            sent, accepted = sent + len(answers), accepted + sum(isinstance(answer, float) for answer in answers)
            await renewing
        found["four at once without the lock"] = {"sent": sent, "accepted": accepted}
    return found


def make_lab(work):
    """The quickstart's step 2, with one certificate for every service."""
    def run(*command, cwd=PARTS / "oauth-as"):
        subprocess.run([str(part) for part in command], cwd=cwd, check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    run("sh", PARTS / "oauth-lab/make-lab-tls.sh", work / "tls")
    run(sys.executable, "app.py", "init-keys", work / "keys")
    run(sys.executable, "lab_exchange.py", "init-client", work / "client", work / "keys")
    (work / "exchange-policy.json").write_text(json.dumps({
        "exchange_enabled": True, "issuance_enabled": True, "candidate": EXCHANGE_CANDIDATE,
        "subjects": {PERSON: MAPPED}, "mcp_subjects": [PERSON]}))
    (work / "tool-policy.json").write_text(json.dumps({"tools": {MAPPED: ["lab_echo"]}}))
    (work / "keys/dpop-nonce.key").write_bytes(secrets.token_bytes(32))
    for name in ("dpop", "mcp-dpop"):
        (work / name).mkdir(mode=0o700)
        (work / name / "nonce.key").write_bytes(secrets.token_bytes(32))


@contextlib.contextmanager
def services(work, mock_token):
    tls = ["--tls-cert", work / "tls/server.pem", "--tls-key", work / "tls/server.key"]
    python = sys.executable
    commands = [
        ("keycloak", PARTS, [python, __file__, "keycloak", work], ISSUER + "/.well-known/openid-configuration"),
        ("as", PARTS / "oauth-as",
         [python, "app.py", "serve", "--key-dir", work / "keys", "--upstream-ca", work / "tls/ca.pem", *tls,
          "--exchange-policy", work / "exchange-policy.json", "--dpop-nonce-key", work / "keys/dpop-nonce.key"],
         lab_addresses.AUTHORIZATION_SERVER + "/.well-known/oauth-authorization-server"),
        ("mock-llm", PARTS / "gateway",
         [python, "-m", "uvicorn", "app.main:app", "--app-dir", "../mock-llm", "--host", "127.0.0.1",
          "--port", lab_addresses.port(lab_addresses.MOCK_MODEL), "--no-access-log"],
         lab_addresses.MOCK_MODEL + "/health"),
        ("mock-mcp", PARTS / "mock-mcp", [python, "mock_mcp.py"], lab_addresses.MOCK_TOOLS + "/"),
        ("gateway", PARTS / "gateway",
         [python, "gateway.py", "--as-ca", work / "tls/ca.pem", *tls, "--dpop-nonce-key", work / "dpop/nonce.key",
          "--dpop-replay-dir", work / "dpop"], lab_addresses.GATEWAY + "/health"),
        ("mcp-gateway", PARTS / "gateway",
         [python, "mcp_gateway.py", "--as-ca", work / "tls/ca.pem", *tls,
          "--dpop-nonce-key", work / "mcp-dpop/nonce.key", "--dpop-replay-dir", work / "mcp-dpop",
          "--tool-policy", work / "tool-policy.json"], lab_addresses.MCP_GATEWAY + "/health"),
    ]
    given = {**os.environ, "MOCK_LLM_TOKEN": mock_token, "GATEWAY_MOCK_TOKEN": mock_token,
             "MOCK_MCP_TOKEN": mock_token, "MCP_GATEWAY_UPSTREAM_TOKEN": mock_token}
    running = []
    try:
        with broker.tls_client(work / "tls/ca.pem") as client:
            for name, folder, command, ready in commands:
                with open(work / f"{name}.log", "wb") as log:
                    process = subprocess.Popen([str(part) for part in command], cwd=folder, env=given,
                                               stdin=subprocess.DEVNULL, stdout=log, stderr=log)
                running.append(process)
                for _ in range(100):
                    if process.poll() is not None:
                        break
                    with contextlib.suppress(httpx.HTTPError, OSError):
                        client.get(ready)
                        break
                    time.sleep(0.1)
                else:
                    raise SystemExit(f"{name} did not answer")
                if process.poll() is not None:
                    raise SystemExit(f"{name} did not start:\n" + (work / f"{name}.log").read_text()[-2000:])
        yield
    finally:
        for process in running:
            process.terminate()
        for process in running:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], allow_abbrev=False)
    parser.add_argument("results", type=Path)
    parser.add_argument("--secure-signer", type=Path)
    parser.add_argument("--swaps", action="store_true", help="only replace tokens between a proof and its request")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="broker-timing-") as directory:
        work = Path(directory).resolve()
        make_lab(work)
        mock_token = secrets.token_urlsafe(32)
        with services(work, mock_token):
            try:
                found = asyncio.run((swaps if args.swaps else measure)(work, args.secure_signer, mock_token))
            except BaseException:
                for log in sorted(work.glob("*.log")):
                    print(f"--- {log.name}\n" + log.read_text()[-1500:], file=sys.stderr)
                raise
        logs = "".join((work / f"{name}.log").read_text() for name in ("gateway", "mcp-gateway"))
        # What the gateways said, by name: a refused proof or token would show here.
        events = re.findall(r"event=(\w+)", logs)
        found["gateway events"] = {name: events.count(name) for name in sorted(set(events))}
    args.results.write_text(json.dumps(found, indent=1) + "\n")
    for name, values in found.items():
        if isinstance(values, list):
            print(f"{name:52} n={len(values):3} median {statistics.median(values):7.1f} "
                  f"min {min(values):7.1f} max {max(values):7.1f} ms")
        else:
            print(name, values)


if __name__ == "__main__":
    if sys.argv[1:2] == ["keycloak"]:
        asyncio.run(keycloak(Path(sys.argv[2])))
    elif sys.argv[1:2] == ["broker"]:
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
        for logger in ("httpx", "httpcore"):
            logging.getLogger(logger).setLevel(logging.WARNING)
        asyncio.run(broker_process(Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None))
    else:
        main()
