import json

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
HEADERS = {"Authorization": "Bearer local-mock-only"}
ECHO = {"name": "mcp__lab__lab_echo", "description": "Return the text it is given.",
        "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}}}
ADD = {"name": "mcp__lab__lab_add", "input_schema": {"type": "object"}}
ASKED = [
    {"role": "user", "content": "Hello"},
    {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_mock_1", "name": "mcp__lab__lab_echo", "input": {"text": "MOCK_TOOL_CALL"}}]},
]
RESULT_TEXT = '{"result":"MOCK_TOOL_CALL"}'


def post(stream=False, **fields):
    body = {"model": "claude-sonnet-4-6", "max_tokens": 100, "stream": stream,
            "messages": [{"role": "user", "content": "Hello"}], **fields}
    # Encoded here, with escapes, so that a test can send text the client would refuse to encode.
    response = client.post("/v1/messages?delay=0", content=json.dumps(body),
                           headers={**HEADERS, "Content-Type": "application/json"})
    assert response.status_code == 200
    return response


def events(response):
    return [json.loads(line.removeprefix("data: ")) for line in response.text.splitlines()
            if line.startswith("data: ")]


def with_result(content):
    return ASKED + [{"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_mock_1", "content": content}]}]


@pytest.mark.parametrize("name", ["mcp__lab__lab_echo", "lab_echo"])
def test_asks_for_the_echo_tool_when_it_is_offered(name):
    body = post(tools=[ADD, {**ECHO, "name": name}]).json()
    assert body["stop_reason"] == "tool_use"
    [block] = body["content"]
    assert block["type"] == "tool_use" and block["name"] == name
    assert block["input"] == {"text": "MOCK_TOOL_CALL"} and block["id"].startswith("toolu_mock_")


def test_asks_for_the_echo_tool_in_a_stream():
    stream = events(post(stream=True, tools=[ECHO]))
    assert [event["type"] for event in stream] == [
        "message_start", "content_block_start", "content_block_delta", "content_block_stop",
        "message_delta", "message_stop"]
    block = stream[1]["content_block"]
    assert block["type"] == "tool_use" and block["name"] == "mcp__lab__lab_echo" and block["input"] == {}
    assert block["id"].startswith("toolu_mock_")
    assert stream[2]["delta"]["type"] == "input_json_delta"
    assert json.loads(stream[2]["delta"]["partial_json"]) == {"text": "MOCK_TOOL_CALL"}
    assert stream[4]["delta"]["stop_reason"] == "tool_use"


@pytest.mark.parametrize("tools", [None, [], [ADD], [{"name": "not_lab_echo"}], [{"name": "lab_echo_2"}], [{}]])
def test_gives_the_fixed_reply_when_the_echo_tool_is_not_offered(tools):
    body = post(tools=tools).json()
    assert body["stop_reason"] == "end_turn"
    assert body["content"] == [{"type": "text", "text": "MOCK_OK — Local inference working"}]
    stream = events(post(stream=True, tools=tools))
    assert [event["delta"] for event in stream if event["type"] == "content_block_delta"] == [
        {"type": "text_delta", "text": "MOCK_OK — "}, {"type": "text_delta", "text": "Local inference working"}]


@pytest.mark.parametrize("content", [RESULT_TEXT, [{"type": "text", "text": RESULT_TEXT}]])
def test_reports_a_tool_result_and_does_not_ask_again(content):
    expected = "MOCK_TOOL_OK — lab_echo returned: " + RESULT_TEXT
    body = post(tools=[ECHO], messages=with_result(content)).json()
    assert body["stop_reason"] == "end_turn"
    assert body["content"] == [{"type": "text", "text": expected}]
    stream = events(post(stream=True, tools=[ECHO], messages=with_result(content)))
    assert "".join(event["delta"]["text"] for event in stream if event["type"] == "content_block_delta") == expected
    assert stream[-2]["delta"]["stop_reason"] == "end_turn"


def test_reports_a_failed_tool_call_as_a_failure():
    messages = with_result("permission refused")
    messages[-1]["content"][0]["is_error"] = True
    expected = "MOCK_TOOL_FAILED — lab_echo did not run: permission refused"
    assert post(tools=[ECHO], messages=messages).json()["content"][0]["text"] == expected
    stream = events(post(stream=True, tools=[ECHO], messages=messages))
    assert "".join(event["delta"]["text"] for event in stream if event["type"] == "content_block_delta") == expected


@pytest.mark.parametrize(("content", "shown"), [
    (None, ""), ([{"type": "image"}], ""), ([{"type": "text", "text": 5}, "x", {"type": "text", "text": "kept"}], "kept"),
    ("\ud800", "?"), (5, "")])
def test_a_tool_result_of_an_unexpected_shape_still_gets_a_whole_reply(content, shown):
    expected = "MOCK_TOOL_OK — lab_echo returned: " + shown
    assert post(tools=[ECHO], messages=with_result(content)).json()["content"][0]["text"] == expected
    stream = events(post(stream=True, tools=[ECHO], messages=with_result(content)))
    assert stream[-1]["type"] == "message_stop"
    assert "".join(event["delta"]["text"] for event in stream if event["type"] == "content_block_delta") == expected


def test_an_earlier_tool_result_does_not_decide_a_later_turn():
    messages = with_result(RESULT_TEXT) + [{"role": "assistant", "content": "done"},
                                           {"role": "user", "content": "again"}]
    assert post(tools=[ECHO], messages=messages).json()["stop_reason"] == "tool_use"


def test_the_credential_is_checked_before_the_script():
    response = client.post("/v1/messages", json={"model": "m", "max_tokens": 1, "tools": [ECHO],
                                                 "messages": [{"role": "user", "content": "Hello"}]})
    assert response.status_code == 401


# The second step: a tool of GitHub's server, when it is offered as well.

FILE = {"name": "mcp__lab__get_file_contents", "input_schema": {"type": "object"}}
FILE_INPUT = {"owner": "octocat", "repo": "Hello-World", "path": "README"}
ASKED_FILE = with_result(RESULT_TEXT) + [{"role": "assistant", "content": [
    {"type": "tool_use", "id": "toolu_mock_2", "name": "mcp__lab__get_file_contents", "input": FILE_INPUT}]}]


def with_file_result(content, **marks):
    return ASKED_FILE + [{"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_mock_2", "content": content, **marks}]}]


@pytest.mark.parametrize("name", ["mcp__lab__get_file_contents", "get_file_contents"])
def test_asks_for_the_file_tool_once_the_echo_tool_has_returned(name):
    tools = [ECHO, ADD, {**FILE, "name": name}]
    # First the echo tool, as when it is offered alone.
    assert post(tools=tools).json()["content"][0]["name"] == "mcp__lab__lab_echo"
    body = post(tools=tools, messages=with_result(RESULT_TEXT)).json()
    assert body["stop_reason"] == "tool_use"
    [block] = body["content"]
    assert block["type"] == "tool_use" and block["name"] == name and block["input"] == FILE_INPUT
    stream = events(post(stream=True, tools=tools, messages=with_result(RESULT_TEXT)))
    assert stream[1]["content_block"]["name"] == name
    assert json.loads(stream[2]["delta"]["partial_json"]) == FILE_INPUT


def test_reports_both_results_and_asks_for_nothing_more():
    expected = ("MOCK_TOOL_OK — lab_echo returned: " + RESULT_TEXT
                + "\nMOCK_TOOL_OK — get_file_contents returned: Hello World!")
    messages = with_file_result([{"type": "text", "text": "Hello World!"}])
    body = post(tools=[ECHO, FILE], messages=messages).json()
    assert body["stop_reason"] == "end_turn" and body["content"] == [{"type": "text", "text": expected}]
    stream = events(post(stream=True, tools=[ECHO, FILE], messages=messages))
    assert "".join(event["delta"]["text"] for event in stream if event["type"] == "content_block_delta") == expected


def test_a_failed_echo_call_ends_the_script_and_a_failed_file_call_is_reported_as_a_failure():
    refused = ASKED + [{"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_mock_1", "content": "refused", "is_error": True}]}]
    assert post(tools=[ECHO, FILE], messages=refused).json()["content"] == [
        {"type": "text", "text": "MOCK_TOOL_FAILED — lab_echo did not run: refused"}]
    failed = with_file_result("the tool server failed", is_error=True)
    assert post(tools=[ECHO, FILE], messages=failed).json()["content"] == [
        {"type": "text", "text": "MOCK_TOOL_FAILED — get_file_contents did not run: the tool server failed"}]


@pytest.mark.parametrize("tools", [[FILE], [ADD, FILE], [{"name": "not_get_file_contents"}, FILE]])
def test_the_file_tool_alone_is_not_asked_for(tools):
    assert post(tools=tools).json()["content"] == [{"type": "text", "text": "MOCK_OK — Local inference working"}]


def test_results_with_odd_identifiers_still_get_a_whole_reply():
    for identifier in (None, 5, {"a": 1}, ["x"]):
        messages = ASKED + [{"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": identifier, "content": "x"}]}]
        assert post(tools=[ECHO], messages=messages).json()["content"][0]["text"] == "MOCK_TOOL_OK — lab_echo returned: x"


def test_a_result_that_comes_before_its_call_still_gets_a_whole_reply():
    use = {"type": "tool_use", "id": "t", "name": "get_file_contents", "input": {}}
    result = {"type": "tool_result", "tool_use_id": "t", "content": "x"}
    for content in ([result, use], [use, result]):
        for stream in (False, True):
            assert post(stream=stream, tools=[ECHO, FILE], messages=[{"role": "user", "content": content}]).status_code == 200
