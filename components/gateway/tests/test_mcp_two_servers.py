"""The MCP gateway in front of two tool servers: the lab's mock and a stand-in for GitHub's.

Nothing here reaches the internet. GitHub's side is a stand-in that knows two made-up
tokens, one for each user, and notes every request it gets.
"""

import asyncio
import json
import logging
import os
import stat
import ssl

import certifi
import httpx
import pytest

import mcp_gateway
from pathlib import Path
from foundation import MCP_RESOURCE
from lab_fixtures import Bytes
from lab_invoke import mcp_probe
from starlette.testclient import TestClient
from test_mcp_gateway import (GITHUB_TOKENS, GITHUB_TOOLS, SECOND, SUBJECT, UPSTREAM_SECRET, VERSION, Lab,
                              as_stream, both, call, event, fake, github_stand_in, mock_only, pages, rpc, tool_server)
from test_mcp_gateway import no_secret_is_misplaced_or_logged  # noqa: F401  (runs after every test here too)

GITHUB = "https://api.githubcopilot.com/mcp/readonly"
USERS = {SUBJECT: frozenset({"lab_echo", "get_file_contents"}),
         SECOND: frozenset({"lab_echo", "lab_add", *GITHUB_TOOLS})}


@pytest.fixture
def lab(tmp_path):
    return Lab(tmp_path, both(USERS))


def token_in(request):
    return request.headers["authorization"].removeprefix("Bearer ")


def names(response):
    return [tool["name"] for tool in response.json()["result"]["tools"]]


def lines(caplog, word):
    return [record.getMessage() for record in caplog.records if word in record.getMessage()]


def test_one_list_holds_each_users_tools_from_both_servers_and_nothing_else(lab):
    # The mock offers a tool under a name the policy gives to GitHub, and GitHub's
    # stand-in offers `lab_add`, which is the mock's, and `get_me`, which is nobody's.
    lab.fake = pages(["lab_echo", "get_file_contents", "search_repositories", "lab_add", "unnamed"])

    async def check(client):
        first = await lab.post(client, *rpc("tools/list"))
        assert names(first) == ["lab_echo", "get_file_contents"]
        second = await lab.post(client, *rpc("tools/list"), token=lab.token(sub=SECOND))
        assert names(second) == ["lab_echo", "lab_add", *GITHUB_TOOLS]
        # Each tool is the copy its own server sent, not the other server's copy of the name.
        described = {tool["name"]: tool.get("description") for tool in second.json()["result"]["tools"]}
        assert described == {"lab_echo": None, "lab_add": None, **dict.fromkeys(GITHUB_TOOLS, "from GitHub")}
        assert first.json()["result"]["cacheScope"] == "private" and first.headers["content-type"] == "application/json"

    lab.run(check)
    assert len(lab.sent) == len(lab.outside) == 2
    assert [token_in(request) for request in lab.outside] == [GITHUB_TOKENS[SUBJECT], GITHUB_TOKENS[SECOND]]


def test_a_call_goes_to_the_owner_of_the_tool_with_the_callers_own_credential(lab, caplog):
    async def check(client):
        echoed = await lab.post(client, *call("lab_echo", {"text": "x"}))
        assert echoed.json()["result"]["content"] == [{"type": "text", "text": "x"}]
        assert (len(lab.sent), len(lab.outside)) == (1, 0)
        for subject in (SUBJECT, SECOND):
            read = await lab.post(client, *call("get_file_contents", {"owner": "octocat", "path": subject}),
                                  token=lab.token(sub=subject))
            assert read.json()["result"] == {"resultType": "complete", "isError": False, "content": [
                {"type": "text", "text": "GitHub ran get_file_contents"}]}
        assert (len(lab.sent), len(lab.outside)) == (1, 2)
        # A GitHub tool the first user was not given is refused before any server is asked.
        refused = await lab.post(client, *call("list_commits", {}))
        assert refused.json()["error"] == {"code": -32602, "message": "Unknown tool"}
        assert (len(lab.sent), len(lab.outside)) == (1, 2)

    lab.run(check)
    for request, subject in zip(lab.outside, (SUBJECT, SECOND)):
        # The whole request: GitHub's address, that user's token, the tool and its arguments.
        assert request.method == "POST" and str(request.url) == GITHUB
        assert json.loads(request.content) == {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "get_file_contents", "arguments": {"owner": "octocat", "path": subject},
            "_meta": {mcp_gateway.PROTOCOL_VERSION: VERSION, mcp_gateway.CAPABILITIES: {}}}}
        assert {name: value for name, value in request.headers.items() if name not in ("host", "content-length")} == {
            "authorization": f"Bearer {GITHUB_TOKENS[subject]}", "content-type": "application/json",
            "accept": "application/json, text/event-stream", "accept-encoding": "identity",
            "mcp-protocol-version": VERSION, "mcp-method": "tools/call", "mcp-name": "get_file_contents",
            "mcp-param-owner": "octocat"}
    called = lines(caplog, "event=tool_called")
    assert [line.split(" subject=")[1] for line in called] == [
        f"{SUBJECT} tool=lab_echo", f"{SUBJECT} tool=get_file_contents", f"{SECOND} tool=get_file_contents"]


def test_nothing_that_names_the_user_or_the_lab_reaches_github(lab):
    async def check(client):
        token = lab.token(sub=SECOND)
        await lab.post(client, *rpc("tools/list"), token=token)
        await lab.post(client, *call("search_repositories", {"query": "x"}), token=token)
        for request in lab.outside:
            sent = str(request.headers.raw) + request.content.decode()
            for private in (SECOND, SUBJECT, token, "DPoP", "dpop", "request-id", "synthetic-jti", MCP_RESOURCE,
                            GITHUB_TOKENS[SUBJECT]):
                assert private not in sent

    lab.run(check)
    assert len(lab.outside) == 2


def test_a_user_with_no_github_tool_causes_no_request_to_github(tmp_path):
    lab = Lab(tmp_path, both({SUBJECT: frozenset({"lab_echo"}), SECOND: frozenset({"list_commits"})}),
              tokens={SECOND: GITHUB_TOKENS[SECOND]})

    async def check(client):
        assert names(await lab.post(client, *rpc("tools/list"))) == ["lab_echo"]
        assert (len(lab.sent), len(lab.outside)) == (1, 0)
        # And the other way round: a user with GitHub's tools only is never the mock's business.
        assert names(await lab.post(client, *rpc("tools/list"), token=lab.token(sub=SECOND))) == ["list_commits"]
        assert (len(lab.sent), len(lab.outside)) == (1, 1)

    lab.run(check)


def slow(request):
    async def late():
        await asyncio.sleep(5)
        return github_stand_in(request)
    return late()


def raising(error):
    def respond(request):
        raise error
    return respond


FAILURES = {
    "no connection": (raising(httpx.ConnectError("refused")), 502, "upstream_failed"),
    "an operating-system error": (raising(OSError("unreachable")), 502, "upstream_failed"),
    "too slow to answer": (raising(httpx.ReadTimeout("slow")), 504, "upstream_timeout"),
    "past the deadline": (slow, 504, "upstream_timeout"),
    "a refused credential, 401": (lambda request: httpx.Response(
        401, stream=Bytes(b""), headers={"www-authenticate": 'Bearer error="invalid_token"'}), 502,
        "invalid_upstream_response"),
    "a refused credential, 400": (lambda request: httpx.Response(
        400, stream=Bytes(b"bad request: Invalid token\n"), headers={"content-type": "text/plain"}), 502,
        "invalid_upstream_response"),
    "a redirect": (lambda request: httpx.Response(
        307, stream=Bytes(b""), headers={"location": "https://elsewhere.example/mcp"}), 502,
        "invalid_upstream_response"),
    "an internal error": (lambda request: httpx.Response(500, stream=Bytes(b"{}")), 502, "invalid_upstream_response"),
    "two events": (lambda request: as_stream(event() + event()), 502, "invalid_upstream_response"),
    "a request for the user's input": (fake({"resultType": "input_required", "inputRequests": {}}), 502,
                                       "invalid_upstream_response"),
}


@pytest.mark.parametrize("failing", ["github", "mock"])
@pytest.mark.parametrize("how", FAILURES)
def test_a_server_that_fails_does_not_take_the_other_servers_tools_away(lab, caplog, monkeypatch, failing, how):
    respond, status, reason = FAILURES[how]
    monkeypatch.setattr(mcp_gateway, "DEADLINE", 0.5)
    if failing == "github":
        lab.github = respond
    else:
        lab.fake = respond
    kept = ["lab_echo", "lab_add"] if failing == "github" else GITHUB_TOOLS
    own = "list_commits" if failing == "github" else "lab_add"

    async def check(client):
        token = lab.token(sub=SECOND)
        listed = await lab.post(client, *rpc("tools/list"), token=token)
        assert listed.status_code == 200 and names(listed) == kept
        # A call to a tool of the failed server fails as a tool server's failure, never as
        # the caller's own credential being wrong.
        refused = await lab.post(client, *call(own, {}), token=token)
        assert refused.status_code == status and refused.content == b""
        assert "www-authenticate" not in refused.headers
        # And a call to a tool of the other server goes through.
        other = "lab_echo" if failing == "github" else "list_commits"
        assert (await lab.post(client, *call(other, {"text": "x"}), token=token)).status_code == 200

    lab.run(check)
    assert lines(caplog, "event=tool_server_failed") == [lines(caplog, "event=tool_server_failed")[0]]
    assert lines(caplog, "event=tool_server_failed")[0].endswith(f"subject={SECOND} server={failing} reason={reason}")
    assert len(lines(caplog, "event=tools_listed")) == 1 and len(lines(caplog, f"event={reason} ")) == 1
    # A redirect is never followed: no request went anywhere but the two servers' own addresses.
    assert {str(request.url) for request in lab.outside} <= {GITHUB}


@pytest.mark.parametrize("failing", ["github", "mock"])
def test_a_server_whose_list_repeats_a_name_is_left_out_whole(lab, caplog, failing):
    repeated = pages(["lab_echo", "lab_echo", "list_commits", "list_commits"])
    if failing == "github":
        lab.github = repeated
    else:
        lab.fake = repeated

    async def check(client):
        listed = await lab.post(client, *rpc("tools/list"), token=lab.token(sub=SECOND))
        assert names(listed) == (["lab_echo", "lab_add"] if failing == "github" else GITHUB_TOOLS)

    lab.run(check)
    assert lines(caplog, "event=tool_server_failed")[0].endswith(f"server={failing} reason=invalid_upstream_response")


def test_when_no_server_answers_the_list_fails_as_before(lab, caplog):
    lab.fake = raising(httpx.ConnectError("refused"))
    lab.github = lambda request: httpx.Response(401, stream=Bytes(b""))

    async def check(client):
        refused = await lab.post(client, *rpc("tools/list"))
        assert refused.status_code == 502 and refused.content == b"" and "www-authenticate" not in refused.headers

    lab.run(check)
    # The first server's failure is the request's. No list was answered, so no server is named as left out.
    assert len(lines(caplog, "event=upstream_failed")) == 1 and not lines(caplog, "event=tool_server_failed")
    assert not lines(caplog, "event=tools_listed")


def test_a_refused_token_costs_that_user_githubs_tools_and_no_one_else(lab, caplog):
    def respond(request):
        if token_in(request) == GITHUB_TOKENS[SUBJECT]:
            return httpx.Response(400, stream=Bytes(b"bad request: Invalid token\n"),
                                  headers={"content-type": "text/plain"})
        return github_stand_in(request)
    lab.github = respond

    async def check(client):
        assert names(await lab.post(client, *rpc("tools/list"))) == ["lab_echo"]
        assert names(await lab.post(client, *rpc("tools/list"), token=lab.token(sub=SECOND))) == [
            "lab_echo", "lab_add", *GITHUB_TOOLS]
        assert (await lab.post(client, *call("get_file_contents", {}))).status_code == 502

    lab.run(check)
    failed = lines(caplog, "event=tool_server_failed")
    assert len(failed) == 1 and failed[0].endswith(f"subject={SUBJECT} server=github reason=invalid_upstream_response")
    assert "Invalid token" not in caplog.text


def test_requests_of_two_users_at_the_same_time_each_carry_their_own_token(lab):
    waiting, both_arrived = [], asyncio.Event()

    async def held(request):
        # Neither request is answered until both are here, so they are open together.
        waiting.append(request)
        if len(waiting) == 2:
            both_arrived.set()
        await both_arrived.wait()
        return github_stand_in(request)
    lab.github = held

    async def check(client):
        # A nonce first, so that the two requests below are not sent one after the other.
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        async with asyncio.timeout(5):
            replies = await asyncio.gather(*(
                lab.post(client, *call("get_file_contents", {"path": subject}), token=lab.token(sub=subject))
                for subject in (SUBJECT, SECOND)))
        assert [reply.status_code for reply in replies] == [200, 200]

    lab.run(check)
    assert len(lab.outside) == 2
    for request in lab.outside:
        subject = json.loads(request.content)["params"]["arguments"]["path"]
        assert token_in(request) == GITHUB_TOKENS[subject]


def test_both_servers_are_asked_at_the_same_time_and_each_has_its_own_size_limit(lab, monkeypatch):
    monkeypatch.setattr(mcp_gateway, "DEADLINE", 2)
    order, large = [], "x" * (mcp_gateway.REPLY_LIMIT * 2 // 5)

    async def github(request):
        order.append("github asked")
        await asyncio.sleep(0.2)
        order.append("github answers")
        return as_stream(event({"jsonrpc": "2.0", "id": 1, "result": {"resultType": "complete", "tools": [
            {"name": "list_commits", "description": large}]}}))

    def mock(request):
        order.append("mock asked")
        return fake({"tools": [{"name": "lab_echo", "description": large}]})(request)
    lab.github, lab.fake = github, mock

    async def check(client):
        listed = await lab.post(client, *rpc("tools/list"), token=lab.token(sub=SECOND))
        assert names(listed) == ["lab_echo", "list_commits"]

    lab.run(check)
    assert order.index("mock asked") < order.index("github answers")


@pytest.mark.parametrize("case", ["two lists too long together", "one list longer when written again"])
def test_a_joined_list_too_long_for_the_broker_keeps_the_first_servers_tools(lab, caplog, case):
    """The broker refuses a reply over the limit, so GitHub's server must not be able to make one."""
    if case == "two lists too long together":
        mine = theirs = "x" * (mcp_gateway.REPLY_LIMIT * 2 // 3)
    else:
        # 1e15 is four characters as sent and nineteen as the gateway writes it.
        mine, theirs = "x", [1e15] * 150_000
    sent = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"resultType": "complete", "tools": [
        {"name": "list_commits", "description": "d", "inputSchema": {"type": "object", "examples": theirs}}
        if isinstance(theirs, list) else {"name": "list_commits", "description": theirs}]}}).replace("1000000000000000.0", "1e15")
    assert len(sent) < mcp_gateway.REPLY_LIMIT
    lab.github = lambda request: as_stream(b"data: " + sent.encode() + b"\n\n")
    lab.fake = fake({"tools": [{"name": "lab_echo", "description": mine}]})

    async def check(client):
        listed = await lab.post(client, *rpc("tools/list"), token=lab.token(sub=SECOND))
        assert names(listed) == ["lab_echo"] and len(listed.content) <= mcp_gateway.REPLY_LIMIT
        assert "event=tool_server_failed" in caplog.text and "server=github reason=invalid_upstream_response" in caplog.text
        # The mock's own list is held to the same limit: just under it stays, at it the mock is left out.
        lab.github = github_stand_in
        lab.fake = fake({"tools": [{"name": "lab_echo", "description": "x" * (mcp_gateway.LIST_ROOM - 200)}]})
        assert names(await lab.post(client, *rpc("tools/list"))) == ["lab_echo", "get_file_contents"]
        lab.fake = fake({"tools": [{"name": "lab_echo", "description": "x" * mcp_gateway.LIST_ROOM}]})
        assert names(await lab.post(client, *rpc("tools/list"))) == ["get_file_contents"]
        assert "server=mock reason=invalid_upstream_response" in caplog.text

    lab.run(check)


def test_a_caller_who_leaves_during_a_list_ends_the_requests_to_both_servers(lab, caplog):
    started, closed = [], []

    class Waiting(httpx.AsyncByteStream):
        def __init__(self, name):
            self.name = name

        async def __aiter__(self):
            started.append(self.name)
            await asyncio.sleep(30)
            yield b"{}"

        async def aclose(self):
            closed.append(self.name)

    lab.fake = lambda request: httpx.Response(200, stream=Waiting("mock"), headers={"content-type": "application/json"})
    lab.github = lambda request: httpx.Response(200, stream=Waiting("github"),
                                                headers={"content-type": "text/event-stream"})

    async def check(client):
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        token = lab.token()
        body, headers = rpc("tools/list")
        headers = {**headers, "host": "127.0.0.1:8083", "content-type": "application/json",
                   "authorization": f"DPoP {token}", "dpop": lab.signer.sign(MCP_RESOURCE, token)}
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
                 "scheme": "https", "path": "/mcp", "raw_path": b"/mcp", "query_string": b"", "root_path": "",
                 "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8083),
                 "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()]}
        events = asyncio.Queue()
        events.put_nowait({"type": "http.request", "body": json.dumps(body).encode(), "more_body": False})

        async def send(message):
            pass

        handler = asyncio.create_task(lab.app(scope, events.get, send))
        async with asyncio.timeout(5):
            while len(started) < 2:
                await asyncio.sleep(0.01)
            events.put_nowait({"type": "http.disconnect"})
            await handler
        assert sorted(closed) == ["github", "mock"]

    lab.run(check)
    assert lines(caplog, "event=client_disconnected") and not lines(caplog, "event=tool_server_failed")


def test_an_error_of_no_known_kind_from_one_server_is_not_taken_for_that_servers_failure(lab):
    lab.github = raising(KeyError("a mistake in the gateway or in this test"))

    async def check(client):
        with pytest.raises(KeyError):
            await lab.post(client, *rpc("tools/list"))

    lab.run(check)


def app_with(policy, tokens, tmp_path):
    return mcp_gateway.create_app(certifi.where(), UPSTREAM_SECRET, policy, github_tokens=tokens,
                                  dpop_nonce_key=tmp_path / "nonce.key", dpop_replay_dir=tmp_path)


@pytest.mark.parametrize("tokens", [
    None, {}, {SECOND: GITHUB_TOKENS[SECOND]}, {SUBJECT: GITHUB_TOKENS[SUBJECT]},
    {SUBJECT: GITHUB_TOKENS[SUBJECT], SECOND: GITHUB_TOKENS[SUBJECT]},
    {**GITHUB_TOKENS, SUBJECT: "ghp_" + "a" * 36},
    {**GITHUB_TOKENS, SUBJECT: "github_pat_short"},
    {**GITHUB_TOKENS, SUBJECT: "github_pat_" + "a" * 30 + " b"},
    {**GITHUB_TOKENS, SUBJECT: "github_pat_" + "a" * 30 + "\n"},
    {**GITHUB_TOKENS, SUBJECT: "x" + GITHUB_TOKENS[SUBJECT]},
    {**GITHUB_TOKENS, SUBJECT: UPSTREAM_SECRET},
    {**GITHUB_TOKENS, SUBJECT: ""},
    {**GITHUB_TOKENS, SUBJECT: None},
    {**GITHUB_TOKENS, SUBJECT: GITHUB_TOKENS[SUBJECT].encode()},
])
def test_will_not_start_unless_each_user_with_a_github_tool_has_a_token_of_their_own(tmp_path, tokens):
    with pytest.raises(ValueError):
        app_with(both(USERS), tokens, tmp_path)


def test_starts_with_no_token_for_a_user_who_has_no_github_tool(tmp_path):
    app_with(both({SUBJECT: frozenset({"lab_echo"}), SECOND: frozenset({"lab_add", "list_commits"})}),
             {SECOND: GITHUB_TOKENS[SECOND]}, tmp_path)
    app_with(mock_only({SUBJECT: frozenset({"lab_echo"})}), None, tmp_path)
    # GitHub owning tools that no user was given asks for no token either.
    app_with(both({SUBJECT: frozenset({"lab_echo"})}), None, tmp_path)


@pytest.mark.parametrize("policy", [
    mcp_gateway.ToolPolicy({"lab_echo": "another"}, {}),
    mcp_gateway.ToolPolicy({"lab_echo": "mock"}, {SUBJECT: frozenset({"lab_add"})}),
])
def test_will_not_start_with_a_policy_whose_tools_have_no_known_owner(tmp_path, policy):
    with pytest.raises(ValueError):
        app_with(policy, GITHUB_TOKENS, tmp_path)


def test_github_is_reached_with_checked_certificates_and_no_redirects_or_proxy(tmp_path, monkeypatch):
    made = []
    real = httpx.AsyncClient

    def noted(**options):
        made.append(options)
        return real(**options)
    monkeypatch.setattr(mcp_gateway.httpx, "AsyncClient", noted)
    lab = Lab(tmp_path, both(USERS))

    async def check(client):
        pass

    lab.run(check)
    own = [options for options in made if "trust_env" in options]
    assert len(own) == 3 and all(
        options["trust_env"] is False and options["follow_redirects"] is False for options in own)
    # The third is GitHub's: the library's own list of authorities, and its own transport.
    outside = own[2]
    assert outside["verify"] is True and outside["timeout"] == httpx.Timeout(15, connect=5)
    assert outside["transport"] is not own[1]["transport"] and isinstance(own[0]["verify"], ssl.SSLContext)
    assert mcp_gateway.GITHUB == GITHUB and mcp_gateway.ADDRESSES == {"mock": mcp_gateway.UPSTREAM, "github": GITHUB}


def test_the_log_of_a_list_from_two_servers_names_no_tool_and_no_secret(lab, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    async def check(client):
        await lab.post(client, *rpc("tools/list"), token=lab.token(sub=SECOND))

    lab.run(check)
    listed = lines(caplog, "event=tools_listed")
    assert len(listed) == 1 and listed[0].endswith(f"subject={SECOND}")


# The folder of GitHub tokens

@pytest.fixture
def folder(tmp_path):
    """A private folder with a made-up token for each user, the first with the line end an editor leaves."""
    path = tmp_path / "github-tokens"
    path.mkdir(mode=0o700)
    for subject, ending in ((SUBJECT, "\n"), (SECOND, "")):
        (path / subject).write_text(GITHUB_TOKENS[subject] + ending)
        (path / subject).chmod(0o600)
    return path


def test_reads_one_token_file_for_each_named_user_and_no_other_file(folder):
    assert mcp_gateway.load_github_tokens(folder, [SUBJECT, SECOND]) == GITHUB_TOKENS
    # A file nobody is named for is never opened, whatever its state.
    (folder / "someone-else").symlink_to(folder / SUBJECT)
    (folder / "readable-by-all").write_text("x")
    assert mcp_gateway.load_github_tokens(folder, [SECOND]) == {SECOND: GITHUB_TOKENS[SECOND]}
    assert mcp_gateway.load_github_tokens(folder, []) == {}


def others_can_read_the_folder(folder):
    folder.chmod(0o750)


def others_can_list_the_folder(folder):
    folder.chmod(0o701)


def the_folder_is_a_link(folder):
    real = folder.rename(folder.with_name("real"))
    folder.symlink_to(real)


def others_can_read_a_file(folder):
    (folder / SUBJECT).chmod(0o640)


def the_owner_cannot_write_a_file(folder):
    (folder / SUBJECT).chmod(0o400)


def a_file_is_a_link(folder):
    real = (folder / SUBJECT).rename(folder / "real")
    (folder / SUBJECT).symlink_to(real)


def a_file_has_a_second_name(folder):
    os.link(folder / SUBJECT, folder / "second-name")


def a_file_is_missing(folder):
    (folder / SUBJECT).unlink()


def a_file_is_a_folder(folder):
    (folder / SUBJECT).unlink()
    (folder / SUBJECT).mkdir(mode=0o700)


def a_file_is_not_text(folder):
    (folder / SUBJECT).write_bytes(b"github_pat_\xff" + b"a" * 30)


def the_folder_is_missing(folder):
    for file in folder.iterdir():
        file.unlink()
    folder.rmdir()


def test_refuses_a_linked_folder_named_with_a_slash_at_its_end(folder):
    link = folder.parent / "link"
    link.symlink_to(folder, target_is_directory=True)
    assert mcp_gateway.load_github_tokens(str(folder) + "/", [SUBJECT]) == {SUBJECT: GITHUB_TOKENS[SUBJECT]}
    for name in (str(link), str(link) + "/", str(link) + "//"):
        with pytest.raises(OSError):
            mcp_gateway.load_github_tokens(name, [SUBJECT])


@pytest.mark.parametrize("which", [stat.S_ISDIR, stat.S_ISREG])
def test_refuses_a_folder_or_a_file_that_belongs_to_another_user(folder, monkeypatch, which):
    real = os.fstat

    def owned_by_another(fd):
        info = real(fd)
        return os.stat_result((*info[:4], info.st_uid + 1, *info[5:])) if which(info.st_mode) else info
    assert mcp_gateway.load_github_tokens(folder, [SUBJECT])
    monkeypatch.setattr(mcp_gateway.os, "fstat", owned_by_another)
    with pytest.raises(ValueError):
        mcp_gateway.load_github_tokens(folder, [SUBJECT])


REFUSED_FOLDERS = [others_can_read_the_folder, others_can_list_the_folder, the_folder_is_a_link, others_can_read_a_file,
                   the_owner_cannot_write_a_file, a_file_is_a_link, a_file_has_a_second_name, a_file_is_missing,
                   a_file_is_a_folder, a_file_is_not_text, the_folder_is_missing]


@pytest.mark.parametrize("change", REFUSED_FOLDERS)
def test_refuses_a_token_folder_or_file_that_is_not_private_and_plain(folder, change):
    change(folder)
    with pytest.raises((ValueError, OSError)):
        mcp_gateway.load_github_tokens(folder, [SUBJECT, SECOND])


@pytest.mark.parametrize("name", ["..", ".", "/etc/hosts", "../" + SUBJECT, ""])
def test_a_user_name_cannot_lead_out_of_the_token_folder(folder, name):
    (folder.parent / SUBJECT).write_text(GITHUB_TOKENS[SUBJECT])
    (folder.parent / SUBJECT).chmod(0o600)
    with pytest.raises((ValueError, OSError)):
        mcp_gateway.load_github_tokens(folder, [name])


def start(monkeypatch, tmp_path, policy, *options):
    """Run the gateway's `main` as far as the point where it would start listening."""
    nonce = tmp_path / "nonce.key"
    nonce.write_bytes(os.urandom(32))
    nonce.chmod(0o600)
    tmp_path.chmod(0o700)
    (tmp_path / "policy.json").write_text(json.dumps(policy))
    monkeypatch.setenv("MCP_GATEWAY_UPSTREAM_TOKEN", UPSTREAM_SECRET)
    monkeypatch.setattr("sys.argv", [
        "mcp_gateway.py", "--as-ca", certifi.where(), "--tls-cert", "unused", "--tls-key", "unused",
        "--dpop-nonce-key", str(nonce), "--dpop-replay-dir", str(tmp_path),
        "--tool-policy", str(tmp_path / "policy.json"), *options])
    started = []
    monkeypatch.setattr(mcp_gateway.uvicorn, "run", lambda app, **options: started.append(app))
    mcp_gateway.main()
    return started


WRITTEN = {"servers": {"mock": ["lab_echo", "lab_add"], "github": GITHUB_TOOLS},
           "tools": {SUBJECT: ["lab_echo", "get_file_contents"], SECOND: ["lab_echo", "lab_add", *GITHUB_TOOLS]}}


def test_starts_with_a_token_folder_and_without_one_when_no_user_has_a_github_tool(monkeypatch, tmp_path, folder):
    assert len(start(monkeypatch, tmp_path, WRITTEN, "--github-token-dir", str(folder))) == 1
    mock_alone = {"servers": WRITTEN["servers"], "tools": {SUBJECT: ["lab_echo"]}}
    assert len(start(monkeypatch, tmp_path, mock_alone)) == 1
    # With no user of GitHub's tools the folder is not read, so its state does not matter.
    folder.chmod(0o755)
    assert len(start(monkeypatch, tmp_path, mock_alone, "--github-token-dir", str(folder))) == 1


@pytest.mark.parametrize("change", [None, *REFUSED_FOLDERS, "a classic token", "one token for two users",
                                    "\r\n", " ", "\n\n", "\t\n"])
def test_will_not_start_when_a_github_token_is_missing_shared_or_not_private(monkeypatch, tmp_path, folder, capsys, change):
    options = ["--github-token-dir", str(folder)]
    if change is None:
        options = []
    elif change == "a classic token":
        (folder / SECOND).write_text("ghp_" + "a" * 36)
    elif change == "one token for two users":
        (folder / SECOND).write_text(GITHUB_TOKENS[SUBJECT])
    elif isinstance(change, str):
        # Only the one line end an editor leaves is taken off a token.
        (folder / SECOND).write_bytes((GITHUB_TOKENS[SECOND] + change).encode())
    else:
        change(folder)
    with pytest.raises(SystemExit) as stopped:
        start(monkeypatch, tmp_path, WRITTEN, *options)
    printed = capsys.readouterr()
    assert stopped.value.code == 1 and "configuration invalid" in printed.err
    assert not any(secret in printed.err + printed.out for secret in GITHUB_TOKENS.values())


def test_the_labs_test_client_passes_with_githubs_tools_on_the_list_and_calls_none_of_them(tmp_path):
    lab = Lab(tmp_path, both(USERS))
    lab.fake = tool_server
    with TestClient(lab.app, base_url="https://127.0.0.1:8083") as client:
        mcp_probe(client, lab.token(), lab.signer)
        assert [json.loads(request.content)["method"] for request in lab.outside] == ["tools/list"]
        # The second user has lab_add, which the test client expects to be hidden.
        with pytest.raises(ValueError):
            mcp_probe(client, lab.token(sub=SECOND), lab.signer)


# What GitHub's real server sent on 2026-12-18, replayed. See tests/recorded/README.md.

RECORDED = Path(__file__).parent / "recorded"


def recorded(name, status=200, kind="text/event-stream"):
    return httpx.Response(status, stream=Bytes((RECORDED / name).read_bytes()), headers={"content-type": kind})


def test_the_recorded_list_gives_exactly_the_tools_the_policy_names(lab):
    lab.github = lambda request: recorded("github-list.body")

    async def check(client):
        listed = await lab.post(client, *rpc("tools/list"), token=lab.token(sub=SECOND))
        assert names(listed) == ["lab_echo", "lab_add", "get_file_contents", "list_commits", "search_repositories"]
        tools = {tool["name"]: tool for tool in listed.json()["result"]["tools"]}
        # The mark that says which arguments GitHub wants as headers too, and which the gateway's table repeats.
        marked = {(name, header) for tool in tools.values()
                  for name, schema in tool["inputSchema"].get("properties", {}).items()
                  if (header := schema.get("x-mcp-header"))}
        assert marked == {("owner", "owner"), ("repo", "repo")}
        assert names(await lab.post(client, *rpc("tools/list"))) == ["lab_echo", "get_file_contents"]

    lab.run(check)


def test_every_argument_the_recorded_list_marks_for_a_header_is_one_the_gateway_repeats():
    reply = json.loads(mcp_gateway.one_event((RECORDED / "github-list.body").read_bytes()))
    tools = reply["result"]["tools"]
    assert len(tools) == 29 and "get_me" in {tool["name"] for tool in tools}
    marked = {(name, schema["x-mcp-header"], schema["type"]) for tool in tools
              for name, schema in tool["inputSchema"].get("properties", {}).items() if "x-mcp-header" in schema}
    assert marked == {(name, name, "string") for name in mcp_gateway.REPEATED["github"]}
    assert '"x-mcp-header"' not in json.dumps([{**tool, "inputSchema": {
        **tool["inputSchema"], "properties": {}}} for tool in tools])


def test_the_recorded_call_reply_passes_and_only_the_results_own_fields_go_on(lab):
    lab.github = lambda request: recorded("github-call-search-repositories.body")

    async def check(client):
        called = await lab.post(client, *call("search_repositories", {"query": "repo:octocat/Hello-World"}), token=lab.token(sub=SECOND))
        result = called.json()["result"]
        assert called.status_code == 200 and set(result) == {"resultType", "content", "isError", "structuredContent"}
        assert result["isError"] is False and "octocat/Hello-World" in result["content"][0]["text"]
        assert result["structuredContent"]["total_count"] == 1

    lab.run(check)


@pytest.mark.parametrize("name,status,kind", [("github-call-header-missing.body", 400, "application/json"),
                                              ("github-made-up-token.body", 401, "text/plain; charset=utf-8")])
def test_the_recorded_refusals_are_a_failed_server_and_never_the_callers_fault(lab, caplog, name, status, kind):
    lab.github = lambda request: recorded(name, status, kind)

    async def check(client):
        called = await lab.post(client, *call("get_file_contents", {"owner": "octocat"}))
        assert called.status_code == 502 and "www-authenticate" not in called.headers
        assert (RECORDED / name).read_text().strip()[:20] not in called.text
        assert names(await lab.post(client, *rpc("tools/list"))) == ["lab_echo"]
        assert "server=github reason=invalid_upstream_response" in caplog.text

    lab.run(check)


HEADERS = [("octocat", "octocat"), ("Hello-World", "Hello-World"), ("a b", "a b"),
           ("", "=?base64??="), (" x", "=?base64?IHg=?="), ("x ", "=?base64?eCA=?="), ("x\ty", "=?base64?eAl5?="),
           ("Hello, 世界", "=?base64?SGVsbG8sIOS4lueVjA==?="), ("=?base64?eA==?=", "=?base64?PT9iYXNlNjQ/ZUE9PT89?="),
           ("x\r\nauthorization: Bearer y", "=?base64?eA0KYXV0aG9yaXphdGlvbjogQmVhcmVyIHk=?="),
           ("\x7f", "=?base64?fw==?="), ("a\x7fb", "=?base64?YX9i?="), ("a\x00b", "=?base64?YQBi?="), ("~", "~")]


@pytest.mark.parametrize("value,header", HEADERS)
def test_githubs_two_arguments_are_repeated_as_headers_and_nothing_else_is(lab, value, header):
    arguments = {"owner": value, "repo": value, "path": "README", "ref": "x"}

    async def check(client):
        called = await lab.post(client, *call("get_file_contents", arguments))
        assert called.status_code == 200, called.text
        [sent] = lab.outside
        assert {name: text for name, text in sent.headers.items() if name.startswith("mcp-param-")} == {
            "mcp-param-owner": header, "mcp-param-repo": header}
        assert json.loads(sent.content)["params"]["arguments"] == arguments
        # The mock is sent no such header, whatever its tool's arguments are called.
        await lab.post(client, *call("lab_echo", {"text": "x", "owner": value}))
        assert not [name for name in lab.sent[-1].headers if name.startswith("mcp-param-")]

    lab.run(check)


@pytest.mark.parametrize("arguments", [{}, {"owner": None}, {"owner": 5, "repo": True}, {"owner": ["octocat"]},
                                       {"owner": {"a": "b"}}])
def test_an_argument_that_is_not_text_gets_no_header(lab, arguments):
    async def check(client):
        assert (await lab.post(client, *call("get_file_contents", arguments))).status_code == 200
        assert not [name for name in lab.outside[-1].headers if name.startswith("mcp-param-")]

    lab.run(check)


def test_the_stand_in_refuses_a_call_without_the_headers_as_the_real_server_did(lab, monkeypatch):
    monkeypatch.setattr(mcp_gateway, "REPEATED", {})

    async def check(client):
        called = await lab.post(client, *call("get_file_contents", {"owner": "octocat", "repo": "Hello-World"}))
        assert called.status_code == 502

    lab.run(check)


def test_the_recorded_file_and_commit_replies_pass_whole(lab):
    """The second is the reply the gateway refused until a result's structured part could be a list."""
    async def check(client):
        lab.github = lambda request: recorded("github-call-get-file-contents.body")
        read = (await lab.post(client, *call("get_file_contents", {"owner": "octocat", "repo": "Hello-World",
                                                                  "path": "README"}))).json()["result"]
        assert [block["type"] for block in read["content"]] == ["text", "resource"]
        assert read["content"][1]["resource"]["text"] == "Hello World!\n" and read["isError"] is False
        # The recorded reply of list_commits holds people's names and is not kept. This has its form:
        # the structured part of the result is a list.
        commits = [{"sha": "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d", "commit": {"message": "made up"}}]
        lab.github = lambda request: as_stream(event({"jsonrpc": "2.0", "id": 1, "result": {
            "_meta": {}, "resultType": "complete", "structuredContent": commits,
            "content": [{"type": "text", "text": json.dumps(commits)}]}}))
        listed = (await lab.post(client, *call("list_commits", {"owner": "octocat", "repo": "Hello-World", "perPage": 1}),
                                 token=lab.token(sub=SECOND))).json()["result"]
        assert listed == {"resultType": "complete", "isError": False, "structuredContent": commits,
                          "content": [{"type": "text", "text": json.dumps(commits)}]}
        lab.github = lambda request: recorded("github-call-argument-missing.body")
        failed = await lab.post(client, *call("get_file_contents", {"owner": "octocat"}))
        # The tool's own refusal is a result, and the caller gets it as one.
        assert failed.status_code == 200 and failed.json()["result"]["isError"] is True
        assert "repo" in failed.json()["result"]["content"][0]["text"]

    lab.run(check)
