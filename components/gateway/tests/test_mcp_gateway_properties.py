"""Property tests for the MCP gateway's tool rules.

The rules are P-TOOLPOL-1, P-TOOLLIST-1, P-TOOLCALL-1, P-CALLRESULT-1 and
P-UPSTREAM-1 in workflow/verification/properties/rules.md. Each test restates its
rule in plain Python and compares mcp_gateway with that statement.
"""

import asyncio
import base64
import json
import secrets
import string
import tempfile
from pathlib import Path

import httpx
import pytest
from hypothesis import HealthCheck, event, example, given, settings
from hypothesis import strategies as st

import mcp_gateway
from foundation import FoundationError
from gateway import Failure
from lab_fixtures import reply
from test_mcp_gateway import SUBJECT, Lab, call, fake

ALLOWED = string.ascii_letters + string.digits + "_.-"
URLSAFE = string.ascii_letters + string.digits + "_-"
PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
DEEP = 200000

# Text a tool server or a caller could send: anything but half of a character pair,
# which cannot be written as UTF-8 and so is never in a request or reply at all.
TEXT = st.text(st.characters(blacklist_categories=("Cs",)), max_size=10)
SCALARS = (st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False, allow_infinity=False)
           | TEXT)
JSON = st.recursive(SCALARS, lambda inner: st.lists(inner, max_size=3)
                    | st.dictionaries(TEXT, inner, max_size=3), max_leaves=10)

VALID_NAME = (st.text(alphabet=ALLOWED, min_size=1, max_size=20)
              | st.builds(lambda letter, size: letter * size, st.sampled_from(ALLOWED),
                          st.sampled_from([1, 127, 128])))
INVALID_NAME = (st.just("")
                | st.builds(lambda letter, size: letter * size, st.sampled_from(ALLOWED), st.sampled_from([129, 130]))
                | st.text(min_size=1, max_size=6))


def good_name(text):
    return 1 <= len(text) <= 128 and all(character in ALLOWED for character in text)


# P-TOOLPOL-1

class Pairs(list):
    """A JSON object as its fields in order, so that a repeated field stays visible."""


def refuse_constant(name):
    raise ValueError(name)


def written_policy(raw):
    """The rule's reading of a policy file: each user's tool names, or None for a refusal."""
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=Pairs, parse_constant=refuse_constant)
    except (ValueError, RecursionError):
        return None
    if not isinstance(document, Pairs) or [field for field, _ in document] != ["tools"]:
        return None
    tools = document[0][1]
    if not isinstance(tools, Pairs):
        return None
    users = [user for user, _ in tools]
    if len(set(users)) != len(users):
        return None
    policy = {}
    for user, names in tools:
        if not good_name(user) or type(names) is not list:
            return None
        if not all(isinstance(name, str) and good_name(name) for name in names) or len(set(names)) != len(names):
            return None
        policy[user] = set(names)
    return policy


@st.composite
def policy_files(draw, deep=False):
    ascii_only = draw(st.booleans())

    def dump(value):
        return json.dumps(value, ensure_ascii=ascii_only)

    def obj(pairs):
        return "{" + ",".join(f"{dump(field)}:{value}" for field, value in pairs) + "}"

    shape = draw(st.sampled_from(["policy", "policy", "policy", "bytes", "other json"] + (["deep"] if deep else [])))
    if shape == "bytes":
        return draw(st.binary(max_size=40))
    if shape == "other json":
        return dump(draw(JSON)).encode("utf-8")
    if shape == "deep":
        return b'{"tools": {"user": ' + b"[" * DEEP + b"]" * DEEP + b"}}"

    entries = []
    for user in draw(st.lists(VALID_NAME | INVALID_NAME, max_size=4)):
        kinds = VALID_NAME if draw(st.booleans()) else VALID_NAME | INVALID_NAME | SCALARS | st.lists(VALID_NAME, max_size=1)
        names = draw(st.lists(kinds, max_size=4))
        if names and draw(st.integers(0, 3)) == 0:
            names.insert(draw(st.integers(0, len(names))), draw(st.sampled_from(names)))
        value = dump(names) if draw(st.integers(0, 9)) else dump(draw(JSON))
        entries.append((user, value))
    if entries and draw(st.integers(0, 5)) == 0:
        entries.append((draw(st.sampled_from(entries))[0], "[]"))
    tools = obj(entries) if draw(st.integers(0, 9)) else dump(draw(JSON))
    top = [("tools", tools)]
    if draw(st.integers(0, 4)) == 0:
        field = draw(st.just("tools") | TEXT)
        top.insert(draw(st.integers(0, 1)), (field, dump(draw(JSON))))
    if draw(st.integers(0, 9)) == 0:
        top = []
    text = obj(top)
    if draw(st.integers(0, 9)) == 0:
        text = draw(st.sampled_from(["\ufeff", " \n", "x"])) + text
    return text.encode("utf-8", "surrogatepass")


def check_policy_file(raw):
    expected = written_policy(raw)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "policy.json"
        path.write_bytes(raw)
        if expected is None:
            with pytest.raises((ValueError, FoundationError)):
                mcp_gateway.load_tool_policy(path)
        else:
            loaded = mcp_gateway.load_tool_policy(path)
            assert {user: set(names) for user, names in loaded.items()} == expected
    return expected


ACCEPTED_POLICIES = [
    b'{"tools": {}}',
    b'{"tools": {"user": []}}',
    b'{"tools": {"a.b-c_1": ["x", "y.z"], "other": ["x"]}}',
    b'{"tools": {"' + b"u" * 128 + b'": ["' + b"t" * 128 + b'"]}}',
]


@pytest.mark.xfail(strict=True, raises=RecursionError,
                   reason="finding: a deeply nested policy file raises RecursionError")
@settings(max_examples=300)
@given(policy_files(deep=True))
@example(b'{"tools": {"user": ' + b"[" * DEEP + b"]" * DEEP + b"}}")
def test_p_toolpol_1_a_policy_file_is_read_exactly_as_written_or_refused(raw):
    event("refused" if check_policy_file(raw) is None else "accepted")


def policy_with(user, tool):
    return json.dumps({"tools": {user: [tool]}}).encode()


@settings(max_examples=300)
@given(policy_files() | st.sampled_from(ACCEPTED_POLICIES))
@example(policy_with("u" * 128, "tool"))
@example(policy_with("u" * 129, "tool"))
@example(policy_with("user", "t" * 128))
@example(policy_with("user", "t" * 129))
@example(policy_with("", "tool"))
@example(policy_with("user", ""))
@example(policy_with("user\n", "tool"))
@example(policy_with("user", "tool\n"))
@example(policy_with(" user", "tool"))
@example(policy_with("user", "tool "))
@example(b'{"tools": {"user": ["tool", "tool"]}}')
@example(b'{"tools": {"user": ["a", "b"]}}')
@example(b'{"tools": {"user": []}, "other": {}}')
def test_p_toolpol_1_a_policy_file_is_read_exactly_as_written_or_refused_apart_from_deep_nesting(raw):
    event("refused" if check_policy_file(raw) is None else "accepted")


def test_p_toolpol_1_the_examples_the_generator_must_reach_are_accepted():
    for raw in ACCEPTED_POLICIES:
        assert written_policy(raw) is not None
        check_policy_file(raw)


@pytest.mark.xfail(strict=True, raises=RecursionError,
                   reason="finding: a deeply nested policy file raises RecursionError")
def test_f_deep_policy_file_is_refused_with_a_planned_error():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "policy.json"
        path.write_bytes(b'{"tools": {"user": ' + b"[" * DEEP + b"]" * DEEP + b"}}")
        with pytest.raises((ValueError, FoundationError)):
            mcp_gateway.load_tool_policy(path)


def nested(depth):
    value = []
    for _ in range(depth):
        value = [value]
    return value


def names_nested(depth):
    return b'{"tools": {"user": [' + b"[" * depth + b"]" * depth + b"]}}"


def deepest_readable():
    """The deepest nesting of a user's names that Python's JSON reader still reads here."""
    low, high = 1, 1000
    while True:
        try:
            json.loads(names_nested(high))
        except RecursionError:
            break
        low, high = high + 1, high * 2
    while low < high:
        middle = (low + high + 1) // 2
        try:
            json.loads(names_nested(middle))
            low = middle
        except RecursionError:
            high = middle - 1
    return low


@pytest.mark.xfail(strict=True, raises=RecursionError,
                   reason="finding: a policy file that can be read but not written as text raises RecursionError")
def test_f_policy_nested_too_deeply_to_write_as_text_is_refused_with_a_planned_error():
    # The second place the finding arises: the file is read, then the check of a user's
    # names turns them into text. Where the reader gives up first, as on 3.12, this
    # place cannot be reached.
    depth = deepest_readable() - 100
    try:
        str(nested(depth))
    except RecursionError:
        pass
    else:
        pytest.skip("on this Python the JSON read fails before the names are too deep to write as text")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "policy.json"
        path.write_bytes(names_nested(depth))
        with pytest.raises((ValueError, FoundationError)):
            mcp_gateway.load_tool_policy(path)


# P-TOOLLIST-1

@st.composite
def paged_tool_servers(draw):
    names = draw(st.lists(VALID_NAME | TEXT, max_size=12, unique=True))
    if names and draw(st.integers(0, 3)) == 0:
        names.insert(draw(st.integers(0, len(names))), draw(st.sampled_from(names)))
    tools = []
    for name in names:
        extras = draw(st.dictionaries(TEXT.filter(lambda field: field != "name"), JSON, max_size=2))
        position = draw(st.integers(0, len(extras)))
        fields = list(extras.items())
        fields.insert(position, ("name", name))
        tools.append(dict(fields))
    allowed = set(draw(st.lists(st.sampled_from(names), max_size=len(names)))) if names else set()
    allowed |= draw(st.sets(VALID_NAME, max_size=3))
    count = draw(st.integers(1, 25))
    cuts = sorted(draw(st.lists(st.integers(0, len(tools)), min_size=count - 1, max_size=count - 1)))
    pages = [tools[start:end] for start, end in zip([0] + cuts, cuts + [len(tools)])]
    cursors = [f"{draw(TEXT)}#{number}" for number in range(1, count)]
    null_at_end = draw(st.booleans())
    return tools, frozenset(allowed), pages, cursors, null_at_end


def listed_by_gateway(pages, cursors, null_at_end, allowed):
    """Ask forward for the tool list of a server that holds these pages. Return the outcome and the cursors it sent."""
    asked = []

    def respond(request):
        cursor = json.loads(request.content)["params"].get("cursor")
        asked.append(cursor)
        index = 0 if cursor is None else cursors.index(cursor) + 1
        result = {"resultType": "complete", "tools": pages[index]}
        if index < len(cursors):
            result["nextCursor"] = cursors[index]
        elif null_at_end:
            result["nextCursor"] = None
        return reply({"jsonrpc": "2.0", "id": 1, "result": result})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            try:
                return await mcp_gateway.forward(client, secrets.token_urlsafe(24),
                                                 "tools/list", {"_meta": {}}, allowed)
            except Failure as failure:
                return failure

    return asyncio.run(run()), asked


def one_tool_per_page(count):
    tools = [{"name": f"tool_{number}"} for number in range(count)]
    return (tools, frozenset({"tool_0", f"tool_{count - 1}"}), [[tool] for tool in tools],
            [f"page#{number}" for number in range(1, count)], False)


@settings(max_examples=200)
@given(paged_tool_servers())
@example(one_tool_per_page(20))
@example(one_tool_per_page(21))
@example(([{"name": "a"}, {"name": "b", "x": 1}, {"name": "a"}], frozenset({"b"}), [[{"name": "a"}], [{"name": "b", "x": 1}, {"name": "a"}]],
          ["page#1"], True))
@example(([{"name": "a"}, {"name": "hidden"}, {"name": "b"}], frozenset({"a", "b"}),
          [[{"name": "a"}], [{"name": "hidden"}, {"name": "b"}]], [""], False))
def test_p_toollist_1_the_caller_gets_exactly_the_allowed_tools_in_order(server):
    tools, allowed, pages, cursors, null_at_end = server
    outcome, asked = listed_by_gateway(pages, cursors, null_at_end, allowed)
    names = [tool["name"] for tool in tools]
    event("more than 20 pages" if len(pages) > 20 else "a repeated name" if len(set(names)) != len(names)
          else "listed")
    if len(pages) > 20 or len(set(names)) != len(names):
        assert isinstance(outcome, Failure) and outcome.status == 502
        return
    assert not isinstance(outcome, Failure)
    kept = []
    for tool in tools:
        if tool["name"] in allowed:
            kept.append(tool)
    assert outcome["tools"] == kept
    assert all(tool["name"] in allowed for tool in outcome["tools"])
    assert asked == [None] + cursors


@st.composite
def near_valid_replies(draw, result):
    """A good reply, sometimes changed in one or two places, or any JSON object at all."""
    if draw(st.integers(0, 4)) == 0:
        return draw(st.dictionaries(TEXT, JSON, max_size=4))
    data = {"jsonrpc": "2.0", "id": 1, "result": dict(result)}
    for _ in range(draw(st.integers(0, 2))):
        target = data if draw(st.booleans()) else data.get("result")
        if not isinstance(target, dict):
            continue
        change = draw(st.sampled_from(["set", "drop", "add"]))
        if change == "drop" and target:
            del target[draw(st.sampled_from(sorted(target)))]
        elif change == "set" and target:
            target[draw(st.sampled_from(sorted(target)))] = draw(
                JSON | st.sampled_from([1, 1.0, True, "1", "2.0", "complete", [], {}, [{}], [{"name": 1}]]))
        else:
            target[draw(TEXT)] = draw(JSON)
    return data


TOOL_ITEMS = st.lists(st.fixed_dictionaries({"name": TEXT}, optional={"description": TEXT}), max_size=3)


@st.composite
def tool_list_replies(draw):
    result = {"resultType": "complete", "tools": draw(TOOL_ITEMS)}
    if draw(st.booleans()):
        result["nextCursor"] = draw(st.none() | TEXT)
    return draw(near_valid_replies(result))


@settings(max_examples=400)
@given(tool_list_replies())
def test_p_toollist_1_a_page_is_the_servers_tools_and_marker_or_refused(data):
    try:
        tools, cursor = mcp_gateway.tool_page(data)
    except ValueError:
        event("refused")
        return
    event("accepted")
    assert type(tools) is list and all(type(tool) is dict and type(tool.get("name")) is str for tool in tools)
    assert cursor is None or type(cursor) is str
    assert tools == data["result"]["tools"] and cursor == data["result"].get("nextCursor")


# P-RESULT-1

def complete_envelope(data):
    """The rule's reading of a reply's envelope: its result, or None for a refusal."""
    if set(data) != {"jsonrpc", "id", "result"}:
        return None
    if data["jsonrpc"] != "2.0" or type(data["jsonrpc"]) is not str:
        return None
    if type(data["id"]) is not int or data["id"] != 1:
        return None
    if type(data["result"]) is not dict or data["result"].get("resultType") != "complete":
        return None
    return data["result"]


def envelope(**fields):
    data = {"jsonrpc": "2.0", "id": 1, "result": {"resultType": "complete", "content": []}}
    data.update(fields)
    return {field: value for field, value in data.items() if value is not None}


@settings(max_examples=400)
@given(near_valid_replies({"resultType": "complete", "content": []}))
@example(envelope())
@example(envelope(result={"resultType": "input_required", "inputRequests": {}}))
@example(envelope(result={"resultType": "task", "task": {"taskId": "1"}}))
@example(envelope(result={"resultType": "Complete"}))
@example(envelope(result={"resultType": "complete "}))
@example(envelope(result={"content": []}))
@example(envelope(result={}))
@example(envelope(extra="field"))
@example(envelope(error={"code": -32603, "message": "Internal error"}))
@example(envelope(result=None, error={"code": -32603, "message": "Internal error"}))
@example(envelope(id=True))
@example(envelope(id=1.0))
@example(envelope(id="1"))
@example(envelope(id=2))
@example(envelope(jsonrpc="2.0 "))
@example(envelope(jsonrpc=2.0))
@example(envelope(result=[]))
@example({"jsonrpc": "2.0", "id": 1})
def test_p_result_1_only_a_complete_result_in_an_exact_envelope_is_accepted(data):
    expected = complete_envelope(data)
    if expected is None:
        event("refused")
        with pytest.raises(ValueError):
            mcp_gateway.complete_result(data)
    else:
        event("accepted")
        assert mcp_gateway.complete_result(data) == expected


# P-CALLRESULT-1

@st.composite
def tool_results(draw):
    result = {"resultType": "complete", "content": draw(st.lists(st.dictionaries(TEXT, JSON, max_size=2), max_size=2))}
    if draw(st.booleans()):
        result["isError"] = draw(st.booleans())
    if draw(st.booleans()):
        result["structuredContent"] = draw(st.none() | st.dictionaries(TEXT, JSON, max_size=2))
    if draw(st.booleans()):
        result[draw(TEXT)] = draw(JSON)
    return draw(near_valid_replies(result))


GOOD_RESULT = {"resultType": "complete", "content": [{"type": "text", "text": "x"}]}


def result_reply(**fields):
    return {"jsonrpc": "2.0", "id": 1, "result": {**GOOD_RESULT, **fields}}


@settings(max_examples=400)
@given(tool_results())
@example(result_reply())
@example(result_reply(isError=True, structuredContent={"a": 1}))
@example(result_reply(isError=False, structuredContent=None))
@example(result_reply(isError="no"))
@example(result_reply(isError=0))
@example(result_reply(isError=1))
@example(result_reply(isError=None))
@example(result_reply(content={"type": "text"}))
@example(result_reply(content=["text"]))
@example(result_reply(structuredContent=[]))
@example(result_reply(structuredContent="text"))
@example(result_reply(extra="field"))
def test_p_callresult_1_a_result_has_only_the_fields_the_caller_may_see_or_is_refused(data):
    sent = data.get("result")
    must_refuse = isinstance(sent, dict) and (
        type(sent.get("content")) is not list
        or not all(type(item) is dict for item in sent["content"])
        or ("isError" in sent and sent["isError"] is not True and sent["isError"] is not False)
        or ("structuredContent" in sent and sent["structuredContent"] is not None
            and type(sent["structuredContent"]) is not dict))
    try:
        result = mcp_gateway.call_result(data)
    except ValueError:
        event("refused")
        return
    event("accepted")
    assert not must_refuse
    assert set(result) in ({"resultType", "content", "isError"},
                           {"resultType", "content", "isError", "structuredContent"})
    assert result["resultType"] == "complete"
    assert type(result["content"]) is list and all(type(item) is dict for item in result["content"])
    assert result["content"] == sent["content"]
    assert type(result["isError"]) is bool and result["isError"] == sent.get("isError", False)
    if "structuredContent" in result:
        assert type(result["structuredContent"]) is dict
        assert result["structuredContent"] == sent["structuredContent"]


# P-UPSTREAM-1

@st.composite
def caller_requests(draw):
    method = draw(st.sampled_from(["tools/call", "tools/list"]))
    canary = "canary-" + draw(st.text(alphabet=URLSAFE, min_size=22, max_size=40))
    capabilities = draw(st.dictionaries(TEXT, JSON, max_size=3))
    capabilities[draw(st.sampled_from(["elicitation", "roots", "sampling", "x"]))] = {"token": canary}
    meta = {PROTOCOL_VERSION: draw(st.just("2026-07-28") | TEXT), CAPABILITIES: capabilities,
            **draw(st.dictionaries(TEXT, JSON, max_size=2)), "authorization": canary}
    params = {**draw(st.dictionaries(TEXT.filter(lambda field: field not in ("name", "arguments")), JSON, max_size=3)),
              draw(st.sampled_from(["token", "dpop", "cursor", "task", "access_token"])): canary, "_meta": meta}
    if method == "tools/call":
        params["name"] = draw(VALID_NAME)
        if draw(st.booleans()):
            params["arguments"] = draw(st.dictionaries(TEXT, JSON, max_size=3))
    else:
        params["name"] = canary
        params["arguments"] = {"text": canary}
    cursor = draw(st.none() | TEXT) if method == "tools/list" else None
    credential = draw(st.text(alphabet=URLSAFE, min_size=22, max_size=128))
    return method, params, cursor, credential, canary


@settings(max_examples=300)
@given(caller_requests())
def test_p_upstream_1_only_named_fields_reach_the_tool_server(request):
    method, params, cursor, credential, canary = request
    sent = mcp_gateway.upstream_request(credential, method, params, cursor)

    expected_params = {"_meta": {PROTOCOL_VERSION: "2026-07-28", CAPABILITIES: {}}}
    expected_headers = {"authorization": "Bearer " + credential, "content-type": "application/json",
                        "accept": "application/json, text/event-stream", "accept-encoding": "identity",
                        "mcp-protocol-version": "2026-07-28", "mcp-method": method}
    if method == "tools/call":
        expected_params["name"] = params["name"]
        expected_params["arguments"] = params["arguments"] if "arguments" in params else {}
        expected_headers["mcp-name"] = params["name"]
    elif cursor is not None:
        expected_params["cursor"] = cursor

    assert sent.method == "POST" and str(sent.url) == "http://127.0.0.1:8767/mcp"
    assert json.loads(sent.content) == {"jsonrpc": "2.0", "id": 1, "method": method, "params": expected_params}
    headers = {name: value for name, value in sent.headers.items() if name not in ("host", "content-length")}
    assert headers == expected_headers
    assert canary.encode() not in sent.content and canary not in str(sent.headers.raw)


# P-TOOLCALL-1

USERS = [SUBJECT, "synthetic-user-b", "synthetic-user-c"]


@st.composite
def policies_and_calls(draw):
    policy = draw(st.dictionaries(st.sampled_from(USERS), st.frozensets(VALID_NAME, max_size=3), max_size=3))
    subject = draw(st.sampled_from(sorted(policy)) if policy and draw(st.integers(0, 3)) else st.sampled_from(USERS))
    own = sorted(policy.get(subject, ()))
    others = sorted(set().union(*policy.values()) - set(own)) if policy else []
    choices = [VALID_NAME, st.text(st.characters(blacklist_categories=("Cs",)), max_size=8)]
    if own:
        choices += [st.sampled_from(own)] * 4
    if others:
        choices += [st.sampled_from(others)] * 2
    names = draw(st.lists(st.one_of(choices), min_size=1, max_size=4))
    arguments = draw(st.dictionaries(TEXT, JSON, max_size=2))
    plain = draw(st.booleans())
    return policy, subject, names, arguments, plain


def name_header(name, plain):
    if plain and good_name(name) and not name.startswith("="):
        return name
    return "=?base64?" + base64.b64encode(name.encode("utf-8")).decode("ascii") + "?="


NEAR_MISSES = ["echo", "echo_admin", "echo.x", "echo-2", " echo", "echo ", "echo\n", "\techo", "ECHO", "Echo",
               "for_another_user"]


@settings(max_examples=40, suppress_health_check=[HealthCheck.too_slow])
@given(policies_and_calls())
@example(({SUBJECT: frozenset({"echo"}), "synthetic-user-b": frozenset({"for_another_user", "ECHO"})},
          SUBJECT, NEAR_MISSES, {}, False))
@example(({SUBJECT: frozenset({"echo"})}, SUBJECT, ["echo", "echo_admin", "Echo"], {}, True))
def test_p_toolcall_1_a_call_reaches_the_tool_server_exactly_when_the_policy_allows_it(case):
    policy, subject, names, arguments, plain = case
    with tempfile.TemporaryDirectory() as folder:
        lab = Lab(Path(folder), policy)
        lab.fake = fake()
        token = lab.token(sub=subject)
        outcomes = []

        async def check(client):
            for name in names:
                before = len(lab.sent)
                response = await lab.post(client, *call(name, arguments, headers={"Mcp-Name": name_header(name, plain)}),
                                          token=token)
                outcomes.append((name, len(lab.sent) - before, response.status_code, response.json()))

        lab.run(check)

    for name, reached, status, body in outcomes:
        allowed = subject in policy and name in policy[subject]
        event("allowed" if allowed else "not allowed")
        assert reached == (1 if allowed else 0), (name, subject, policy)
        assert status == 200
        if allowed:
            assert "result" in body
        else:
            # The policy's refusal, not a header mismatch that stopped the call before the policy was asked.
            assert body["error"] == {"code": -32602, "message": "Unknown tool"}
