"""Launch a single Claude Code smoke invocation through the local DPoP broker."""

import argparse
import asyncio
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import signal
import socket
import ssl
import stat
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import uvicorn
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Request
from starlette.requests import ClientDisconnect
from starlette.responses import Response

import broker_reasons
import broker_windows
import lab_addresses
import windows_private
from broker_reasons import stage
from gateway import (
    BODY_LIMIT, Failure, Invocation, Trust, access_credential, enforce_policy, error_response,
    read_messages, strict_json, until_finished_or_disconnected, validate_access_token,
)
from exchange import SESSION_LIFETIME
from foundation import MCP_RESOURCE, MCP_SCOPE
from lab_invoke import GATEWAY, ExchangeLogin, LoginError, ProofClient, exchange_token, login, tls_client
from oidc import LoginUnavailable, SignerFailed

if sys.platform != "win32":
    import termios

# Windows has no signal that cannot be refused; ending a job there is always final.
KILL = getattr(signal, "SIGKILL", signal.SIGTERM)

REPO = Path(__file__).resolve().parents[2]
LOG = logging.getLogger("uvicorn.error")
PROMPT = "Reply with the synthetic lab response."
# In MCP mode, something a tool can answer. It names no tool: the model chooses.
MCP_PROMPT = "Echo the text LAB_TOOL_CALL with a tool you have been given, then reply with what the tool returned."
UNIX_CHILD_ENV = ("HOME", "PATH", "USER", "LOGNAME", "SHELL", "TERM", "LANG", "LC_ALL", "TMPDIR")
# Without SYSTEMROOT, Claude Code on Windows ends before its first request. The rest
# are where Windows programs look for the system, the person's folders and programs.
WINDOWS_CHILD_ENV = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP",
                     "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "USERNAME", "APPDATA", "LOCALAPPDATA",
                     "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "COMMONPROGRAMFILES")
# The only variables of the person's that Claude Code is given.
CHILD_ENV = WINDOWS_CHILD_ENV if sys.platform == "win32" else UNIX_CHILD_ENV
# The output tokens the text-only profile asks for. A Bedrock route must allow as many.
PROFILE_OUTPUT_TOKENS = 10_000
# The three headers MCP copies from the request body. The broker passes them on with
# the body and reads neither: comparing them is the MCP gateway's job.
MCP_HEADERS = ("mcp-protocol-version", "mcp-method", "mcp-name")
MCP_SERVER = "lab"
MCP_DEADLINE = 35
MCP_BODY_TIMEOUT = 15
REPORT_LIMIT = 4 * 1024 * 1024
# An interactive session asks for its next tokens when this many seconds are left,
# and after a try that got no answer waits this long before the next.
RENEW_BEFORE = 120
RETRY_AFTER = 15
# Tokens that end within this many seconds of the hour are the last: nothing later is to be had.
LAST_SECONDS = 5
# How a session that was not ended by the person ends, as the closing line says it.
ENDINGS = {
    "expired": "its token has expired.",
    "hour": "its sign-in has lasted one hour.",
    "refused": "it could not be renewed, because the request was refused.",
    "unreachable": "it could not be renewed, because a service could not be reached.",
}


def audit(event, request_id, gateway_id=None):
    if gateway_id is None:
        LOG.info("broker event=%s broker_request_id=%s", event, request_id)
    else:
        LOG.info("broker event=%s broker_request_id=%s gateway_request_id=%s",
                 event, request_id, gateway_id)


def read_owner_only(directory):
    """The client key's bytes, if the folder and the file are their owner's alone. Not for Windows."""
    directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory_fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("Expected an owner-only lab key directory")
        fd = os.open("assertion.key", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(file.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
                raise ValueError("Expected an owner-only lab assertion key")
            return file.read(65537)
    finally:
        os.close(directory_fd)


def read_exchange_key(directory):
    # On Windows a junction is a link to a folder that is not called a symbolic link.
    if directory.is_symlink() or directory.is_junction():
        raise ValueError("Expected an owner-only lab key directory")
    directory = directory.resolve(strict=True)
    if directory.is_relative_to(REPO):
        raise ValueError("Keep the lab key directory outside the repository")
    pem = (windows_private.read_private(directory, "assertion.key", 65537) if sys.platform == "win32"
           else read_owner_only(directory))
    if len(pem) > 65536:
        raise ValueError("Oversized assertion key")
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
        raise ValueError("Expected RSA lab assertion key")
    return key


class Signing:
    """The session's proof maker as a renewal uses it: a failure to sign is named as one."""

    def __init__(self, proof):
        self.proof = proof
        self.jkt = proof.jkt

    def sign(self, endpoint, token=None):
        try:
            return self.proof.sign(endpoint, token)
        except Exception:
            raise SignerFailed("Could not sign") from None

    def remember_nonce(self, endpoint, response):
        self.proof.remember_nonce(endpoint, response)


class Renewal:
    """What an interactive session keeps to get its next tokens.

    The sign-in object holds the refresh token, in memory only, and the connection to
    Keycloak. Nothing here is given to Claude Code.
    """

    def __init__(self, args, client, identity, signing, proof):
        self.args = args
        self.client = client
        self.identity = identity
        self.signing = signing
        self.proof = Signing(proof)
        identity.proof = self.proof
        # One sign-in is used for an hour at most, counted from here.
        self.ends = int(time.time()) + SESSION_LIFETIME

    def renew(self):
        """Ask Keycloak for a fresh ID token and exchange it as the first one was. Blocks."""
        try:
            self.identity.refresh()
            return tokens_for(self.args, self.identity, self.proof, self.signing)
        finally:
            forget(self.identity)

    def close(self):
        self.client.close()


def forget(identity):
    """Drop the tokens a sign-in or a refresh left on the sign-in object, once used."""
    identity.subject_token = identity.upstream_access_token = None


def tokens_for(args, identity, proof, signing):
    with stage("authority"):
        token = exchange_token(args, identity.subject_token, proof, signing_key=signing)
        mcp_token = None
        if getattr(args, "mcp_gateway_ca", None) is not None:
            # One ID token yields one token per target, and only while it is fresh.
            mcp_token = exchange_token(args, identity.subject_token, proof, signing_key=signing, mcp=True)
    return token, mcp_token


def acquire(args, proof=None):
    """Sign in and get the session's first tokens.

    Returns them with the proof maker and, for an interactive session, what it needs
    to renew them. Any other session gets None there and its refresh token is dropped.
    """
    with stage("key"):
        signing = read_exchange_key(args.client_dir)
    # The session's key signs the sign-in at Keycloak too, so it exists before the sign-in.
    proof = proof if proof is not None else ProofClient()
    with stage("keycloak_ca"):
        client = tls_client(args.keycloak_ca)
    renewal = None
    try:
        identity = ExchangeLogin(client, proof)
        with stage("sign_in"):
            login(identity)
        audit("login_succeeded", uuid.uuid4().hex)
        if getattr(args, "interactive", False):
            if identity.refresh_token is None or identity.session is None:
                print("Keycloak issued no refresh token, so this session could not be renewed. The "
                      "Keycloak that is running was made from an older realm file: in "
                      "components/oauth-lab run `docker compose down`, start Keycloak again, "
                      "then start the broker again.", file=sys.stderr)
                raise broker_reasons.mark(LoginError("No refresh token for this sign-in"), broker_reasons.ADVISED)
            renewal = Renewal(args, client, identity, signing, proof)
        try:
            token, mcp_token = tokens_for(args, identity, proof, signing)
        finally:
            forget(identity)
    except BaseException as error:
        client.close()
        if type(error) is ValueError and hasattr(proof, "process") and proof.process.poll() is not None:
            # How a failure to sign arrives from the exchange; the helper has ended after one.
            error.broker_stage = "signer"
        raise
    if renewal is None:
        client.close()
    return token, mcp_token, proof, renewal


def https_client(ca):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cafile=ca)
    return httpx.AsyncClient(verify=tls, trust_env=False, follow_redirects=False,
                             timeout=httpx.Timeout(15, connect=2))


@dataclass
class Session:
    token: str = field(repr=False)
    proof: ProofClient = field(repr=False)
    expiry: int
    secret: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    active: bool = True
    mcp_token: str | None = field(default=None, repr=False)
    tool_failed: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    def check_active(self):
        if not self.active or time.time() >= self.expiry:
            raise Failure(401, "session_expired", "Bearer")


async def sign(session, endpoint, token):
    """Ask for a proof. The hardware signer can die, refuse or answer badly; the software key cannot.

    The hardware signer can also take up to five seconds, so it is asked on a worker
    thread and the event loop goes on. The session may have ended by the time the
    proof arrives; then it is not used.
    """
    def ask():
        try:
            return session.proof.sign(endpoint, token)
        except Exception:
            # Whatever went wrong, a signer that failed once is not asked again. Noted
            # here, on the thread: the caller may have left and would never be told.
            session.active = False
            raise Failure(503, "signer_unavailable") from None
    proof = await asyncio.to_thread(ask)
    session.check_active()
    return proof


class BrokerInvocation(Invocation):
    upstream_name = "gateway"

    def __init__(self, gateway, session, body, stream, query, request_id):
        super().__init__(gateway, None, body, stream, query, request_id)
        self.session = session

    def report(self, event):
        audit(event, self.request_id)

    async def forward(self, scope, receive, send):
        async with self.session.lock:
            self.session.check_active()
            await super().forward(scope, receive, send)

    async def open_upstream(self, media):
        url = GATEWAY + ("?beta=true" if self.query else "")
        for attempt in range(2):
            self.session.check_active()
            # Read once: a renewal may replace the token while the proof is made, and
            # the proof must be for the token that is sent.
            token = self.session.token
            headers = {
                "authorization": f"DPoP {token}",
                "dpop": await sign(self.session, GATEWAY, token),
                "content-type": "application/json", "accept": media, "accept-encoding": "identity",
            }
            response = await self.client.send(httpx.Request("POST", url, headers=headers,
                                                           content=self.body), stream=True)
            ids = response.headers.get_list("request-id")
            valid_id = ids[0] if len(ids) == 1 and re.fullmatch(r"[0-9a-f]{32}", ids[0]) else None
            challenge = (response.status_code == 401 and response.headers.get_list("www-authenticate")
                         == ['DPoP error="use_dpop_nonce"'])
            audit("gateway_nonce_required" if challenge else "gateway_response", self.request_id, valid_id)
            if attempt != 0 or not challenge:
                return response
            try:
                nonce, = response.headers.get_list("dpop-nonce")
                if not re.fullmatch(r"[A-Za-z0-9_-]{75}", nonce):
                    raise ValueError
                self.session.proof.remember_nonce(GATEWAY, response)
            except ValueError:
                raise Failure(502, "invalid_gateway_nonce") from None
            finally:
                await response.aclose()


def mock_compatible_body(body):
    # The installed CLI may put one system message among the conversation's messages.
    data = strict_json(body)
    messages = data.get("messages")
    if not isinstance(messages, list):
        return body
    inline = [message for message in messages
              if isinstance(message, dict) and message.get("role") == "system"]
    if not inline:
        return body
    # One such message, wherever it sits: a conversation with a tool call is longer than one turn.
    if len(inline) != 1:
        raise Failure(400, "unsupported_inline_system_message")
    others = [message for message in messages if message is not inline[0]]
    blocks = []
    for content in (data.get("system"), inline[0].get("content")):
        if isinstance(content, str):
            blocks.append({"type": "text", "text": content})
        elif isinstance(content, list) and all(isinstance(block, dict) and block.get("type") == "text"
                                               and isinstance(block.get("text"), str) for block in content):
            blocks.extend(content)
        elif content is not None:
            raise Failure(400, "unsupported_inline_system_message")
    if inline[0].get("content") is None:
        raise Failure(400, "unsupported_inline_system_message")
    try:
        adapted = json.dumps({**data, "system": blocks, "messages": others},
                             separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
    except ValueError:
        # A number too large for a float was read as infinity, which JSON cannot write.
        raise Failure(400, "unsupported_number") from None
    except RecursionError:
        # Nested too deeply to write, although it was read. The reader's own answer
        # for a body nested a little deeper.
        raise Failure(400, "invalid_json") from None
    if len(adapted) > BODY_LIMIT:
        raise Failure(413, "body_too_large")
    return adapted


def check_local_request(request, session, host):
    """The local boundary: the checks every request from Claude Code passes, on any path."""
    if (request.headers.getlist("host") != [host] or any(
        name in request.headers for name in ("origin", "forwarded", "dpop")
    ) or any(name.startswith("x-forwarded-") for name in request.headers)):
        raise Failure(400, "local_boundary_rejected")
    supplied = access_credential(request, "Bearer")
    if not hmac.compare_digest(supplied, session.secret):
        raise Failure(401, "local_authentication_failed", "Bearer")
    session.check_active()


async def read_mcp(request):
    """The body, unparsed, and the MCP headers to pass on with it."""
    content_types = request.headers.getlist("content-type")
    encodings = request.headers.getlist("content-encoding")
    if (len(content_types) != 1 or content_types[0].split(";", 1)[0].strip().lower() != "application/json"
            or (encodings and [value.lower() for value in encodings] != ["identity"])):
        raise Failure(415, "unsupported_media")
    if request.url.query:
        raise Failure(400, "invalid_query")
    passed = {}
    for name in MCP_HEADERS:
        values = request.headers.getlist(name)
        if len(values) > 1 or (values and not re.fullmatch(r"[\x20-\x7e]{1,1024}", values[0])):
            raise Failure(400, "local_boundary_rejected")
        if values:
            passed[name] = values[0]
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > BODY_LIMIT:
            raise Failure(413, "body_too_large")
        body.extend(chunk)
    return bytes(body), passed


async def forward_mcp(client, session, body, passed, request_id):
    """Send one MCP request to the gateway with the MCP token and a fresh proof."""
    async with session.lock:
        for attempt in range(2):
            session.check_active()
            # Read once, as for a model request.
            token = session.mcp_token
            headers = {
                "authorization": f"DPoP {token}",
                "dpop": await sign(session, MCP_RESOURCE, token),
                "content-type": "application/json", "accept": "application/json",
                "accept-encoding": "identity", **passed,
            }
            response = await client.send(httpx.Request("POST", MCP_RESOURCE, headers=headers,
                                                       content=body), stream=True)
            try:
                ids = response.headers.get_list("request-id")
                valid_id = ids[0] if len(ids) == 1 and re.fullmatch(r"[0-9a-f]{32}", ids[0]) else None
                challenges = response.headers.get_list("www-authenticate")
                challenge = (response.status_code == 401 and len(challenges) == 1 and re.fullmatch(
                    r'DPoP error="use_dpop_nonce"(, [a-z_]+="[^"]*")*', challenges[0]) is not None)
                audit("mcp_gateway_nonce_required" if challenge else "mcp_gateway_response",
                      request_id, valid_id)
                if attempt == 0 and challenge:
                    try:
                        nonce, = response.headers.get_list("dpop-nonce")
                        if not re.fullmatch(r"[A-Za-z0-9_-]{75}", nonce):
                            raise ValueError
                        session.proof.remember_nonce(MCP_RESOURCE, response)
                    except ValueError:
                        raise Failure(502, "invalid_mcp_gateway_nonce") from None
                    continue
                # A refusal of the broker's own credential is not something Claude Code can fix.
                if response.status_code in (401, 403):
                    raise Failure(502, "mcp_gateway_refused_credential")
                reply = bytearray()
                async for chunk in response.aiter_raw():
                    if len(reply) + len(chunk) > BODY_LIMIT:
                        raise Failure(502, "invalid_mcp_gateway_response")
                    reply.extend(chunk)
                media = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if reply and (media != "application/json"
                              or response.headers.get("content-encoding", "identity").lower() != "identity"):
                    raise Failure(502, "invalid_mcp_gateway_response")
                return response.status_code, bytes(reply)
            finally:
                await response.aclose()


def tool_call_succeeded(status, reply):
    """Whether the gateway's answer to a tool call is a result that does not report an error.

    Only that one fact is read from the answer; nothing in it is kept or logged.
    """
    if status != 200:
        return False
    try:
        answer = json.loads(reply)
    except (ValueError, RecursionError):
        return False
    result = answer.get("result") if isinstance(answer, dict) and "error" not in answer else None
    return isinstance(result, dict) and result.get("isError", False) is False


def create_app(session, gateway, host, mcp_gateway=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    @app.post("/v1/messages")
    async def messages(request: Request):
        request_id = uuid.uuid4().hex
        try:
            check_local_request(request, session, host)
            async with asyncio.timeout(15):
                body, stream = await read_messages(request)
                body = mock_compatible_body(body)
        except TimeoutError:
            failure = Failure(400, "local_body_timeout")
            audit(failure.event, request_id)
            return error_response(failure, request_id)
        except Failure as failure:
            audit(failure.event, request_id)
            return error_response(failure, request_id)
        except ClientDisconnect:
            audit("client_disconnected", request_id)
            return Response(status_code=400)
        except Exception:
            # An error of no known kind is passed on, with a line that says the request failed.
            audit("invocation_failed", request_id)
            raise
        return BrokerInvocation(gateway, session, body, stream, request.url.query, request_id)

    if mcp_gateway is None:
        return app

    @app.post("/mcp")
    async def mcp(request: Request):
        request_id = uuid.uuid4().hex
        # Claude Code reports a turn as a success even when a tool call in it failed,
        # so the broker notes for itself how each tool call ends. The header is passed
        # on as it came; a spelling the gateway will refuse still counts as a call.
        claimed = [value.strip().lower() for value in request.headers.getlist("mcp-method")] == ["tools/call"]
        tool_call = succeeded = False
        try:
            try:
                check_local_request(request, session, host)
            except Failure as failure:
                # Only a caller that showed the session secret can mark the session.
                tool_call = claimed and failure.event == "session_expired"
                raise
            tool_call = claimed
            try:
                async with asyncio.timeout(MCP_BODY_TIMEOUT):
                    body, passed = await read_mcp(request)
            except TimeoutError:
                raise Failure(400, "local_body_timeout") from None
            try:
                async with asyncio.timeout(MCP_DEADLINE):
                    # The web server does not stop a request whose caller has left. A request
                    # not yet sent is then never sent; the wait for one already sent is given up.
                    status, reply = await until_finished_or_disconnected(
                        request, forward_mcp(mcp_gateway, session, body, passed, request_id))
            except (TimeoutError, httpx.TimeoutException):
                raise Failure(504, "mcp_gateway_timeout") from None
            except (httpx.HTTPError, OSError):
                # Also a broken connection the HTTP library did not wrap.
                raise Failure(502, "mcp_gateway_failed") from None
            succeeded = tool_call_succeeded(status, reply)
        except Failure as failure:
            audit(failure.event, request_id)
            return error_response(failure, request_id)
        except ClientDisconnect:
            audit("client_disconnected", request_id)
            return Response(status_code=400)
        except Exception:
            # An error of no known kind is passed on, with a line that says the request failed.
            audit("mcp_request_failed", request_id)
            raise
        finally:
            # However the request ended, also by an error nobody planned for.
            if tool_call and not succeeded:
                session.tool_failed = True
        audit("mcp_request_relayed", request_id)
        # None of the gateway's headers is passed on: its challenges describe a
        # credential Claude Code does not hold.
        headers = {"request-id": request_id, "cache-control": "no-store"}
        return Response(reply, status, headers, "application/json" if reply else None)

    return app


def child_env(url, secret, config_dir, *, text_only=False):
    env = {key: os.environ[key] for key in CHILD_ENV if key in os.environ}
    env.update(ANTHROPIC_BASE_URL=url, ANTHROPIC_AUTH_TOKEN=secret,
               CLAUDE_CONFIG_DIR=str(config_dir), CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
               DISABLE_TELEMETRY="1", DISABLE_ERROR_REPORTING="1", DISABLE_AUTOUPDATER="1",
               # Without this, an interactive Claude Code downloads its plugin list from the internet.
               CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL="1")
    if text_only:
        env.update(CLAUDE_CODE_MAX_OUTPUT_TOKENS=str(PROFILE_OUTPUT_TOKENS), MAX_THINKING_TOKENS="0",
                   CLAUDE_CODE_DISABLE_THINKING="1", CLAUDE_CODE_MAX_RETRIES="0",
                   CLAUDE_CODE_EFFORT_LEVEL="unset", CLAUDE_CODE_DISABLE_STRUCTURED_OUTPUTS="1",
                   DISABLE_PROMPT_CACHING="1")
    return env


class BrokerServer(uvicorn.Server):
    def capture_signals(self):
        # The launcher owns process signals and always supervises its child.
        return nullcontext()


def write_mcp_config(work, host, secret):
    """Tell Claude Code where its one MCP server is: this broker, and the session secret.

    A file, not an argument: other processes can read a program's arguments.
    """
    return write_private(work / "mcp.json", {"mcpServers": {MCP_SERVER: {
        "type": "http", "url": f"http://{host}/mcp", "headers": {"Authorization": f"Bearer {secret}"}}}})


def project_names(folder, windows):
    """The names under which Claude Code looks a folder up in its configuration.

    On Windows it writes the folder with forward slashes, and was seen (version
    2.1.341) to use the drive letter in both cases.
    """
    if not windows:
        return [folder]
    forward = folder.replace("\\", "/")
    return sorted({forward[:1].upper() + forward[1:], forward[:1].lower() + forward[1:]})


def seed_config(config, work):
    """Answer the three questions an interactive Claude Code asks on its first run.

    Its theme, its security notes, and whether it may trust the folder it starts in.
    This is the broker's own throwaway configuration and its own empty folder, not
    the person's settings.
    """
    return write_private(config / ".claude.json", {
        "hasCompletedOnboarding": True, "theme": "dark",
        "projects": {name: {"hasTrustDialogAccepted": True}
                     for name in project_names(str(work.resolve()), sys.platform == "win32")}})


def write_private(path, value):
    if sys.platform == "win32":
        with windows_private.create_private_file(path) as file:
            file.write(json.dumps(value).encode())
        return path
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as file:
        file.write(json.dumps(value))
    return path


async def read_report(stream, report):
    """From Claude Code's own account of its session: the MCP tools it listed, and its reply.

    Fills `report` as it reads, and reads to the end whatever arrives, so the child
    is never left blocked on a full pipe.
    """
    try:
        while line := await stream.readline():
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(event, dict):
                continue
            if (event.get("type") == "system" and event.get("subtype") == "init"
                    and isinstance(event.get("tools"), list) and "tools" not in report):
                report["tools"] = sorted(name for name in event["tools"] if isinstance(name, str)
                                         and re.fullmatch(r"mcp__[A-Za-z0-9_.-]{1,200}", name))
            elif event.get("type") == "result" and isinstance(event.get("result"), str):
                report["reply"], report["failed"] = event["result"], event.get("is_error") is True
    except ValueError:
        # A line longer than the limit. Stop interpreting, but keep reading so the
        # child is not blocked; whatever was not yet read stays missing.
        while await stream.read(65536):
            pass


@contextmanager
def held_log(hold):
    """Keep the broker's log lines until the end, then write them.

    For while Claude Code draws on the terminal the log would be written to.
    """
    root, records = logging.getLogger(), []
    if not hold:
        yield
        return
    writers, holder = root.handlers[:], logging.Handler()
    holder.emit = records.append
    root.handlers[:] = [holder]
    try:
        yield
    finally:
        root.handlers[:] = writers
        for record in records:
            root.handle(record)


def renewal_failure(error):
    """Which of three kinds a failed renewal is: the signer, no answer, or a refusal."""
    if isinstance(error, SignerFailed):
        return "signer"
    if isinstance(error, httpx.HTTPStatusError):
        return "unreachable" if error.response.status_code >= 500 else "refused"
    if isinstance(error, (LoginUnavailable, httpx.HTTPError, OSError, TimeoutError)):
        return "unreachable"
    if isinstance(error, Failure) and error.status >= 500:
        return "unreachable"
    # A refusal, a reply or token that fails a check, and anything not foreseen.
    return "refused"


async def keep_alive(session, renew=None, ends=None):
    """Keep an interactive session's tokens fresh, and return why it ended once they have expired.

    `renew` gets the next tokens and when they expire; `ends` is one hour after the
    sign-in. Without them the session lasts as long as its first tokens. The clock is
    read about once a second, so a computer that slept is noticed when it wakes.
    """
    reason, renewing, retry_at = "expired", renew is not None, 0
    while (now := time.time()) < session.expiry and session.active:
        if renewing and session.expiry >= ends - LAST_SECONDS:
            reason, renewing = "hour", False
        if renewing and now >= session.expiry - RENEW_BEFORE and now >= retry_at:
            try:
                # A try that outlasts the tokens is given up: the session is over by then.
                async with asyncio.timeout(session.expiry - now):
                    token, mcp_token, expiry = await renew()
            except Exception as error:
                reason = renewal_failure(error)
                if reason == "signer":
                    # As on a request: a signer that failed once is not asked again.
                    session.active = False
                    audit("session_renewal_signer_failed", uuid.uuid4().hex)
                    return reason
                audit(f"session_renewal_{'unavailable' if reason == 'unreachable' else 'refused'}",
                      uuid.uuid4().hex)
                renewing, retry_at = reason == "unreachable", time.time() + RETRY_AFTER
            else:
                expiry = min(expiry, ends)
                if time.time() >= session.expiry:
                    # The tokens ran out while the answer was on its way, as when the
                    # computer slept. A session that has ended stays ended.
                    reason = "expired"
                    break
                if expiry <= session.expiry:
                    # Nothing later is to be had: the sign-in has reached its end.
                    reason, renewing = "hour", False
                else:
                    # One step on the event loop: no request sees the new token for one
                    # target with the old token for the other.
                    session.token, session.mcp_token, session.expiry = token, mcp_token, expiry
                    reason = "expired"
                    audit("session_renewed", uuid.uuid4().hex)
        await asyncio.sleep(1)
    if not session.active:
        # A request found that the signer had failed.
        return "signer"
    return reason


async def launch(claude, model, session, gateway, *, text_only=False, mcp_gateway=None, terminal=None,
                 renew=None, ends=None, watch=None):
    """Run Claude Code against this broker until it exits or the session's token expires.

    With `terminal`, the open terminal the broker was started in, a person types:
    Claude Code is given no prompt and shares that terminal. With `renew` as well,
    the session's tokens are renewed until `ends`. `watch` is the task that looks after
    the signing helper; it is stopped when the session is over.
    """
    # The log goes to standard error. Sent to a file, it is written as it happens.
    with held_log(terminal is not None and os.isatty(2)), stage("set_up") as at:
        return await serve_claude(at, claude, model, session, gateway, text_only, mcp_gateway, terminal,
                                  renew, ends, watch)


async def serve_claude(at, claude, model, session, gateway, text_only, mcp_gateway, terminal, renew=None, ends=None,
                       watch=None):
    interactive = terminal is not None
    # A Claude Code that is stopped from outside can leave the terminal unusable.
    windows = sys.platform == "win32"
    if interactive:
        saved = broker_windows.console_modes() if windows else termios.tcgetattr(terminal)
    job = None
    ended = alive_task = None
    with tempfile.TemporaryDirectory(prefix="llm-broker-") as directory, socket.socket() as listener:
        work = Path(directory)
        if sys.platform == "win32":
            # Made private by the broker itself, whatever the temporary folder allows.
            work = windows_private.make_private_folder(work / "session")
            config = windows_private.make_private_folder(work / "config")
        else:
            config = work / "config"
            config.mkdir(mode=0o700)
        at.enter("listener")
        listener.bind((lab_addresses.LOOPBACK, 0))
        host = f"{lab_addresses.LOOPBACK}:{listener.getsockname()[1]}"
        server = BrokerServer(uvicorn.Config(create_app(session, gateway, host, mcp_gateway),
                                             proxy_headers=False, access_log=False, log_config=None,
                                             timeout_graceful_shutdown=2))
        server_task = asyncio.create_task(server.serve(sockets=[listener]))
        process = report_pipe = None
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if server_task.done():
                        await server_task
                        raise OSError("Local listener failed to start")
                    await asyncio.sleep(0.01)
            at.enter("ended")
            session.check_active()
            at.enter("claude_start")
            mcp_options, output = [], {}
            if interactive:
                seed_config(config, work)
                # Not "auto": in that mode Claude Code adds local folder paths to every request.
                mode = ["--permission-mode", "default"]
                if mcp_gateway is not None:
                    mcp_options = ["--mcp-config", str(write_mcp_config(work, host, session.secret)),
                                   "--allowedTools", f"mcp__{MCP_SERVER}"]
                if renew is None:
                    print("This session ends at", time.strftime("%H:%M:%S", time.localtime(session.expiry)),
                          "when its token expires.", flush=True)
                else:
                    print("This session ends at", time.strftime("%H:%M:%S", time.localtime(ends)),
                          "at the latest, one hour after the sign-in.", flush=True)
            else:
                mode = ["--print", "--no-session-persistence"]
            if mcp_gateway is not None and not interactive:
                # Built-in tools stay off; MCP tools are still listed. The report
                # format lets the broker say which tools Claude Code was shown.
                # Nobody is there to approve a tool call, so the tools of this broker's
                # own server are allowed; which ones exist is the MCP gateway's decision.
                mcp_options = ["--mcp-config", str(write_mcp_config(work, host, session.secret)),
                               "--allowedTools", f"mcp__{MCP_SERVER}",
                               "--output-format", "stream-json", "--verbose"]
                # The broker owns the pipe. If asyncio owned it, some Python versions
                # would not report the child's exit while anything it started still
                # held the pipe open.
                if windows:
                    reader, write_end = broker_windows.report_pipe(asyncio.get_running_loop(), REPORT_LIMIT)
                else:
                    read_end, write_end = os.pipe()
                    reader = asyncio.StreamReader(limit=REPORT_LIMIT)
                    report_pipe, _ = await asyncio.get_running_loop().connect_read_pipe(
                        lambda: asyncio.StreamReaderProtocol(reader), os.fdopen(read_end, "rb", 0))
                output = {"stdout": write_end, "stdin": asyncio.subprocess.DEVNULL}
            if windows:
                job = broker_windows.Job()
            try:
                prompt = [] if interactive else ["--", PROMPT if mcp_gateway is None else MCP_PROMPT]
                process = await asyncio.create_subprocess_exec(
                    claude, *mode, "--tools", "",
                    "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
                    "--settings", '{"disableAllHooks":true}', *mcp_options,
                    "--model", model, *prompt, cwd=work,
                    env=child_env(f"http://{host}", session.secret, config, text_only=text_only),
                    # An interactive Claude Code stays in the broker's session, so that it
                    # shares the terminal and hears when the window changes size.
                    start_new_session=not interactive, **output,
                    # On Windows it does not run until it is in the job: see `Job.add`.
                    **({"creationflags": broker_windows.START_SUSPENDED} if windows else {}),
                    # Claude Code's own error output belongs on the screen, not in the
                    # broker's log, which standard error may be sent to.
                    **({"stderr": asyncio.subprocess.STDOUT} if interactive else {}),
                )
            finally:
                if output:
                    os.close(write_end)
            if windows:
                # Claude Code has not run yet. Whatever it starts is in the job with it.
                job.add(process.pid)
            at.enter("session")
            report, report_task = {}, None
            if output:
                report_task = asyncio.create_task(read_report(reader, report))
            child_task = asyncio.create_task(process.wait())
            try:
                if interactive:
                    # A person's session is over when its tokens are, renewed or not.
                    alive_task = asyncio.create_task(keep_alive(session, renew, ends))
                    done, _ = await asyncio.wait({child_task, server_task, alive_task},
                                                 return_when=asyncio.FIRST_COMPLETED)
                    if alive_task in done and child_task not in done and server_task not in done:
                        ended = alive_task.result()
                        if ended == "signer":
                            ended = None
                            raise signer_stopped()
                        audit("session_ended", uuid.uuid4().hex)
                        return 0
                else:
                    # A fixed prompt gets a minute past the token's end to report a refusal.
                    async with asyncio.timeout(max(1, session.expiry - time.time()) + 60):
                        done, _ = await asyncio.wait({child_task, server_task},
                                                     return_when=asyncio.FIRST_COMPLETED)
                if child_task not in done:
                    at.enter("listener")
                    raise OSError("Local listener stopped unexpectedly")
                if not session.active:
                    # A request found that the signer had failed, and Claude Code left over it.
                    raise signer_stopped()
                if watch is not None:
                    # Claude Code has left, so what it said stands whatever becomes of the helper.
                    watch.cancel()
                if report_task is None:
                    return child_task.result()
                # Something the child started may still hold its output open; what
                # has been read by then is the report.
                await asyncio.wait({report_task}, timeout=5)
                if session.tool_failed:
                    print("A tool call failed or was refused", file=sys.stderr)
                if "tools" not in report or "reply" not in report:
                    print("Claude Code's session report could not be read", file=sys.stderr)
                    return child_task.result() or 1
                print("MCP tools:", ", ".join(report["tools"]) or "none")
                print(report["reply"])
                return child_task.result() or int(report["failed"] or session.tool_failed)
            finally:
                for task in (report_task, alive_task):
                    if task is not None:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
        finally:
            at.enter("clear_up", sys.exception())
            session.active = False
            if watch is not None:
                # From here on a helper that stops, as it does of the same Ctrl-C, changes nothing.
                watch.cancel()
            server.should_exit = True
            if report_pipe is not None:
                report_pipe.close()

            def stop(how):
                # A fixed-prompt child leads a group of its own, which can outlive it. An
                # interactive one is a single process, signalled only while it runs:
                # afterwards its number may belong to another program.
                if windows:
                    # Windows has one way to end the job, and it is not a request.
                    job.end()
                    return
                try:
                    if not interactive:
                        os.killpg(process.pid, how)
                    elif process.returncode is None:
                        os.kill(process.pid, how)
                except ProcessLookupError:
                    pass

            try:
                if process is not None:
                    stop(signal.SIGTERM)
                    try:
                        await asyncio.wait_for(process.wait(), timeout=2)
                    except TimeoutError:
                        stop(KILL)
                        await process.wait()
            finally:
                # Reached too when the broker is told to stop a second time while it waits.
                if interactive:
                    if process is not None:
                        stop(KILL)
                    if windows:
                        broker_windows.restore_console(saved)
                    else:
                        termios.tcsetattr(terminal, termios.TCSAFLUSH, saved)
                if job is not None:
                    job.close()
            if ended:
                print(f"\nThis session is over: {ENDINGS[ended]} "
                      "Start the broker again for a new session.", flush=True)
            await asyncio.wait_for(server_task, timeout=5)


def signer_stopped():
    return broker_reasons.mark(OSError("Signing helper stopped"), "signer_stopped")


async def supervise_signer(proof, owner):
    """Stop the run when the signing helper has stopped. Done, and not cancelled, only if it did so."""
    while proof.process.poll() is None:
        await asyncio.sleep(0.1)
    # Ctrl-C reaches the helper as well, perhaps before the broker. A run that is being
    # stopped already is not stopped again: that would break off its clearing-up.
    await asyncio.sleep(0.1)
    while owner.cancelling():
        await asyncio.sleep(0.1)
    owner.cancel()


async def verified(trust, proof, token, mcp_token):
    """Check tokens the authorization server gave, the first or renewed; return when they expire."""
    claims = await validate_access_token(token, trust, "DPoP")
    enforce_policy(claims, "DPoP")
    if not hmac.compare_digest(claims["cnf"]["jkt"], proof.jkt):
        raise ValueError("Gateway token has wrong key binding")
    expiry = claims["exp"]
    if mcp_token is not None:
        # The same checks as the model token, for the MCP gateway's audience and scope.
        mcp_claims = await validate_access_token(mcp_token, trust, "DPoP", MCP_RESOURCE)
        enforce_policy(mcp_claims, "DPoP", MCP_SCOPE)
        if not hmac.compare_digest(mcp_claims["cnf"]["jkt"], proof.jkt):
            raise ValueError("MCP token has wrong key binding")
        expiry = min(expiry, mcp_claims["exp"])
    return expiry


async def run(args, claude, token, proof, mcp_token=None, renewal=None):
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    if sys.platform == "win32":
        # Windows has no such signal. Its requests to stop arrive on another thread.
        requests = broker_windows.StopRequests(lambda: loop.call_soon_threadsafe(task.cancel))
    else:
        loop.add_signal_handler(signal.SIGTERM, task.cancel)
    monitor = None
    if hasattr(proof, "process"):
        monitor = asyncio.create_task(supervise_signer(proof, task))
    try:
        with stage("authority"):
            authority_client = https_client(args.as_ca)
        with stage("gateway"):
            gateway_client = https_client(args.gateway_ca)
        with stage("mcp_gateway"):
            mcp_client = https_client(args.mcp_gateway_ca) if mcp_token is not None else nullcontext()
        async with authority_client as authority, gateway_client as gateway, mcp_client as mcp_gateway:
            trust = Trust(authority, dpop=True)
            with stage("tokens"):
                expiry = await verified(trust, proof, token, mcp_token)
            with stage("gateway"):
                (await gateway.get(GATEWAY.removesuffix("/v1/messages") + "/health")).raise_for_status()
            if mcp_token is not None:
                with stage("mcp_gateway"):
                    (await mcp_gateway.get(MCP_RESOURCE.removesuffix("/mcp") + "/health")).raise_for_status()
            audit("exchange_verified", uuid.uuid4().hex)

            async def renew():
                # The sign-in and exchange code blocks, so it runs beside the event loop.
                renewed, renewed_mcp = await asyncio.to_thread(renewal.renew)
                if (renewed_mcp is None) != (mcp_token is None):
                    raise ValueError("Renewed tokens are not for the same targets")
                return renewed, renewed_mcp, await verified(trust, proof, renewed, renewed_mcp)

            return await launch(claude, args.model, Session(token, proof, expiry, mcp_token=mcp_token),
                                gateway, text_only=getattr(args, "text_only", False), mcp_gateway=mcp_gateway,
                                terminal=sys.stdin.fileno() if getattr(args, "interactive", False) else None,
                                renew=renew if renewal is not None else None,
                                ends=renewal.ends if renewal is not None else None, watch=monitor)
    except (asyncio.CancelledError, Exception) as error:
        # Stopped once, by the watcher, and not by a person as well.
        if monitor is not None and monitor.done() and not monitor.cancelled() and task.cancelling() == 1:
            raise signer_stopped() from error
        raise
    finally:
        if monitor is not None:
            monitor.cancel()
            await asyncio.gather(monitor, return_exceptions=True)
            # A proof may still be waited for on a worker thread, for a caller who has
            # left, and the event loop does not end before its threads have. Closing the
            # helper ends such a wait at once.
            proof.close()
        if sys.platform == "win32":
            requests.finished()
        else:
            loop.remove_signal_handler(signal.SIGTERM)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    lab_addresses.option(parser)
    parser.add_argument("client_dir", type=Path)
    parser.add_argument("--keycloak-ca", required=True)
    parser.add_argument("--as-ca", required=True)
    parser.add_argument("--gateway-ca", required=True)
    parser.add_argument("--claude", default="claude")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--secure-signer", type=Path)
    parser.add_argument("--text-only", action="store_true", help="Use the bounded profile the Bedrock backend needs")
    parser.add_argument("--mcp-gateway-ca",
                        help="Also give Claude Code the MCP gateway's tools, through this broker")
    parser.add_argument("--interactive", action="store_true",
                        help="Start Claude Code on this terminal for a person to type, for up to an hour")
    args = parser.parse_args()
    if args.interactive and not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.error("--interactive needs a terminal")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    for logger in ("httpx", "httpcore"):
        logging.getLogger(logger).setLevel(logging.WARNING)
    proof = renewal = None
    try:
        if args.secure_signer is not None:
            from hardware_signer import HardwareProofClient, OtherAddresses
            try:
                with stage("helper"):
                    proof = HardwareProofClient(args.secure_signer.resolve(strict=True))
            except OtherAddresses as error:
                built = ".env.native/secure-signer" + (".exe" if sys.platform == "win32" else "")
                print("The signing helper was not built for the addresses this broker was started "
                      "with. Build it again: in components/broker run `uv run python native/build_signer.py "
                      f"-o {built}`, with the same `--addresses FILE` as the broker if it "
                      "has one, then start the broker again.", file=sys.stderr)
                error.broker_stage = broker_reasons.ADVISED
                raise
        audit("hardware_signer_selected" if proof is not None else "software_signer_selected", uuid.uuid4().hex)
        claude = shutil.which(args.claude)
        if claude is None:
            raise broker_reasons.mark(OSError("Claude Code executable unavailable"), "claude_missing")
        token, mcp_token, proof, renewal = acquire(args, proof)
        return asyncio.run(run(args, str(Path(claude).absolute()), token, proof, mcp_token, renewal))
    except (KeyboardInterrupt, asyncio.CancelledError):
        audit("session_cancelled", uuid.uuid4().hex)
        return 130
    except Exception as error:
        why = broker_reasons.reason(error)
        if why is not None:
            print("The broker stopped:", why, file=sys.stderr)
        audit("session_failed", uuid.uuid4().hex)
        return 1
    finally:
        if renewal is not None:
            renewal.close()
        if args.secure_signer is not None and proof is not None:
            proof.close()


if __name__ == "__main__":
    raise SystemExit(main())
