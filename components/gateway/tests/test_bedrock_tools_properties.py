"""Property tests for tool use in the Bedrock adapter: rules P-TOOLS-1, P-TOOLS-2,
P-TOOLREPLY-1 and P-TOOLREPLY-2 in workflow/verification/properties/rules.md.

Each test states its rule again in plain Python and compares the adapter with that.
"""

import json
import re

from hypothesis import example, given, settings
from hypothesis import strategies as st

import bedrock
import gateway
from bedrock import AdapterError
from lab_fixtures import routes
from test_gateway_properties import (STOPS, json_values, odd_text, parse_events, same, stream_event,
                                     usage_values)

FORM = r"[A-Za-z0-9_-]{1,64}"
POOL = ["a", "lab_echo", "mcp__lab__lab_echo", "n" * 64, "A-1"]
BAD_NAMES = ["", "n" * 65, "a b", "a.b", "a\n", "é", 7, None, ["a"]]
good_names = st.sampled_from(POOL) | st.from_regex(FORM, fullmatch=True)
ID_FORM = r"[A-Za-z0-9_.:-]{1,64}"
identifiers = st.sampled_from(["toolu_1", "tooluse_synthetic-1", "i" * 64, "a.b:c"]) | st.from_regex(ID_FORM, fullmatch=True)
objects = st.dictionaries(st.text(max_size=5), json_values, max_size=3)
schemas = st.fixed_dictionaries({"type": st.just("object")}, optional={"properties": objects,
                                                                      "required": st.lists(st.text(max_size=5), max_size=2)})
texts = st.text(min_size=1, max_size=10)
text_block = st.fixed_dictionaries({"type": st.just("text"), "text": texts})


def of_form(value, form=FORM):
    return isinstance(value, str) and re.fullmatch(form, value) is not None and not value.endswith("\n")


def is_id(value):
    return of_form(value, ID_FORM)


@st.composite
def tools_offered(draw, max_size=16):
    names = draw(st.lists(good_names, unique=True, max_size=max_size))
    tools = []
    for name in names:
        tool = {"name": name, "input_schema": draw(schemas)}
        if draw(st.booleans()):
            tool["description"] = draw(texts)
        if draw(st.booleans()):
            tool["defer_loading"] = draw(st.booleans())
        tools.append(tool)
    return tools


@st.composite
def well_formed_requests(draw):
    tools = draw(tools_offered())
    sent = [tool["name"] for tool in tools if not tool.get("defer_loading")]
    messages = []
    for _ in range(draw(st.integers(1, 4))):
        role = draw(st.sampled_from(["user", "assistant"]))
        if draw(st.booleans()):
            messages.append({"role": role, "content": draw(texts)})
            continue
        kinds = ["text"] + (["tool"] * 2 if sent else [])
        blocks = []
        for kind in draw(st.lists(st.sampled_from(kinds), min_size=1, max_size=3)):
            if kind == "text":
                blocks.append(draw(text_block))
            elif role == "assistant":
                blocks.append({"type": "tool_use", "id": draw(identifiers), "name": draw(st.sampled_from(sent)),
                               "input": draw(objects)})
            else:
                block = {"type": "tool_result", "tool_use_id": draw(identifiers),
                         "content": draw(texts | st.lists(text_block, min_size=1, max_size=2))}
                if draw(st.booleans()):
                    block["is_error"] = draw(st.booleans())
                blocks.append(block)
        messages.append({"role": role, "content": blocks})
    body = {"model": "lab-claude-text", "max_tokens": 16, "messages": messages, "tools": tools}
    if draw(st.booleans()):
        body["tool_choice"] = {"type": "auto"}
    if draw(st.booleans()):
        body["stream"] = draw(st.booleans())
    return body


wrong_values = json_values | st.sampled_from(BAD_NAMES + [True, False, 0, 1, "", [], {}, {"type": "object"},
                                                           {"type": "auto"}, {"type": "any"}])


@st.composite
def changed_requests(draw):
    """A well-formed request with one thing changed: a field of a tool, of a block, or of the request."""
    body = draw(well_formed_requests())
    places = ["tools", "tool_choice", "seventeen", "repeat", "swap"]
    if body["tools"]:
        places += ["tool"] * 4
    blocks = [(message, block) for message in body["messages"] if isinstance(message["content"], list)
              for block in message["content"]]
    if blocks:
        places += ["block"] * 4
    place = draw(st.sampled_from(places))
    if place == "tools":
        body["tools"] = draw(wrong_values)
    elif place == "tool_choice":
        body["tool_choice"] = draw(wrong_values)
    elif place == "seventeen":
        body["tools"] = [{"name": f"tool_{n}", "input_schema": {"type": "object"}}
                         for n in range(draw(st.sampled_from([16, 17])))]
    elif place == "repeat":
        body["tools"] = body["tools"] + body["tools"][:1]
    elif place == "swap":
        for message in body["messages"]:
            message["role"] = "user" if message["role"] == "assistant" else "assistant"
    elif place == "tool":
        tool = draw(st.sampled_from(body["tools"]))
        name = draw(st.sampled_from(["name", "description", "input_schema", "defer_loading", "type",
                                     "cache_control"]))
        if name in tool and draw(st.booleans()):
            del tool[name]
        else:
            tool[name] = draw(wrong_values)
    else:
        message, block = draw(st.sampled_from(blocks))
        name = draw(st.sampled_from(sorted(block) + ["is_error", "cache_control", "name"]))
        if name in block and draw(st.booleans()):
            del block[name]
        else:
            block[name] = draw(wrong_values | st.sampled_from(["tool_use", "tool_result", "text", "image"]))
    return body


def prepare(body, tool_use):
    text = json.dumps(body).encode()
    gateway.strict_json(text)
    try:
        return bedrock.prepare(text, routes(tool_use=tool_use))[1]
    except AdapterError as error:
        assert error.status == 400
        return None


# P-TOOLS-1 -----------------------------------------------------------------------

def has_a_tool_field(body):
    if "tool_choice" in body or ("tools" in body and not (type(body["tools"]) is list and not body["tools"])):
        return True
    messages = body.get("messages")
    return isinstance(messages, list) and any(
        isinstance(message, dict) and isinstance(message.get("content"), list)
        and any(isinstance(block, dict) and block.get("type") in ("tool_use", "tool_result")
                for block in message["content"])
        for message in messages)


EMPTY_TOOLS = {"model": "lab-claude-text", "max_tokens": 16, "messages": [{"role": "user", "content": "p"}],
               "tools": []}


@settings(max_examples=300)
@given(well_formed_requests() | changed_requests())
@example(EMPTY_TOOLS)
@example({**EMPTY_TOOLS, "tools": [{"name": "a", "input_schema": {"type": "object"}}]})
@example({**EMPTY_TOOLS, "tools": [{"name": "a", "input_schema": {"type": "object"}, "defer_loading": True}]})
@example({**EMPTY_TOOLS, "tool_choice": {"type": "auto"}})
@example({**EMPTY_TOOLS, "messages": [{"role": "assistant", "content": [
    {"type": "tool_use", "id": "i", "name": "a", "input": {}}]}]})
@example({**EMPTY_TOOLS, "messages": [{"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "i", "content": "r"}]}]})
def test_p_tools_1_a_route_without_tool_use_refuses_every_tool_field(body):
    args = prepare(body, tool_use=False)
    if has_a_tool_field(body):
        assert args is None
    if args is not None:
        assert "toolConfig" not in args
    if same(body, EMPTY_TOOLS):
        assert args is not None


# P-TOOLS-2 -----------------------------------------------------------------------

def expected_blocks(message, sent):
    content = message["content"]
    if isinstance(content, str):
        return [{"text": content}]
    blocks = []
    for block in content:
        if block["type"] == "text":
            blocks.append({"text": block["text"]})
        elif block["type"] == "tool_use":
            assert message["role"] == "assistant" and block["name"] in sent
            assert set(block) == {"type", "id", "name", "input"}
            assert is_id(block["id"]) and isinstance(block["input"], dict)
            blocks.append({"toolUse": {"toolUseId": block["id"], "name": block["name"], "input": block["input"]}})
        else:
            assert block["type"] == "tool_result" and message["role"] == "user" and is_id(block["tool_use_id"])
            assert sent and set(block) <= {"type", "tool_use_id", "content", "is_error"}
            assert type(block.get("is_error", False)) is bool
            text = block["content"]
            assert text and (isinstance(text, str) or all(part["text"] for part in text))
            blocks.append({"toolResult": {
                "toolUseId": block["tool_use_id"],
                "content": [{"text": text}] if isinstance(text, str) else [{"text": part["text"]} for part in text],
                "status": "error" if block.get("is_error") is True else "success"}})
    return blocks


def check_within_the_rule(body, args):
    tools = body.get("tools", [])
    assert type(tools) is list and len(tools) <= 16
    names = [tool["name"] for tool in tools]
    assert all(of_form(name) for name in names) and len(set(names)) == len(names)
    assert all(type(tool.get("defer_loading", False)) is bool for tool in tools)
    assert all(isinstance(tool.get("description", "d"), str) and tool.get("description", "d") for tool in tools)
    assert all(set(tool) <= {"name", "description", "input_schema", "defer_loading"} for tool in tools)
    assert all(isinstance(tool["input_schema"], dict) and tool["input_schema"].get("type") == "object"
               for tool in tools)
    assert same(body.get("tool_choice", {"type": "auto"}), {"type": "auto"})
    kept = [tool for tool in tools if tool.get("defer_loading") is not True]
    assert ("toolConfig" in args) == bool(kept)
    if kept:
        assert same(args["toolConfig"], {"tools": [{"toolSpec": {
            "name": tool["name"], "inputSchema": {"json": tool["input_schema"]},
            **({"description": tool["description"]} if "description" in tool else {})}} for tool in kept]})
    sent = {tool["name"] for tool in kept}
    assert len(args["messages"]) == len(body["messages"])
    for message, converted in zip(body["messages"], args["messages"]):
        assert same(converted, {"role": message["role"], "content": expected_blocks(message, sent)})
    assert set(args) <= {"modelId", "messages", "inferenceConfig", "toolConfig"}


def one_tool(**changes):
    return {"model": "lab-claude-text", "max_tokens": 16, "messages": [{"role": "user", "content": "p"}],
            "tools": [{"name": "a", "input_schema": {"type": "object"}, **changes}]}


def with_blocks(call=None, result=None, **tool):
    body = one_tool(**tool)
    body["messages"] += [
        {"role": "assistant", "content": [{"type": "tool_use", "id": "i", "name": "a", "input": {}, **(call or {})}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "i", "content": "r", **(result or {})}]}]
    return body


@settings(max_examples=500)
@given(changed_requests() | well_formed_requests())
@example(one_tool(name="n" * 65))
@example(one_tool(name="a\n"))
@example(one_tool(name="a b"))
@example(one_tool(name=""))
@example(one_tool(description=""))
@example(one_tool(description=7))
@example(one_tool(defer_loading=1))
@example(one_tool(defer_loading=None))
@example(one_tool(input_schema={"type": "string"}))
@example(one_tool(input_schema=[]))
@example(one_tool(type="custom"))
@example({**one_tool(), "tool_choice": {"type": "any"}})
@example({**one_tool(), "tool_choice": {"type": "auto", "disable_parallel_tool_use": False}})
@example({**one_tool(), "tools": [{"name": f"tool_{n}", "input_schema": {"type": "object"}} for n in range(17)]})
@example({**one_tool(), "tools": one_tool()["tools"] * 2})
@example(with_blocks(defer_loading=True))
@example(with_blocks(call={"name": "b"}))
@example(with_blocks(call={"id": "i" * 65}))
@example(with_blocks(call={"id": "a\n"}))
@example(with_blocks(call={"input": []}))
@example(with_blocks(call={"cache_control": {}}))
@example(with_blocks(result={"tool_use_id": "i" * 65}))
@example(with_blocks(result={"tool_use_id": "a/b"}))
@example(with_blocks(result={"tool_use_id": "a.b:c"}))
@example(with_blocks(call={"id": "a.b:c"}))
@example(with_blocks(call={"id": "a b"}))
@example(one_tool(name="a.b"))
@example(one_tool(name="a:b"))
@example(with_blocks(result={"is_error": 1}))
@example(with_blocks(result={"is_error": None}))
@example(with_blocks(result={"is_error": True}))
@example(with_blocks(result={"content": ""}))
@example(with_blocks(result={"content": []}))
@example(with_blocks(result={"extra": 1}))
@example({**one_tool(), "messages": [{"role": "user", "content": [
    {"type": "tool_use", "id": "i", "name": "a", "input": {}}]}]})
@example({**one_tool(), "messages": [{"role": "assistant", "content": [
    {"type": "tool_result", "tool_use_id": "i", "content": "r"}]}]})
# Pinned: which generated requests are tried shifts when any constant in the project changes.
@example({"model": "lab-claude-text", "max_tokens": 16, "tools": [], "messages": [{"role": "user", "content": [
    {"type": "text", "text": "0"}, {"type": "tool_result", "tool_use_id": "toolu_1", "content": "0"}]}]})
def test_p_tools_2_an_accepted_request_carries_the_callers_tools_and_blocks(body):
    args = prepare(body, tool_use=True)
    if args is not None:
        check_within_the_rule(body, args)


@settings(max_examples=300)
@given(well_formed_requests())
@example(with_blocks())
@example({**one_tool(), "tools": [{"name": f"tool_{n}", "input_schema": {"type": "object"}} for n in range(16)]})
@example(one_tool(name="n" * 64))
def test_p_tools_2_a_well_formed_request_with_tools_is_accepted(body):
    args = prepare(body, tool_use=True)
    assert args is not None
    check_within_the_rule(body, args)


# P-TOOLREPLY-1 -------------------------------------------------------------------

sent_names = st.sets(st.sampled_from(POOL), max_size=3)


@st.composite
def reply_contents(draw):
    """The content of an ordinary reply: well formed, or with one thing in it changed."""
    sent = draw(sent_names)
    blocks = []
    for _ in range(draw(st.integers(1, 4))):
        if sent and draw(st.booleans()):
            blocks.append({"toolUse": {"toolUseId": draw(identifiers), "name": draw(st.sampled_from(sorted(sent))),
                                       "input": draw(objects),
                                       **draw(st.sampled_from([{}, {"type": "tool_use"}]))}})
        else:
            blocks.append({"text": draw(odd_text)})
    well_formed = True
    change = draw(st.sampled_from(["none", "none", "field", "block", "any", "names"]))
    calls = [block["toolUse"] for block in blocks if "toolUse" in block]
    if change == "field" and calls:
        call = draw(st.sampled_from(calls))
        name = draw(st.sampled_from(["toolUseId", "name", "input", "type", "extra"]))
        if name == "type":
            call[name] = draw(wrong_values.filter(lambda value: value != "tool_use"))
        elif name in call and draw(st.booleans()):
            del call[name]
        else:
            call[name] = draw(wrong_values | st.sampled_from(POOL + ["i" * 65]))
        well_formed = None
    elif change == "block":
        blocks[draw(st.integers(0, len(blocks) - 1))] = draw(json_values | st.sampled_from(
            [{"toolUse": None}, {"image": {}}, {"toolResult": {}}, {"text": "t", "toolUse": {}}]))
        well_formed = None
    elif change == "any":
        return draw(json_values), sent, None
    elif change == "names" and calls:
        sent = draw(sent_names)
        well_formed = None
    return blocks, sent, well_formed


def check_reply_blocks(content, sent, blocks):
    assert isinstance(content, list) and len(blocks) == len(content) and content
    for given_block, block in zip(content, blocks):
        assert isinstance(given_block, dict) and len(given_block) == 1
        if "text" in given_block:
            assert same(block, {"type": "text", "text": given_block["text"]}) and isinstance(block["text"], str)
        else:
            call = given_block["toolUse"]
            assert set(call) - {"type"} == {"toolUseId", "name", "input"}
            assert call.get("type", "tool_use") == "tool_use"
            assert is_id(call["toolUseId"]) and isinstance(call["name"], str) and call["name"] in sent
            assert isinstance(call["input"], dict)
            assert same(block, {"type": "tool_use", "id": call["toolUseId"], "name": call["name"],
                                "input": call["input"]})


def call(**changes):
    return [{"toolUse": {"toolUseId": "i", "name": "a", "input": {}, **changes}}]


@settings(max_examples=500)
@given(reply_contents())
@example((call(), {"a"}, True))
@example((call(), set(), None))
@example((call(name="lab_echo"), {"a"}, None))
@example((call(toolUseId="i" * 64), {"a"}, True))
@example((call(toolUseId="i" * 65), {"a"}, None))
@example((call(toolUseId="a\n"), {"a"}, None))
@example((call(toolUseId="a.b:c"), {"a"}, True))
@example((call(toolUseId="a/b"), {"a"}, None))
@example((call(name="a.b"), {"a", "a.b"}, None))
@example((call(toolUseId=""), {"a"}, None))
@example((call(input=[]), {"a"}, None))
@example((call(input=None), {"a"}, None))
@example((call(type="tool_use"), {"a"}, True))
@example((call(type="server_tool_use"), {"a"}, None))
@example((call(type=None), {"a"}, None))
@example((call(type="TOOL_USE"), {"a"}, None))
@example((call(type=" tool_use"), {"a"}, None))
@example((call(type="mcp_tool_use"), {"a"}, None))
@example((call(extra=1), {"a"}, None))
@example((call(type="tool_use", extra=1), {"a"}, None))
@example(([{"toolUse": {"toolUseId": "i", "name": "a"}}], {"a"}, None))
@example(([], {"a"}, None))
def test_p_toolreply_1_an_ordinary_reply_gives_its_own_blocks_or_is_refused(case):
    content, sent, well_formed = case
    try:
        blocks = bedrock.output_blocks(content, sent)
    except AdapterError as error:
        assert error.status == 502 and not well_formed
        return
    check_reply_blocks(content, sent, blocks)
    called = any("toolUse" in block for block in content)
    usage = {"input_tokens": 1, "output_tokens": 1}
    for stop in STOPS + ["tool_use"]:
        try:
            answer = bedrock.message("alias", "msg_id", blocks, stop, usage)
        except AdapterError as error:
            assert error.status == 502 and (stop == "tool_use") != called
        else:
            assert answer["stop_reason"] == stop and (stop == "tool_use") == called


# P-TOOLREPLY-2 -------------------------------------------------------------------

@st.composite
def split(draw, text):
    cuts = sorted(draw(st.lists(st.integers(0, len(text)), max_size=4)))
    pieces = [text[a:b] for a, b in zip([0] + cuts, cuts + [len(text)])]
    return pieces


@st.composite
def well_formed_tool_streams(draw):
    """A sequence of text blocks and tool calls, with what should come out for each block."""
    sent = draw(st.sets(st.sampled_from(POOL), min_size=1, max_size=3))
    events = [{"messageStart": {"role": "assistant"}}]
    expected = []
    for index in range(draw(st.integers(1, 4))):
        if draw(st.booleans()):
            identity, name, value = draw(identifiers), draw(st.sampled_from(sorted(sent))), draw(objects)
            events.append({"contentBlockStart": {"contentBlockIndex": index, "start": {
                "toolUse": {"toolUseId": identity, "name": name,
                            **draw(st.sampled_from([{}, {"type": "tool_use"}]))}}}})
            pieces = [] if not value and draw(st.booleans()) else draw(split(json.dumps(value)))
            events += [{"contentBlockDelta": {"contentBlockIndex": index, "delta": {"toolUse": {"input": piece}}}}
                       for piece in pieces]
            expected.append(("call", identity, name, value))
        else:
            explicit = draw(st.booleans())
            deltas = draw(st.lists(odd_text, min_size=0 if explicit else 1, max_size=3))
            if explicit:
                events.append({"contentBlockStart": {"start": {}, "contentBlockIndex": index}})
            events += [{"contentBlockDelta": {"contentBlockIndex": index, "delta": {"text": text}}}
                       for text in deltas]
            expected.append(("text", deltas))
        events.append({"contentBlockStop": {"contentBlockIndex": index}})
    called = any(block[0] == "call" for block in expected)
    events.append({"messageStop": {"stopReason": "tool_use" if called else draw(st.sampled_from(STOPS))}})
    events.append({"metadata": {"usage": draw(usage_values)}})
    return events, sent, expected


tool_event = st.one_of(
    stream_event(),
    st.fixed_dictionaries({"contentBlockStart": st.fixed_dictionaries({
        "contentBlockIndex": st.integers(0, 3),
        "start": st.fixed_dictionaries({"toolUse": st.fixed_dictionaries(
            {"toolUseId": identifiers | wrong_values, "name": st.sampled_from(POOL) | wrong_values},
            optional={"input": json_values, "type": json_values}) | json_values}) | json_values})}),
    st.fixed_dictionaries({"contentBlockDelta": st.fixed_dictionaries({
        "contentBlockIndex": st.integers(0, 3),
        "delta": st.fixed_dictionaries({"toolUse": st.fixed_dictionaries(
            {"input": st.sampled_from(["", "{", "}", "{}", "[]", '{"a": 1}', '"a"', "1", "{} {}"]) | wrong_values},
            optional={"more": json_values}) | json_values}, optional={"text": odd_text})})}),
    st.just({"messageStop": {"stopReason": "tool_use"}}),
    st.sampled_from(["malformed_tool_use", "guardrail_intervened"]).map(lambda r: {"messageStop": {"stopReason": r}}),
)


@st.composite
def changed_tool_streams(draw):
    events, sent, _ = draw(well_formed_tool_streams())
    at = draw(st.integers(0, len(events) - 1))
    change = draw(st.sampled_from(["replace", "remove", "repeat", "names", "cut"]))
    if change == "replace":
        events[at] = draw(tool_event)
    elif change == "remove":
        del events[at]
    elif change == "repeat":
        events.insert(at, events[at])
    elif change == "names":
        sent = draw(sent_names)
    else:
        events = events[:at]
    return events, sent


def run(events, sent):
    try:
        return parse_events(list(bedrock.stream_events(events, "alias", "msg_id", names=sent)))
    except AdapterError as error:
        assert error.status in (502, 429)
        if error.status == 429:
            assert any(isinstance(event, dict) and "throttlingException" in event for event in events)
        return None


def started_calls(events):
    return [event["content_block"] for event in events
            if event["type"] == "content_block_start" and event["content_block"]["type"] == "tool_use"]


START = {"messageStart": {"role": "assistant"}}
END = [{"messageStop": {"stopReason": "tool_use"}}, {"metadata": {"usage": {"inputTokens": 1, "outputTokens": 1}}}]


def one_call(*pieces, name="a", identity="i", stop=None):
    return [START,
            {"contentBlockStart": {"contentBlockIndex": 0, "start": {"toolUse": {"toolUseId": identity, "name": name}}}},
            *({"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"toolUse": {"input": piece}}}}
              for piece in pieces),
            {"contentBlockStop": {"contentBlockIndex": 0}},
            *(END if stop is None else [{"messageStop": {"stopReason": stop}}, END[1]])]


TEXT_ONLY = [START, {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "t"}}},
             {"contentBlockStop": {"contentBlockIndex": 0}}, *END]


@settings(max_examples=500)
@given(st.tuples(st.lists(tool_event, max_size=8), sent_names) | changed_tool_streams())
@example((one_call("{}"), {"a"}))
@example((one_call("{}"), set()))
@example((one_call("{}", name="lab_echo"), {"a"}))
@example((one_call("{}", identity="i" * 65), {"a"}))
@example((one_call("{}", identity="a\n"), {"a"}))
@example((one_call("[]"), {"a"}))
@example((one_call('{"a": 1', ), {"a"}))
@example((one_call('{"a": 1, "a": 2}'), {"a"}))
@example((one_call('{"a": NaN}'), {"a"}))
@example((one_call("{}", " {}"), {"a"}))
@example((one_call("1"), {"a"}))
@example((one_call("{}", stop="malformed_tool_use"), {"a"}))
@example((one_call("{}", stop="max_tokens"), {"a"}))
@example((one_call(stop="max_tokens"), {"a"}))
@example((one_call("{}", stop="end_turn"), {"a"}))
@example((one_call("{}", identity="a.b:c"), {"a"}))
@example((one_call("{}", identity="a/b"), {"a"}))
@example((TEXT_ONLY, {"a"}))
def test_p_toolreply_2_any_events_give_events_or_refuse_and_a_call_is_only_to_a_sent_tool(case):
    events, sent = case
    parsed = run(events, sent)
    if parsed is None:
        return
    assert [event["type"] for event in parsed].count("message_start") == 1
    assert parsed[-1]["type"] == "message_stop"
    calls = started_calls(parsed)
    for block in calls:
        assert block["name"] in sent and is_id(block["id"]) and block["input"] == {}
    inputs = [event["delta"]["partial_json"] for event in parsed
              if event["type"] == "content_block_delta" and event["delta"]["type"] == "input_json_delta"]
    assert len(inputs) == len(calls)
    for text in inputs:
        assert isinstance(gateway.strict_json(text.encode()), dict)
    reason = next(event["delta"]["stop_reason"] for event in parsed if event["type"] == "message_delta")
    assert reason in STOPS + ["tool_use"] and (reason == "tool_use") == bool(calls)


@settings(max_examples=300)
@given(well_formed_tool_streams())
@example((one_call(), {"a"}, [("call", "i", "a", {})]))
@example((one_call(""), {"a"}, [("call", "i", "a", {})]))
@example((one_call('{"a"', ': [1, {"b": null}]}'), {"a"}, [("call", "i", "a", {"a": [1, {"b": None}]})]))
@example((one_call("{}", identity="i" * 64, name="n" * 64), {"n" * 64}, [("call", "i" * 64, "n" * 64, {})]))
def test_p_toolreply_2_well_formed_events_keep_each_call_whole_and_in_order(stream):
    events, sent, expected = stream
    parsed = run(events, sent)
    assert parsed is not None
    assert parsed[0]["type"] == "message_start" and parsed[-1]["type"] == "message_stop"
    body = parsed[1:-2]
    assert parsed[-2]["type"] == "message_delta"
    assert parsed[-2]["delta"]["stop_reason"] == events[-2]["messageStop"]["stopReason"]
    position = 0
    for index, block in enumerate(expected):
        if block[0] == "call":
            _, identity, name, value = block
            assert body[position] == {"type": "content_block_start", "index": index, "content_block": {
                "type": "tool_use", "id": identity, "name": name, "input": {}}}
            delta = body[position + 1]
            assert delta["type"] == "content_block_delta" and delta["index"] == index
            assert delta["delta"]["type"] == "input_json_delta"
            assert same(json.loads(delta["delta"]["partial_json"]), value)
            position += 2
        else:
            assert body[position] == {"type": "content_block_start", "index": index,
                                      "content_block": {"type": "text", "text": ""}}
            texts_out = body[position + 1:position + 1 + len(block[1])]
            assert [event["delta"] for event in texts_out] == [{"type": "text_delta", "text": t} for t in block[1]]
            position += 1 + len(block[1])
        assert body[position] == {"type": "content_block_stop", "index": index}
        position += 1
    assert position == len(body)
