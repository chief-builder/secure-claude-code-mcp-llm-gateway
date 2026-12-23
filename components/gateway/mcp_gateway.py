"""Loopback MCP gateway for the synthetic lab: DPoP-bound tokens and per-tool rules."""

import argparse
import asyncio
import base64
import binascii
import json
import logging
import os
import re
import sqlite3
import ssl
import stat
import uuid
from contextlib import asynccontextmanager
from importlib.metadata import version
from pathlib import Path
from typing import NamedTuple

import httpx
import uvicorn
from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse, Response

# The token, proof and replay checks are the model gateway's own, not copies of them.
import lab_addresses
from dpop import InvalidProof, NonceRequired, Verifier, nonce_key
from exchange import ReplayStore
from foundation import ISSUER, MCP_RESOURCE, MCP_SCOPE, FoundationError
from gateway import (Failure, Trust, access_credential, enforce_policy, record_proof, strict_json,
                     until_finished_or_disconnected, validate_access_token)

VERSION = "2026-07-28"
UPSTREAM = lab_addresses.MOCK_TOOLS + "/mcp"
# GitHub's own tool server: the one server outside the lab, at an address no file can change.
GITHUB = lab_addresses.GITHUB_TOOLS
# The tool servers this gateway knows. A policy file can name these and no other.
ADDRESSES = {"mock": UPSTREAM, "github": GITHUB}
SERVERS = tuple(ADDRESSES)
# A fine-grained personal access token. A classic one (ghp_) cannot be limited to
# public repositories, so it is not accepted.
GITHUB_TOKEN = re.compile(r"github_pat_[A-Za-z0-9_]{20,243}", re.ASCII)
METADATA_PATH = "/.well-known/oauth-protected-resource/mcp"
METADATA = MCP_RESOURCE.removesuffix("/mcp") + METADATA_PATH
BODY_LIMIT = REPLY_LIMIT = 1024 * 1024
# What the tools of a joined list may take, written out: the reply around them is small.
LIST_ROOM = REPLY_LIMIT - 1024
DEADLINE = 30
MAX_PAGES = 20
REPLAY_DATABASE = "mcp-gateway-request-proof-replay.sqlite3"
PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
SERVER_INFO = "io.modelcontextprotocol/serverInfo"
NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}", re.ASCII)
METHODS = ("server/discover", "tools/list", "tools/call")
LOG = logging.getLogger("uvicorn.error")

HEADER_MISMATCH, UNSUPPORTED_VERSION, INVALID_PARAMS, METHOD_NOT_FOUND = -32020, -32022, -32602, -32601


class RpcError(Exception):
    """A refusal that is reported to the caller as a JSON-RPC error."""

    def __init__(self, status, code, message, event, call_id, data=None):
        self.status = status
        self.event = event
        self.body = {"jsonrpc": "2.0", "id": call_id, "error": {"code": code, "message": message}}
        if data is not None:
            self.body["error"]["data"] = data


def audit(event, request_id, subject=None, tool=None, server=None, reason=None):
    # The subject comes from a verified token and the tool from the policy file. A
    # server is one of this gateway's own names and a reason one of its own events.
    # Nothing chosen by the caller is written, and never arguments or results.
    line = f"mcp_gateway event={event} request_id={request_id}"
    if subject is not None:
        line += f" subject={subject if NAME.fullmatch(subject) else 'unprintable'}"
    if tool is not None:
        line += f" tool={tool}"
    if server is not None:
        line += f" server={server} reason={reason}"
    LOG.info(line)


class ToolPolicy(NamedTuple):
    owners: dict  # tool name -> the one server that owns it
    users: dict  # user -> the names of the tools that user may use


def load_tool_policy(path):
    """Read which server owns each tool and which tools each user may use.

    Anything unexpected stops startup: a server this gateway does not know, a tool
    given to two servers, a user given a tool that no server owns.
    """
    data = strict_json(Path(path).read_bytes())
    servers, tools = data.get("servers"), data.get("tools")
    if set(data) != {"servers", "tools"} or not isinstance(servers, dict) or not isinstance(tools, dict):
        raise ValueError("Tool policy must be an object with two fields, servers and tools")

    def tool_names(names):
        # Each name is checked to be text before the names are compared with each other.
        if (not isinstance(names, list)
                or not all(isinstance(name, str) and NAME.fullmatch(name) for name in names)
                or len(set(names)) != len(names)):
            raise ValueError("Invalid tool policy entry")
        return frozenset(names)

    owners = {}
    for server, names in servers.items():
        if server not in SERVERS:
            raise ValueError("Tool policy names a tool server this gateway does not know")
        for name in tool_names(names):
            if name in owners:
                raise ValueError("Tool policy gives one tool to two tool servers")
            owners[name] = server
    users = {}
    for subject, names in tools.items():
        if not NAME.fullmatch(subject):
            raise ValueError("Invalid tool policy entry")
        users[subject] = tool_names(names)
        if not users[subject] <= owners.keys():
            raise ValueError("Tool policy gives a user a tool that no tool server owns")
    return ToolPolicy(owners, users)


def github_users(policy):
    """The users the policy gives at least one of GitHub's tools."""
    return [subject for subject, names in policy.users.items()
            if any(policy.owners[name] == "github" for name in names)]


def load_github_tokens(directory, subjects):
    """Read a GitHub token for each of these users: one file each, named for the user, in one folder.

    The folder and each file must be this user's alone, as a key file must: a file
    that others can read, a link, or a file with a second name is refused. No other
    file in the folder is opened. A missing folder or file is an OSError.
    """
    tokens = {}
    # A path that ends in a slash is followed through a link, so the slash comes off first.
    folder = os.open(os.fspath(directory).rstrip("/") or "/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(folder)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("The GitHub token folder must be owned by the current user with mode 0700")
        for subject in subjects:
            # A policy's user names have no path in them. Checked here as well, since a
            # name is used as a file name: it must not lead out of the folder.
            if not NAME.fullmatch(subject):
                raise ValueError("Not a user name")
            fd = os.open(subject, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
            with os.fdopen(fd, "rb") as source:
                info = os.fstat(source.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                        or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
                    raise ValueError("A GitHub token must be an owner-only regular file")
                # The line end an editor leaves is not part of the token. Its form is checked by create_app.
                tokens[subject] = source.read(512).decode("ascii").removesuffix("\n")
    finally:
        os.close(folder)
    return tokens


def sendable_json(body):
    """Strict JSON that can also be written back out.

    Python reads an out-of-range number as infinity and accepts half of a character
    pair, and neither can be sent on. Refusing them here means a request or a reply
    is refused as malformed instead of failing later, when it is relayed.
    """
    data = strict_json(body)
    json.dumps(data, allow_nan=False, ensure_ascii=False).encode("utf-8")
    return data


def header_text(value):
    """Decode the MCP specification's Base64 form of a header value, if used."""
    match = re.fullmatch(r"=\?base64\?([A-Za-z0-9+/]*={0,2})\?=", value)
    if match is None:
        return value
    try:
        return base64.b64decode(match[1], validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        raise ValueError("Invalid encoded header") from None


async def read_request(request):
    """Return (id, method, params) once the headers are known to agree with the body."""
    content_types = request.headers.getlist("content-type")
    encodings = request.headers.getlist("content-encoding")
    if (len(content_types) != 1 or content_types[0].split(";", 1)[0].strip().lower() != "application/json"
            or (encodings and [value.lower() for value in encodings] != ["identity"])):
        raise Failure(415, "unsupported_media")
    if request.url.query:
        raise Failure(400, "invalid_query")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > BODY_LIMIT:
            raise Failure(413, "body_too_large")
        body.extend(chunk)
    try:
        data = sendable_json(body)
    except (FoundationError, ValueError, RecursionError):
        raise Failure(400, "invalid_json") from None
    call_id, method, params = data.get("id"), data.get("method"), data.get("params")
    # One request with an id: no notifications, and a batch is not a JSON object.
    if (set(data) != {"jsonrpc", "id", "method", "params"} or data["jsonrpc"] != "2.0"
            or type(call_id) not in (str, int) or not isinstance(method, str)):
        raise Failure(400, "invalid_request")

    def refuse(code, message, event, data=None):
        return RpcError(400, code, message, event, call_id, data)

    meta = params.get("_meta") if isinstance(params, dict) else None
    if not isinstance(meta, dict) or not isinstance(meta.get(CAPABILITIES), dict):
        raise refuse(INVALID_PARAMS, "Invalid params", "invalid_params")
    mismatch = refuse(HEADER_MISMATCH, "Headers do not match the request body", "header_mismatch")
    # Without this header a tool server may skip the header checks altogether, so a
    # missing or different value is refused here and never forwarded.
    versions = request.headers.getlist("mcp-protocol-version")
    if len(versions) != 1 or versions[0] != meta.get(PROTOCOL_VERSION):
        raise mismatch
    if versions[0] != VERSION:
        raise refuse(UNSUPPORTED_VERSION, "Unsupported protocol version", "unsupported_version",
                     {"supported": [VERSION], "requested": versions[0]})
    if request.headers.getlist("mcp-method") != [method]:
        raise mismatch
    names = request.headers.getlist("mcp-name")
    if method == "tools/call":
        if not isinstance(params.get("name"), str):
            raise refuse(INVALID_PARAMS, "Invalid params", "invalid_params")
        try:
            if len(names) != 1 or header_text(names[0]) != params["name"]:
                raise ValueError
        except ValueError:
            raise mismatch from None
    elif names:
        raise mismatch
    return call_id, method, params


# Arguments a server wants repeated as request headers, as the protocol lets a tool
# ask with `x-mcp-header`. GitHub's tools mark these two and no other (its tool list,
# recorded on 2026-12-18), and refuse a call that has one without its header.
REPEATED = {"github": ("owner", "repo")}
PLAIN_HEADER = re.compile(r"[!-~]([ -~]*[!-~])?", re.ASCII)


def header_value(text):
    """A text argument as a header value: as it is when it is plain, otherwise in the protocol's Base64 form."""
    if PLAIN_HEADER.fullmatch(text) and not (text.startswith("=?base64?") and text.endswith("?=")):
        return text
    return "=?base64?" + base64.b64encode(text.encode("utf-8")).decode("ascii") + "?="


def upstream_request(server, credential, method, params, cursor=None):
    """Build a tool server's request from named fields only.

    Nothing of the caller's request is passed on as received: not its token or
    proof, and not its capabilities, so a tool server cannot ask the user for input.
    Nothing names the user either. The cursor is the tool server's own marker for
    the next page of its tool list. For GitHub's server, two of a call's arguments
    are also written as headers, which says nothing the body does not.
    """
    sent = {"_meta": {PROTOCOL_VERSION: VERSION, CAPABILITIES: {}}}
    headers = {"authorization": f"Bearer {credential}", "content-type": "application/json",
               "accept": "application/json, text/event-stream", "accept-encoding": "identity",
               "mcp-protocol-version": VERSION, "mcp-method": method}
    if method == "tools/call":
        sent["name"], sent["arguments"] = params["name"], params.get("arguments", {})
        headers["mcp-name"] = params["name"]
        for name in REPEATED.get(server, ()):
            value = sent["arguments"].get(name)
            # The protocol repeats text, whole numbers and true or false. These two are text.
            if isinstance(value, str):
                headers[f"mcp-param-{name}"] = header_value(value)
    elif cursor is not None:
        sent["cursor"] = cursor
    return httpx.Request("POST", ADDRESSES[server], headers=headers,
                         json={"jsonrpc": "2.0", "id": 1, "method": method, "params": sent})


def complete_result(reply):
    result = reply.get("result")
    if (set(reply) != {"jsonrpc", "id", "result"} or reply["jsonrpc"] != "2.0" or reply["id"] != 1
            or type(reply["id"]) is not int or not isinstance(result, dict)
            or result.get("resultType") != "complete"):
        # Includes a request for user input and a task handle.
        raise ValueError
    return result


def tool_page(reply):
    """One page of a tool list: its tools, and the marker for the next page if there is one."""
    result = complete_result(reply)
    tools, cursor = result.get("tools"), result.get("nextCursor")
    if (not isinstance(tools, list) or not isinstance(cursor, (str, type(None)))
            or not all(isinstance(tool, dict) and isinstance(tool.get("name"), str) for tool in tools)):
        raise ValueError
    return tools, cursor


def call_result(reply):
    """Keep only the fields of a tool's result that the caller may see."""
    result = complete_result(reply)
    content, structured = result.get("content"), result.get("structuredContent")
    if (not isinstance(content, list) or not all(isinstance(item, dict) for item in content)
            or type(result.get("isError", False)) is not bool
            or not isinstance(structured, (dict, list, type(None)))):
        # A list is what a tool whose output is a list sends, as GitHub's list_commits does.
        raise ValueError
    kept = {"resultType": "complete", "content": content, "isError": result.get("isError", False)}
    if structured is not None:
        kept["structuredContent"] = structured
    return kept


def one_event(body):
    """The data of an event stream that holds exactly one event, and a refusal of every other stream.

    A tool server may answer with a stream where one JSON object would do. Only that
    use of a stream is read: `data` lines, at most one `event` line that says
    `message`, the blank line that ends the event, and then the end of the stream.
    A second event, a comment, any other field, or an event that is never ended is
    refused, so progress messages and requests to the user never get a reading.
    """
    lines = body.decode("utf-8").replace("\r\n", "\n").split("\n")
    # An ended event leaves two empty texts: after its last line, and after its blank line.
    if "\r" in "".join(lines) or lines[-2:] != ["", ""]:
        raise ValueError
    kinds, data = [], []
    for line in lines[:-2]:
        field, colon, value = line.partition(":")
        if not colon or field not in ("event", "data"):
            # Also a blank line: an event ended here, and something follows it.
            raise ValueError
        (data if field == "data" else kinds).append(value.removeprefix(" "))
    if not data or kinds not in ([], ["message"]):
        raise ValueError
    return "\n".join(data).encode("utf-8")


async def fetch(client, request, limit):
    """Send one request to the tool server. Return its JSON reply and the reply's size."""
    upstream = await client.send(request, stream=True)
    try:
        kind = upstream.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if (upstream.status_code != 200 or kind not in ("application/json", "text/event-stream")
                or upstream.headers.get("content-encoding", "identity").lower() != "identity"):
            raise ValueError
        body = bytearray()
        async for chunk in upstream.aiter_raw():
            if len(body) + len(chunk) > limit:
                raise ValueError
            body.extend(chunk)
    finally:
        await upstream.aclose()
    # Either form holds one JSON answer, and the answer passes the same checks.
    return sendable_json(body if kind == "application/json" else one_event(bytes(body))), len(body)


async def list_server(client, server, credential):
    """Every tool one server offers, from all the pages of its list."""
    tools, cursor, room = [], None, REPLY_LIMIT
    for _ in range(MAX_PAGES):
        reply, size = await fetch(client, upstream_request(server, credential, "tools/list", {}, cursor), room)
        page, cursor = tool_page(reply)
        tools += page
        room -= size
        if cursor is None:
            break
    else:
        raise ValueError
    if len({tool["name"] for tool in tools}) != len(tools):
        raise ValueError
    return tools


async def call_server(client, request):
    reply, _ = await fetch(client, request, REPLY_LIMIT)
    return call_result(reply)


async def reached(work):
    """Wait for one tool server, within the deadline. What goes wrong there becomes a Failure."""
    try:
        async with asyncio.timeout(DEADLINE):
            return await work
    except (TimeoutError, httpx.TimeoutException):
        raise Failure(504, "upstream_timeout") from None
    except (httpx.HTTPError, OSError):
        # Also an operating-system error httpx did not wrap. Left alone, the request
        # handler would take it for a failure of the replay store.
        raise Failure(502, "upstream_failed") from None
    except (FoundationError, ValueError, RecursionError):
        # Also a status other than 200, which is what a tool server that refuses the
        # gateway's credential answers. That is this server failing, not the caller.
        raise Failure(502, "invalid_upstream_response") from None
    except httpx.StreamError:
        # A mistake in how this code, or a test's stand-in, used a reply. Not the tool server's doing.
        raise
    except RuntimeError:
        # What a transport raises when it is closed under a request.
        raise Failure(502, "upstream_failed") from None


async def forward(clients, credential, owners, method, params, allowed, failed):
    """Send a call to the server that owns the tool, or join the lists of the servers that own the caller's tools.

    `credential` gives what a named server is sent for this caller. `failed` is
    filled with each server that gave no usable list, and why.
    """
    if method == "tools/call":
        server = owners[params["name"]]
        try:
            call = upstream_request(server, credential(server), method, params)
        except RecursionError:
            # The caller's arguments were read but cannot be written out again here.
            # That is the caller's request, not a reply from the tool server.
            raise Failure(400, "invalid_json") from None
        return await reached(call_server(clients[server], call))
    # Every page of every server is fetched here and the caller gets one list. Filtering
    # page by page would show, through empty pages and markers, that tools are hidden.
    # A server that owns none of the caller's tools is not asked at all.
    asked = [server for server in SERVERS if any(owners[name] == server for name in allowed)]
    lists = await asyncio.gather(*(reached(list_server(clients[server], server, credential(server)))
                                   for server in asked), return_exceptions=True)
    tools, room = [], LIST_ROOM
    for server, listed in zip(asked, lists):
        if isinstance(listed, Failure):
            failed.append((server, listed))
        elif isinstance(listed, BaseException):
            raise listed
        else:
            # A server's tool counts only under a name the policy gives to that server,
            # so one server cannot offer a tool in the other's name.
            kept = [tool for tool in listed if tool["name"] in allowed and owners[tool["name"]] == server]
            # The joined list has one limit, measured as it will be written: what a
            # server sent can be longer written out again. A server whose tools no
            # longer fit is left out, and the servers before it keep theirs.
            size = len(json.dumps(kept, ensure_ascii=False).encode("utf-8"))
            if size > room:
                failed.append((server, Failure(502, "invalid_upstream_response")))
            else:
                tools += kept
                room -= size
    if asked and len(failed) == len(asked):
        # No server answered. One that did would have kept its tools on the list.
        raise failed[0][1]
    # Private and uncached: the list differs per user, whatever a tool server says.
    return {"resultType": "complete", "tools": tools, "ttlMs": 0, "cacheScope": "private"}


def refusal(failure, request_id):
    headers = {"request-id": request_id, "cache-control": "no-store"}
    if failure.challenge:
        # The model gateway's challenge for this kind of refusal, plus the scope to ask
        # for and where to find the metadata, as the MCP specification asks.
        challenge = failure.challenge + ("," if " " in failure.challenge else "")
        if "scope=" not in challenge:
            challenge += f' scope="{MCP_SCOPE}",'
        headers["www-authenticate"] = f'{challenge} resource_metadata="{METADATA}"'
    if failure.nonce is not None:
        headers["dpop-nonce"] = failure.nonce
    return Response(status_code=failure.status, headers=headers)


def create_app(as_ca, upstream_credential, policy, *, dpop_nonce_key, dpop_replay_dir, github_tokens=None,
               trust_transport=None, upstream_transport=None, github_transport=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]{22,128}", upstream_credential):
        raise ValueError("Set a disposable credential for the tool server")
    if (not set(policy.owners.values()) <= set(SERVERS)
            or not all(names <= policy.owners.keys() for names in policy.users.values())):
        raise ValueError("Tool policy gives a tool no tool server this gateway knows")
    # GitHub is sent the token of the user who asks, so each user with one of its tools
    # needs a token, and no two users the same one. Other users' tokens are not kept.
    tokens = {subject: (github_tokens or {}).get(subject) for subject in github_users(policy)}
    if (not all(isinstance(token, str) and GITHUB_TOKEN.fullmatch(token) for token in tokens.values())
            or len(set(tokens.values())) != len(tokens)):
        raise ValueError("Each user with a GitHub tool needs a fine-grained GitHub token of their own")

    def credential(server, subject):
        """What this tool server is sent for this user. A credential is chosen nowhere else."""
        return upstream_credential if server == "mock" else tokens[subject]

    if dpop_nonce_key is None or dpop_replay_dir is None:
        raise ValueError("The MCP gateway runs only with DPoP")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cafile=as_ca)
    discovery = {
        "resultType": "complete", "supportedVersions": [VERSION],
        "capabilities": {"tools": {"listChanged": False}}, "ttlMs": 0, "cacheScope": "private",
        "_meta": {SERVER_INFO: {"name": "lab-mcp-gateway", "version": version("secure-claude-code-lab")}},
    }

    @asynccontextmanager
    async def lifespan(app):
        async with (
            httpx.AsyncClient(verify=tls, trust_env=False, follow_redirects=False,
                              timeout=3, transport=trust_transport) as authority,
            httpx.AsyncClient(trust_env=False, follow_redirects=False,
                              timeout=httpx.Timeout(15, connect=2), transport=upstream_transport) as upstream,
            # The one connection out of the lab: the server's certificate is checked against
            # the HTTP library's list of authorities, and no redirect or proxy is followed.
            httpx.AsyncClient(verify=True, trust_env=False, follow_redirects=False,
                              timeout=httpx.Timeout(15, connect=5), transport=github_transport) as outside,
        ):
            app.state.verifier = Verifier(MCP_RESOURCE, nonce_key(dpop_nonce_key))
            app.state.replay = ReplayStore(dpop_replay_dir, REPLAY_DATABASE)
            app.state.trust = Trust(authority, dpop=True)
            app.state.upstream = {"mock": upstream, "github": outside}
            yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
                  redirect_slashes=False)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get(METADATA_PATH)
    async def metadata():
        return {"resource": MCP_RESOURCE, "authorization_servers": [ISSUER],
                "scopes_supported": [MCP_SCOPE], "bearer_methods_supported": [],
                "dpop_bound_access_tokens_required": True,
                "dpop_signing_alg_values_supported": ["ES256"]}

    @app.post("/mcp")
    async def mcp(request: Request):
        request_id = uuid.uuid4().hex
        subject = tool = None
        failed = []
        outgoing = {"request-id": request_id, "cache-control": "no-store"}
        try:
            if "origin" in request.headers:
                raise Failure(403, "origin_rejected")
            token = access_credential(request, "DPoP")
            claims = await validate_access_token(token, app.state.trust, "DPoP", MCP_RESOURCE)
            if request.scope["scheme"] != "https":
                raise InvalidProof
            proof = app.state.verifier.validate(request.headers.getlist("dpop"), token=token,
                                                 binding=claims["cnf"]["jkt"])
            enforce_policy(claims, "DPoP", MCP_SCOPE)
            subject = claims["sub"]
            call_id, method, params = await read_request(request)
            await run_in_threadpool(record_proof, app.state.replay, proof, claims["exp"])
            # A user the policy does not name is a valid caller with no tools.
            allowed = policy.users.get(subject, frozenset())
            if method not in METHODS:
                raise RpcError(404, METHOD_NOT_FOUND, "Method not found", "method_refused", call_id)
            if method == "server/discover":
                result = discovery
            else:
                if method == "tools/call":
                    # The same reply whether the tool exists or not, and nothing is forwarded.
                    if params["name"] not in allowed:
                        raise RpcError(200, INVALID_PARAMS, "Unknown tool", "tool_refused", call_id)
                    tool = params["name"]
                    valid = isinstance(params.get("arguments", {}), dict)
                else:
                    # This gateway never hands out a page marker, so none is valid.
                    valid = "cursor" not in params
                if not valid:
                    raise RpcError(400, INVALID_PARAMS, "Invalid params", "invalid_params", call_id)
                result = await until_finished_or_disconnected(request, forward(
                    app.state.upstream, lambda server: credential(server, subject), policy.owners,
                    method, params, allowed, failed))
                # A list that is still answered says which server it had to leave out. A list
                # that no server answered is logged below as the failure it is.
                for server, failure in failed:
                    audit("tool_server_failed", request_id, subject, server=server, reason=failure.event)
        except RpcError as error:
            audit(error.event, request_id, subject)
            return JSONResponse(error.body, error.status, outgoing)
        except Failure as failure:
            audit(failure.event, request_id, subject, tool)
            return refusal(failure, request_id)
        except NonceRequired as challenge:
            audit("dpop_nonce_required", request_id)
            return refusal(Failure(401, "dpop_nonce_required", 'DPoP error="use_dpop_nonce"',
                                   challenge.nonce), request_id)
        except InvalidProof:
            audit("dpop_rejected", request_id)
            return refusal(Failure(401, "dpop_rejected", 'DPoP error="invalid_dpop_proof"'), request_id)
        except (FoundationError, sqlite3.Error, OSError):
            audit("replay_unavailable", request_id, subject)
            return refusal(Failure(503, "replay_unavailable"), request_id)
        except ClientDisconnect:
            audit("client_disconnected", request_id, subject, tool)
            return Response(status_code=400)
        except Exception:
            # An error of no known kind is passed on, with a line that says the request failed.
            audit("request_failed", request_id, subject, tool)
            raise
        try:
            # Written out before the success is logged. A reply was checked to be writable
            # when it was read, but that was another place with another amount of stack to
            # spare, so a reply nested just under the reader's limit can still fail here.
            response = JSONResponse({"jsonrpc": "2.0", "id": call_id, "result": result}, headers=outgoing)
        except RecursionError:
            audit("invalid_upstream_response", request_id, subject, tool)
            return refusal(Failure(502, "invalid_upstream_response"), request_id)
        audit({"server/discover": "discovered", "tools/list": "tools_listed",
               "tools/call": "tool_called"}[method], request_id, subject, tool)
        return response

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    lab_addresses.option(parser)
    parser.add_argument("--as-ca", required=True)
    parser.add_argument("--tls-cert", required=True)
    parser.add_argument("--tls-key", required=True)
    parser.add_argument("--dpop-nonce-key", type=Path, required=True)
    parser.add_argument("--dpop-replay-dir", type=Path, required=True)
    parser.add_argument("--tool-policy", type=Path, required=True)
    parser.add_argument("--github-token-dir", type=Path,
                        help="a folder with one GitHub token file per user, named for the user; "
                             "needed when the policy gives a user one of GitHub's tools")
    args = parser.parse_args()
    try:
        policy = load_tool_policy(args.tool_policy)
        # The folder is read only when a user has one of GitHub's tools, and then it must be named.
        tokens = None
        if github_users(policy) and args.github_token_dir is not None:
            tokens = load_github_tokens(args.github_token_dir, github_users(policy))
        app = create_app(args.as_ca, os.environ.get("MCP_GATEWAY_UPSTREAM_TOKEN", ""), policy,
                         github_tokens=tokens, dpop_nonce_key=args.dpop_nonce_key,
                         dpop_replay_dir=args.dpop_replay_dir)
    except (OSError, ValueError, FoundationError):
        parser.exit(1, "MCP gateway CA, tool policy, tool server credential or GitHub token configuration invalid\n")
    uvicorn.run(app, host=lab_addresses.LOOPBACK, port=lab_addresses.port(MCP_RESOURCE), ssl_certfile=args.tls_cert,
                ssl_keyfile=args.tls_key, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
