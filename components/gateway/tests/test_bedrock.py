import asyncio
import json
import logging
import threading

import httpx
import pytest

import bedrock
import gateway
from lab_invoke import GATEWAY, ProofClient
from lab_fixtures import Client, Stream, events, routes, tool_events
from test_gateway import dpop_headers, setup_gateway_dpop


def payload(**overrides):
    return {"model": "lab-claude-text", "max_tokens": 32,
            "messages": [{"role": "user", "content": "prompt-canary"}], **overrides}


def test_mapping():
    alias, args, streamed = bedrock.prepare(json.dumps(payload(
        system=[{"type": "text", "text": "synthetic"}], temperature=0.5,
        stop_sequences=["stop"], stream=True)).encode(), routes())
    assert alias == "lab-claude-text" and streamed
    assert args == {"modelId": "synthetic.claude",
                    "messages": [{"role": "user", "content": [{"text": "prompt-canary"}]}],
                    "system": [{"text": "synthetic"}],
                    "inferenceConfig": {"maxTokens": 32, "temperature": 0.5, "stopSequences": ["stop"]},
                    "additionalModelResponseFieldPaths": ["/stop_sequence"]}
    assert "additionalModelResponseFieldPaths" not in bedrock.prepare(
        json.dumps(payload()).encode(), routes())[1]


def stream_stop(stop, requested):
    chunks = b"".join(bedrock.stream_events(events()[:-2] + [{"messageStop": stop}, events()[-1]],
                                            "alias", "id", requested))
    return json.loads(chunks.split(b"event: message_delta\ndata: ")[1].split(b"\n")[0])["delta"]


# Live Bedrock names the matched sequence in an ordinary reply. In a streamed one its
# last event holds only the stop reason (seen 2026-12-03, Claude Haiku 4.5), which is
# the None row: with one sequence asked for, the adapter names it itself.
@pytest.mark.parametrize(("extra", "requested", "expected"), [
    ({"stop_sequence": "stop"}, ["stop"], "stop"),
    ({"stop_sequence": "b"}, ["a", "b"], "b"),
    (None, ["stop"], "stop"), ({}, ["stop"], "stop"),
    (None, ["a", "b"], None), ({}, ["a", "b"], None),
    (None, ["a", "b", "c"], None), (None, ["a", "b", "c", "d"], None),
    # The same sequence twice counts as several: never a guess.
    (None, ["a", "a"], None), ({"stop_sequence": "a"}, ["a", "a"], "a"),
    ({"stop_sequence": "unrequested"}, ["stop"], None),
    ({"stop_sequence": ["stop"]}, ["stop"], None),
    ({"stop_sequence": "unrequested"}, ["a", "b"], None),
    (None, [], None), (None, (), None),
])
def test_matched_stop_sequence(extra, requested, expected):
    stop = {"stopReason": "stop_sequence"}
    if extra is not None:
        stop["additionalModelResponseFields"] = extra
    assert stream_stop(stop, requested) == {"stop_reason": "stop_sequence", "stop_sequence": expected}
    assert bedrock.matched_stop("stop_sequence", extra, requested) == expected
    for other in ("end_turn", "max_tokens"):
        assert bedrock.matched_stop(other, extra, requested) is None
        assert stream_stop({**stop, "stopReason": other}, requested) == {"stop_reason": other, "stop_sequence": None}


@pytest.mark.parametrize("streamed", [False, True])
def test_server_disabled_thinking_reaches_sdk(streamed):
    config = routes()
    config["lab-claude-text"]["additional_model_request_fields"] = {"thinking": {"type": "disabled"}}
    sdk = Client()

    async def check():
        async with httpx.AsyncClient(transport=bedrock.BedrockTransport(config, lambda _: sdk)) as client:
            response = await client.post("http://fixture", json=payload(stream=streamed))
            assert response.status_code == 200
        while not sdk.closed:
            await asyncio.sleep(0.001)
    asyncio.run(check())
    assert len(sdk.calls) == 1
    assert sdk.calls[0]["additionalModelRequestFields"] == {"thinking": {"type": "disabled"}}


@pytest.mark.parametrize("value", [None, {}, {"thinking": {"type": "adaptive"}},
    {"thinking": {"type": "disabled", "budget_tokens": 1024}},
    {"thinking": {"type": "disabled"}, "other": True}])
def test_rejects_unsupported_provider_route_fields(value):
    config = routes()
    config["lab-claude-text"]["additional_model_request_fields"] = value
    with pytest.raises(ValueError):
        bedrock.BedrockTransport(config, lambda _: pytest.fail("SDK must not be constructed"))


@pytest.mark.parametrize("field", ["additional_model_request_fields", "additionalModelRequestFields"])
def test_client_cannot_supply_provider_fields(field):
    config = routes()
    config["lab-claude-text"]["additional_model_request_fields"] = {"thinking": {"type": "disabled"}}
    with pytest.raises(bedrock.AdapterError) as error:
        bedrock.prepare(json.dumps(payload(**{field: {"thinking": {"type": "adaptive"}}})).encode(), config)
    assert error.value.status == 400


@pytest.mark.parametrize("override", [
    {"model": "arn:aws:bedrock:other"}, {"model": ["bad"]}, {"max_tokens": 129},
    {"max_tokens": True}, {"tools": [{"name": "unsupported"}]}, {"thinking": {}}, {"endpoint_url": "https://else"},
    {"messages": [{"role": "system", "content": "unsupported"}]},
    {"messages": [{"role": "user", "content": [{"type": "image", "data": "bad"}]}]},
    {"temperature": float("nan")}, {"temperature": 0.5, "top_p": 0.5},
    {"stop_sequences": [""]},
])
def test_rejects_before_sdk(override):
    called = []
    adapter = bedrock.BedrockTransport(routes(), lambda region: called.append(region))

    async def check_raw():
        async with httpx.AsyncClient(transport=adapter) as client:
            reply = await client.post("http://fixture", content=json.dumps(payload(**override)))
            assert reply.status_code == 400
    asyncio.run(check_raw())
    assert not called


def test_json_and_incremental_sse(caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    clients = []

    def factory(region):
        assert region == "us-east-1"
        client = Client()
        clients.append(client)
        return client

    async def check():
        async with httpx.AsyncClient(transport=bedrock.BedrockTransport(routes(), factory)) as client:
            response = await client.post("http://fixture", json=payload(),
                                         headers={"x-gateway-request-id": "a" * 32})
            assert response.status_code == 200
            assert response.json()["model"] == "lab-claude-text"
            assert response.json()["usage"] == {"input_tokens": 10, "output_tokens": 8}
            # Capacity remains occupied until cleanup, so wait for worker completion.
            while not clients[0].closed:
                await asyncio.sleep(0.001)
            async with client.stream("POST", "http://fixture", json=payload(stream=True)) as response:
                lines = [line async for line in response.aiter_lines() if line.startswith("data: ")]
                decoded = [json.loads(line[6:]) for line in lines]
                assert decoded[0]["message"]["model"] == "lab-claude-text"
                assert decoded[-1]["type"] == "message_stop"
                assert decoded[-2]["usage"] == {"input_tokens": 10, "output_tokens": 8}
                assert [item["delta"]["text"] for item in decoded if item["type"] == "content_block_delta"] == ["MOCK", "_OK"]
            while not clients[-1].closed:
                await asyncio.sleep(0.001)
    asyncio.run(check())
    assert "aws_request_id=synthetic-aws-id" in caplog.text
    assert "prompt-canary" not in caplog.text
    assert all(len(c.calls) == 1 and c.closed for c in clients)
    assert clients[-1].events.closed


class LiveShapedClient(Client):
    """Replies as live Bedrock did on 2026-12-03: the name in an ordinary reply only."""

    def __init__(self):
        super().__init__(events()[:-2] + [{"messageStop": {"stopReason": "stop_sequence"}}, events()[-1]])

    def converse(self, **args):
        return {**super().converse(**args), "stopReason": "stop_sequence",
                "additionalModelResponseFields": {"stop_sequence": args["inferenceConfig"]["stopSequences"][-1]}}


class UnnamingClient(LiveShapedClient):
    """An ordinary reply that leaves the name out too. Not seen live; the same rule applies."""

    def converse(self, **args):
        reply = super().converse(**args)
        del reply["additionalModelResponseFields"]
        return reply


@pytest.mark.parametrize(("kind", "asked", "plain", "streamed"), [
    (LiveShapedClient, ["5"], "5", "5"), (LiveShapedClient, ["4", "5"], "5", None),
    (UnnamingClient, ["5"], "5", "5"), (UnnamingClient, ["4", "5"], None, None),
])
def test_the_whole_adapter_names_the_matched_stop_sequence(kind, asked, plain, streamed):
    clients = []

    def factory(region):
        clients.append(kind())
        return clients[-1]

    async def check():
        async with httpx.AsyncClient(transport=bedrock.BedrockTransport(routes(), factory)) as client:
            response = await client.post("http://fixture", json=payload(stop_sequences=asked))
            assert (response.json()["stop_reason"], response.json()["stop_sequence"]) == ("stop_sequence", plain)
            while not clients[0].closed:
                await asyncio.sleep(0.001)
            async with client.stream("POST", "http://fixture",
                                     json=payload(stop_sequences=asked, stream=True)) as response:
                deltas = [json.loads(line[6:]) for line in [line async for line in response.aiter_lines()]
                          if line.startswith("data: ") and '"message_delta"' in line]
            assert [item["delta"] for item in deltas] == [{"stop_reason": "stop_sequence", "stop_sequence": streamed}]
            while not clients[-1].closed:
                await asyncio.sleep(0.001)
    asyncio.run(check())


@pytest.mark.parametrize("bad_events", [
    events()[:-1], events()[:-2], [{"messageStart": {"role": "user"}}],
    events()[:2] + [{"contentBlockDelta": {"contentBlockIndex": 2, "delta": {"text": "wrong"}}}],
    events()[:-2] + [{"messageStop": {"stopReason": "tool_use"}}],
    events()[:2] + [{"internalServerException": {"message": "provider-secret-canary"}}],
])
def test_invalid_stream_has_no_success_terminal(bad_events):
    emitted = []
    with pytest.raises(bedrock.AdapterError):
        for chunk in bedrock.stream_events(bad_events, "alias", "id"):
            emitted.append(chunk)
    assert b"event: message_stop" not in b"".join(emitted)


class SDKFailure(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code, "Message": "secret-canary"}}


def test_sdk_error_audit_excludes_untrusted_details(caplog):
    caplog.set_level(logging.WARNING, logger="uvicorn.error")
    assert bedrock.sdk_error(SDKFailure("ValidationException")).status == 502
    assert "code=ValidationException" in caplog.text
    assert "secret-canary" not in caplog.text
    caplog.clear()
    bedrock.sdk_error(SDKFailure("untrusted-code-canary"))
    assert "code=Unclassified" in caplog.text
    assert "untrusted-code-canary" not in caplog.text
    caplog.clear()
    bedrock.sdk_error(SDKFailure("ModelNotReadyException"))
    assert "code=ModelNotReadyException" in caplog.text


@pytest.mark.parametrize("code,status", [
    ("ThrottlingException", 429), ("ModelNotReadyException", 429), ("AccessDeniedException", 503),
    ("ResourceNotFoundException", 503), ("ModelTimeoutException", 504),
    ("UnknownException", 502),
])
def test_errors_and_single_attempt(code, status):
    sdk = Client(failure=SDKFailure(code))

    async def check():
        async with httpx.AsyncClient(transport=bedrock.BedrockTransport(routes(), lambda _: sdk)) as client:
            response = await client.post("http://fixture", json=payload())
            assert response.status_code == status
            assert "secret-canary" not in response.text
        while not sdk.closed:
            await asyncio.sleep(0.001)
    asyncio.run(check())
    assert len(sdk.calls) == 1 and sdk.closed


@pytest.mark.parametrize("stream", [False, True])
def test_model_not_ready_from_the_library_is_answered_429(stream, caplog):
    """The AWS library reads a 429 reply itself; the reply is a stand-in for the network."""
    caplog.set_level(logging.WARNING, logger="uvicorn.error")
    import io

    import boto3
    from botocore.awsrequest import AWSResponse
    from botocore.config import Config

    class Raw(io.BytesIO):
        def stream(self, *args, **kwargs):
            yield self.read()

    sends = []

    def reply(request, **kwargs):
        sends.append(request.url)
        return AWSResponse(request.url, 429, {"x-amzn-ErrorType": "ModelNotReadyException",
                                              "content-type": "application/json"},
                           Raw(b'{"message": "secret-canary"}'))

    # The retry setting is workload_client's: with the library's default it would send three times.
    sdk = boto3.client("bedrock-runtime", region_name="us-east-1", aws_access_key_id="test",
                       aws_secret_access_key="test",
                       config=Config(retries={"total_max_attempts": 1, "mode": "standard"}))
    sdk.meta.events.register("before-send.bedrock-runtime.*", reply)

    async def check():
        async with httpx.AsyncClient(transport=bedrock.BedrockTransport(routes(), lambda _: sdk)) as client:
            response = await client.post("http://fixture", json=payload(stream=stream))
            assert response.status_code == 429
            assert "secret-canary" not in response.text
    asyncio.run(check())
    assert len(sends) == 1 and sends[0].endswith("/converse-stream" if stream else "/converse")
    # The library raises a class named after the error, made from ClientError.
    assert "bedrock event=sdk_error category=ClientError code=ModelNotReadyException" in caplog.text


def test_cancel_keeps_capacity_until_worker_finishes():
    release = threading.Event()
    entered = threading.Event()
    sdk = Client()

    def stalled(**kwargs):
        entered.set()
        release.wait(timeout=5)
        return {"stream": sdk.events}

    sdk.converse_stream = stalled
    adapter = bedrock.BedrockTransport(routes(), lambda _: sdk)

    async def check():
        async with httpx.AsyncClient(transport=adapter) as client:
            task = asyncio.create_task(client.post("http://fixture", json=payload(stream=True)))
            try:
                async with asyncio.timeout(2):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert (await client.post("http://fixture", json=payload())).status_code == 429
            finally:
                release.set()
            async with asyncio.timeout(2):
                while adapter.capacity.locked():
                    await asyncio.sleep(0.001)
            assert sdk.closed and sdk.events.closed
    asyncio.run(check())


def test_gateway_authentication_before_bedrock(lab, tmp_path):
    setup_gateway_dpop(lab, tmp_path)
    sdk = Client()
    app = gateway.create_app(
        __import__("certifi").where(), "", dpop_nonce_key=tmp_path / "nonce.key",
        dpop_replay_dir=tmp_path, trust_transport=httpx.MockTransport(lab.trust),
        bedrock_routes=routes(), bedrock_client_factory=lambda _: sdk,
    )
    signer = ProofClient()
    token = lab.token(cnf={"jkt": signer.jkt})

    async def check():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="https://127.0.0.1:8082") as client:
                denied = await client.post("/v1/messages", json=payload())
                assert denied.status_code == 401 and not sdk.calls
                challenge = await client.post("/v1/messages", json=payload(),
                                               headers=dpop_headers(token, signer.sign(GATEWAY, token)))
                signer.remember_nonce(GATEWAY, challenge)
                rejected = await client.post("/v1/messages", json=payload(model="unknown"),
                                              headers=dpop_headers(token, signer.sign(GATEWAY, token)))
                assert rejected.status_code == 400 and not sdk.calls
                valid = await client.post("/v1/messages", json=payload(),
                                           headers=dpop_headers(token, signer.sign(GATEWAY, token)))
                assert valid.status_code == 200 and valid.json()["model"] == "lab-claude-text"
                streamed = await client.post("/v1/messages", json=payload(stream=True),
                                              headers=dpop_headers(token, signer.sign(GATEWAY, token)))
                assert streamed.status_code == 200
                assert "event: message_stop" in streamed.text
    asyncio.run(check())
    assert len(sdk.calls) == 2


def test_real_sdk_stubber_contract_and_no_network():
    boto3 = pytest.importorskip("boto3")
    from botocore.config import Config
    from botocore.stub import Stubber

    sdk = boto3.client("bedrock-runtime", region_name="us-east-1",
                       aws_access_key_id="synthetic-offline",
                       aws_secret_access_key="synthetic-offline",
                       config=Config(retries={"total_max_attempts": 1}))
    _, args, _ = bedrock.prepare(json.dumps(payload()).encode(), routes())
    with Stubber(sdk) as stub:
        stub.add_response("converse", {
            "output": {"message": {"role": "assistant", "content": [{"text": "synthetic"}]}},
            "stopReason": "end_turn", "usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2},
            "metrics": {"latencyMs": 1},
        }, args)

        async def check():
            adapter = bedrock.BedrockTransport(routes(), lambda _: sdk)
            async with httpx.AsyncClient(transport=adapter) as client:
                response = await client.post("http://fixture", json=payload())
                assert response.status_code == 200
                assert response.json()["content"][0]["text"] == "synthetic"
                async with asyncio.timeout(2):
                    while adapter.capacity.locked():
                        await asyncio.sleep(0.001)
        asyncio.run(check())
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("error_name,status", [
    ("NoCredentialsError", 503), ("PartialCredentialsError", 503),
    ("ReadTimeoutError", 504), ("ConnectTimeoutError", 504),
])
def test_dependency_error_types(error_name, status):
    error = type(error_name, (Exception,), {})()
    assert bedrock.sdk_error(error).status == status


def test_slow_consumer_bounds_provider_reads():
    read = []
    sdk = Client()

    def many_events():
        yield {"messageStart": {"role": "assistant"}}
        for index in range(100):
            read.append(index)
            yield {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "x"}}}
        yield {"contentBlockStop": {"contentBlockIndex": 0}}
        yield {"messageStop": {"stopReason": "end_turn"}}
        yield {"metadata": {"usage": {"inputTokens": 1, "outputTokens": 100}}}

    sdk.events = Stream(many_events())
    adapter = bedrock.BedrockTransport(routes(), lambda _: sdk)

    async def check():
        async with httpx.AsyncClient(transport=adapter) as client:
            async with client.stream("POST", "http://fixture", json=payload(stream=True)) as response:
                assert response.status_code == 200
                await asyncio.sleep(0.05)
                assert len(read) <= 3
            async with asyncio.timeout(2):
                while adapter.capacity.locked():
                    await asyncio.sleep(0.001)
        assert sdk.events.closed
    asyncio.run(check())


def test_workload_factory_selects_only_instance_role_and_disables_retries(monkeypatch):
    boto3 = pytest.importorskip("boto3")
    captured = {}

    class Session:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def client(self, service, config):
            captured["service"], captured["config"] = service, config
            return "fixture-client"

    monkeypatch.setattr(boto3, "Session", Session)
    assert bedrock.workload_client("us-east-1") == "fixture-client"
    providers = captured["botocore_session"].get_component("credential_provider").providers
    assert [provider.METHOD for provider in providers] == ["iam-role"]
    assert captured["config"].retries["total_max_attempts"] == 1
    assert captured["config"].proxies == {}
    assert captured["config"].read_timeout == 15
    assert captured["config"].ignore_configured_endpoint_urls is True


def test_route_may_allow_up_to_ten_thousand_output_tokens():
    configured = routes()
    configured["lab-claude-text"]["max_output_tokens"] = 10_000
    assert bedrock.validate_routes(configured) == configured
    assert bedrock.prepare(json.dumps(payload(max_tokens=10_000)).encode(), configured)
    with pytest.raises(bedrock.AdapterError):
        bedrock.prepare(json.dumps(payload(max_tokens=10_001)).encode(), configured)


@pytest.mark.parametrize("route_change", [
    {"max_output_tokens": 10_001}, {"max_output_tokens": 0}, {"capabilities": ["text_input"]},
    {"model_id": "<unselected>"}, {"resource_arns": ["arn:aws:bedrock:*"]},
    {"allowed_parameters": ["unknown"]},
])
def test_bad_routes_fail_configuration(route_change):
    configured = routes()
    configured["lab-claude-text"].update(route_change)
    with pytest.raises(ValueError):
        bedrock.BedrockTransport(configured, lambda _: pytest.fail("Configuration contacted AWS"))


def test_large_and_nontext_responses_rejected():
    for response in (
        {"role": "assistant", "content": [{"toolUse": {}}]},
        {"role": "assistant", "content": [{"text": "x" * (bedrock.LIMIT + 1)}]},
    ):
        sdk = Client()
        standard = sdk.converse

        def converse(**args):
            result = standard(**args)
            result["output"]["message"] = response
            return result

        sdk.converse = converse

        async def check():
            async with httpx.AsyncClient(transport=bedrock.BedrockTransport(routes(), lambda _: sdk)) as client:
                reply = await client.post("http://fixture", json=payload())
                assert reply.status_code == 502
        asyncio.run(check())


def test_inert_cli_fields_and_metadata_are_removed_from_sdk_request():
    data = payload(tools=[], thinking={"type": "disabled"},
                   context_management={"edits": []}, output_config={},
                   metadata={"user_id": "synthetic-user-canary"})
    _, args, _ = bedrock.prepare(json.dumps(data).encode(), routes())
    assert set(args) == {"modelId", "messages", "inferenceConfig"}
    assert "synthetic-user-canary" not in json.dumps(args)


@pytest.mark.parametrize("field,value", [
    ("tools", None), ("tools", [{"name": "unsupported"}]),
    ("thinking", {"type": "enabled", "budget_tokens": 1024}),
    ("thinking", {"type": "adaptive"}), ("context_management", {"edits": [{}]}),
    ("output_config", {"effort": "low"}), ("output_config", {"format": {"type": "json_schema"}}),
    ("metadata", {"other": "unapproved"}), ("metadata", {"user_id": "x" * 4097}),
    ("metadata", {"user_id": 123}),
])
def test_active_or_malformed_cli_fields_remain_rejected(field, value):
    with pytest.raises(bedrock.AdapterError) as rejected:
        bedrock.prepare(json.dumps(payload(**{field: value})).encode(), routes())
    assert rejected.value.status == 400


def test_bedrock_backend_is_refused_in_bearer_mode():
    with pytest.raises(ValueError, match="Bedrock profile requires DPoP"):
        gateway.create_app(__import__("certifi").where(), "", allow_bearer=True, bedrock_routes=routes(),
                           bedrock_client_factory=lambda _: pytest.fail("SDK must not be constructed"))


# Tool use ------------------------------------------------------------------------
# What Claude Code sent in MCP mode with the text-only settings, captured on 2026-12-07,
# with its long texts shortened.

ECHO = {"name": "mcp__lab__lab_echo", "description": "Echo the text back.",
        "input_schema": {"type": "object", "properties": {"text": {"title": "Text", "type": "string"}},
                         "required": ["text"], "title": "lab_echoArguments"}}
DEFERRED = {"name": "DeferredToolPlaceholder", "description": "A placeholder.",
            "input_schema": {"type": "object", "properties": {}}, "defer_loading": True}
CALL = {"type": "tool_use", "id": "toolu_mock_70b7d3a52774", "name": "mcp__lab__lab_echo",
        "input": {"text": "MOCK_TOOL_CALL"}}
RESULT = {"tool_use_id": "toolu_mock_70b7d3a52774", "type": "tool_result",
          "content": '{"result":"MOCK_TOOL_CALL"}'}
AFTER_THE_TOOL = [{"role": "user", "content": "prompt-canary"},
                  {"role": "assistant", "content": [CALL]},
                  {"role": "user", "content": [RESULT]}]
SENT_TOOLS = {"tools": [{"toolSpec": {"name": ECHO["name"], "description": ECHO["description"],
                                      "inputSchema": {"json": ECHO["input_schema"]}}}]}


def prepared(**overrides):
    return bedrock.prepare(json.dumps(payload(**overrides)).encode(), routes(tool_use=True))[1]


def refused(tool_use=True, **overrides):
    try:
        bedrock.prepare(json.dumps(payload(**overrides)).encode(), routes(tool_use=tool_use))
    except bedrock.AdapterError as error:
        assert error.status == 400
        return True
    return False


def test_a_route_may_ask_for_tool_use_and_nothing_else_new():
    assert "tool_use" in bedrock.validate_routes(routes(tool_use=True))["lab-claude-text"]["capabilities"]
    for extra in (["tool_use", "tool_use"], ["images"], ["tool_use", "images"]):
        config = routes()
        config["lab-claude-text"]["capabilities"] += extra
        with pytest.raises(ValueError):
            bedrock.validate_routes(config)


@pytest.mark.parametrize("override", [
    {"tools": [ECHO]}, {"tools": [DEFERRED]}, {"tools": [ECHO], "messages": AFTER_THE_TOOL},
    {"messages": AFTER_THE_TOOL}, {"tool_choice": {"type": "auto"}},
    {"messages": [{"role": "assistant", "content": [CALL]}]},
    {"messages": [{"role": "user", "content": [RESULT]}]},
])
def test_a_route_without_tool_use_refuses_every_tool_field(override):
    assert refused(tool_use=False, **override)


def test_the_first_request_from_claude_code_is_sent_without_the_deferred_tool():
    args = prepared(tools=[DEFERRED, ECHO], stream=True)
    assert args["toolConfig"] == SENT_TOOLS
    assert args["messages"] == [{"role": "user", "content": [{"text": "prompt-canary"}]}]
    assert prepared(tools=[ECHO], tool_choice={"type": "auto"})["toolConfig"] == SENT_TOOLS
    without = dict(ECHO)
    del without["description"]
    assert prepared(tools=[without])["toolConfig"]["tools"] == [
        {"toolSpec": {"name": ECHO["name"], "inputSchema": {"json": ECHO["input_schema"]}}}]


def test_a_request_whose_tools_are_all_deferred_or_absent_is_a_text_request():
    for tools in ([DEFERRED], []):
        assert "toolConfig" not in prepared(tools=tools)
    assert "toolConfig" not in prepared()


def test_the_request_that_carries_the_tools_result_is_translated():
    args = prepared(tools=[DEFERRED, ECHO], messages=AFTER_THE_TOOL)
    assert args["messages"][1:] == [
        {"role": "assistant", "content": [{"toolUse": {
            "toolUseId": CALL["id"], "name": CALL["name"], "input": CALL["input"]}}]},
        {"role": "user", "content": [{"toolResult": {
            "toolUseId": CALL["id"], "content": [{"text": RESULT["content"]}], "status": "success"}}]}]
    mixed = prepared(tools=[ECHO], messages=[
        AFTER_THE_TOOL[0],
        {"role": "assistant", "content": [{"type": "text", "text": "Calling."}, CALL]},
        {"role": "user", "content": [
            {**RESULT, "content": [{"type": "text", "text": "failed"}], "is_error": True},
            {"type": "text", "text": "Go on."}]}])
    assert mixed["messages"][1]["content"][0] == {"text": "Calling."}
    assert mixed["messages"][2]["content"] == [
        {"toolResult": {"toolUseId": CALL["id"], "content": [{"text": "failed"}], "status": "error"}},
        {"text": "Go on."}]
    assert prepared(tools=[ECHO], messages=[AFTER_THE_TOOL[0], AFTER_THE_TOOL[1], {"role": "user", "content": [
        {**RESULT, "is_error": False}]}])["messages"][2]["content"][0]["toolResult"]["status"] == "success"


def tool(**changes):
    return [{**ECHO, **changes}]


@pytest.mark.parametrize("override", [
    {"tools": {}}, {"tools": [ECHO["name"]]}, {"tools": None},
    {"tools": [{**ECHO, "name": f"tool_{n}"} for n in range(17)]},
    {"tools": [{"name": "t"}]}, {"tools": [{"input_schema": {"type": "object"}}]},
    {"tools": tool(type="web_search_20250305")}, {"tools": tool(cache_control={"type": "ephemeral"})},
    {"tools": tool(name="")}, {"tools": tool(name="n" * 65)}, {"tools": tool(name="has space")},
    {"tools": tool(name="dot.ted")}, {"tools": tool(name=7)}, {"tools": tool(name="ok\n")},
    {"tools": [ECHO, ECHO]}, {"tools": [ECHO, {**DEFERRED, "name": ECHO["name"]}]},
    # The limit of 16 counts every entry, deferred ones too.
    {"tools": [ECHO] + [{**DEFERRED, "name": f"deferred_{n}"} for n in range(16)]},
    {"tools": tool(description="")}, {"tools": tool(description=None)},
    {"tools": tool(input_schema=[])}, {"tools": tool(input_schema={})},
    {"tools": tool(input_schema={"type": "string"})},
    {"tools": tool(defer_loading=1)}, {"tools": tool(defer_loading=None)},
    {"tools": [ECHO], "tool_choice": {"type": "any"}},
    {"tools": [ECHO], "tool_choice": {"type": "tool", "name": ECHO["name"]}},
    {"tools": [ECHO], "tool_choice": {"type": "auto", "disable_parallel_tool_use": True}},
    {"tools": [ECHO], "tool_choice": None}, {"tools": [ECHO], "tool_choice": "auto"},
])
def test_a_tool_list_or_choice_of_the_wrong_form_is_refused(override):
    assert refused(**override)
    assert not refused(tools=[ECHO])


def after(call=CALL, result=RESULT, tools=(ECHO,)):
    return {"tools": list(tools), "messages": [AFTER_THE_TOOL[0], {"role": "assistant", "content": [call]},
                                               {"role": "user", "content": [result]}]}


@pytest.mark.parametrize("override", [
    # A tool block needs a tool that is sent on, and a call must name one.
    after(tools=()), after(tools=(DEFERRED,)), after(call={**CALL, "name": "DeferredToolPlaceholder"},
                                                     tools=(ECHO, DEFERRED)),
    after(call={**CALL, "name": "other"}), after(call={**CALL, "name": ["mcp__lab__lab_echo"]}),
    after(call={**CALL, "id": ""}), after(call={**CALL, "id": "i" * 65}), after(call={**CALL, "id": "a b"}),
    after(call={**CALL, "id": 5}), after(call={**CALL, "input": []}), after(call={**CALL, "input": "{}"}),
    after(call={**CALL, "cache_control": {"type": "ephemeral"}}),
    after(call={k: v for k, v in CALL.items() if k != "input"}),
    after(result={**RESULT, "tool_use_id": ""}), after(result={**RESULT, "tool_use_id": "a/b"}),
    after(result={**RESULT, "tool_use_id": None}),
    after(result={**RESULT, "content": ""}), after(result={**RESULT, "content": []}),
    after(result={**RESULT, "content": [{"type": "image", "source": {}}]}),
    after(result={**RESULT, "content": None}), after(result={k: v for k, v in RESULT.items() if k != "content"}),
    after(result={**RESULT, "is_error": "true"}), after(result={**RESULT, "is_error": 1}),
    after(result={**RESULT, "is_error": None}), after(result={**RESULT, "extra": 1}),
    # A call belongs in an assistant message and a result in a user message.
    {"tools": [ECHO], "messages": [{"role": "user", "content": [CALL]}]},
    {"tools": [ECHO], "messages": [{"role": "assistant", "content": [RESULT]}]},
    {"tools": [ECHO], "messages": [{"role": "user", "content": []}]},
    {"tools": [ECHO], "messages": [{"role": "user", "content": [{"type": "image"}]}]},
    {"tools": [ECHO], "messages": [{"role": "user", "content": ["text"]}]},
])
def test_a_tool_block_of_the_wrong_form_or_in_the_wrong_place_is_refused(override):
    assert refused(**override)
    assert not refused(**after())


def post(sdk, config=None, **overrides):
    async def call():
        transport = bedrock.BedrockTransport(config or routes(tool_use=True), lambda _: sdk)
        async with httpx.AsyncClient(transport=transport) as client:
            try:
                response = await client.post("http://fixture", json=payload(**overrides))
            except httpx.RemoteProtocolError:
                response = None
        while sdk.calls and not sdk.closed:
            await asyncio.sleep(0.001)
        return response
    return asyncio.run(call())


def test_a_refused_tool_request_never_reaches_bedrock():
    for config, override in ((routes(), {"tools": [ECHO]}), (routes(), {"messages": AFTER_THE_TOOL}),
                             (None, {"tools": tool(type="custom")}), (None, after(tools=()))):
        sdk = Client()
        assert post(sdk, config, **override).status_code == 400 and not sdk.calls


BEDROCK_CALL = {"toolUse": {"toolUseId": "tooluse_synthetic-1", "name": ECHO["name"],
                            "input": {"text": "MOCK_TOOL_CALL"}}}
EXPECTED_CALL = {"type": "tool_use", "id": "tooluse_synthetic-1", "name": ECHO["name"],
                 "input": {"text": "MOCK_TOOL_CALL"}}


def test_an_ordinary_reply_with_a_tool_call_comes_out_in_the_anthropic_form():
    sdk = Client(content=[{"text": "Calling."}, BEDROCK_CALL], stop="tool_use")
    response = post(sdk, tools=[DEFERRED, ECHO])
    assert response.status_code == 200
    body = response.json()
    assert body["content"] == [{"type": "text", "text": "Calling."}, EXPECTED_CALL]
    assert body["stop_reason"] == "tool_use"
    assert sdk.calls[0]["toolConfig"] == SENT_TOOLS


@pytest.mark.parametrize("mark", [{}, {"type": "tool_use"}])
def test_a_tool_call_is_taken_with_and_without_bedrocks_type_mark(mark):
    sdk = Client(content=call_with(**mark), stop="tool_use")
    assert post(sdk, tools=[ECHO]).json()["content"] == [EXPECTED_CALL]
    seen = sse_events(b"".join(bedrock.stream_events(changed(3, **start(**mark)), "alias", "id",
                                                     names={ECHO["name"]})))
    assert seen[4]["content_block"] == {**EXPECTED_CALL, "input": {}}


def sse_events(raw):
    return [json.loads(line[6:]) for line in raw.decode().split("\n") if line.startswith("data: ")]


@pytest.mark.parametrize(("pieces", "whole"), [
    (('{"text": "MOCK', '_TOOL_CALL"}'), '{"text": "MOCK_TOOL_CALL"}'),
    (('{"text": "MOCK_TOOL_CALL"}',), '{"text": "MOCK_TOOL_CALL"}'),
    (("", "{", "}", ""), "{}"), ((), "{}"), (("",), "{}"),
])
def test_a_streamed_tool_call_comes_out_whole_in_the_anthropic_form(pieces, whole):
    sdk = Client(tool_events(pieces=pieces))
    response = post(sdk, tools=[ECHO], stream=True)
    assert response.status_code == 200
    seen = sse_events(response.content)
    assert [event["type"] for event in seen] == [
        "message_start", "content_block_start", "content_block_delta", "content_block_stop",
        "content_block_start", "content_block_delta", "content_block_stop", "message_delta", "message_stop"]
    assert seen[4] == {"type": "content_block_start", "index": 1,
                       "content_block": {**EXPECTED_CALL, "input": {}}}
    assert seen[5] == {"type": "content_block_delta", "index": 1,
                       "delta": {"type": "input_json_delta", "partial_json": whole}}
    assert seen[7]["delta"] == {"stop_reason": "tool_use", "stop_sequence": None}


def test_a_streamed_reply_may_call_a_tool_first_and_two_tools():
    events_ = tool_events()
    second = [{"contentBlockStart": {"contentBlockIndex": 2, "start": {"toolUse": {
                   "toolUseId": "tooluse_synthetic-2", "name": ECHO["name"]}}}},
              {"contentBlockStop": {"contentBlockIndex": 2}}]
    seen = sse_events(b"".join(bedrock.stream_events(events_[:7] + second + events_[7:], "alias", "id",
                                                     names={ECHO["name"]})))
    assert [e["content_block"]["id"] for e in seen if e["type"] == "content_block_start"
            and e["content_block"]["type"] == "tool_use"] == ["tooluse_synthetic-1", "tooluse_synthetic-2"]
    first = [events_[0], {**events_[3], "contentBlockStart": {**events_[3]["contentBlockStart"],
                                                               "contentBlockIndex": 0}},
             {"contentBlockStop": {"contentBlockIndex": 0}}, *events_[7:]]
    assert sse_events(b"".join(bedrock.stream_events(first, "alias", "id", names={ECHO["name"]})))[1][
        "content_block"]["type"] == "tool_use"


def call_with(**changes):
    return [{"toolUse": {**BEDROCK_CALL["toolUse"], **changes}}]


@pytest.mark.parametrize(("content", "stop", "tools"), [
    ([BEDROCK_CALL], "tool_use", []),                       # a call when no tool was sent
    ([BEDROCK_CALL], "tool_use", [DEFERRED]),
    (call_with(name="DeferredToolPlaceholder"), "tool_use", [ECHO, DEFERRED]),
    (call_with(name="other"), "tool_use", [ECHO]), (call_with(name=[ECHO["name"]]), "tool_use", [ECHO]),
    (call_with(toolUseId=""), "tool_use", [ECHO]), (call_with(toolUseId="a b"), "tool_use", [ECHO]),
    (call_with(toolUseId=7), "tool_use", [ECHO]), (call_with(toolUseId="i" * 65), "tool_use", [ECHO]),
    (call_with(input="{}"), "tool_use", [ECHO]), (call_with(input=[]), "tool_use", [ECHO]),
    (call_with(input=None), "tool_use", [ECHO]), (call_with(input={"n": float("nan")}), "tool_use", [ECHO]),
    (call_with(type="server_tool_use"), "tool_use", [ECHO]), (call_with(type=None), "tool_use", [ECHO]),
    (call_with(type="text"), "tool_use", [ECHO]), (call_with(extra=1), "tool_use", [ECHO]),
    (call_with(type="TOOL_USE"), "tool_use", [ECHO]), (call_with(type="tool_use "), "tool_use", [ECHO]),
    (call_with(type="mcp_tool_use"), "tool_use", [ECHO]), (call_with(type=""), "tool_use", [ECHO]),
    (call_with(type=0), "tool_use", [ECHO]), (call_with(type=False), "tool_use", [ECHO]), (call_with(type=["tool_use"]), "tool_use", [ECHO]),
    ([{"toolUse": {"toolUseId": "tooluse_1", "name": ECHO["name"]}}], "tool_use", [ECHO]),
    ([{"toolUse": None}], "tool_use", [ECHO]),
    ([{"text": "no call"}], "tool_use", [ECHO]),            # the stop reason without a call
    ([{"toolResult": {"toolUseId": "tooluse_1", "content": [{"text": "x"}]}}], "end_turn", [ECHO]),
    ([{"image": {}}], "end_turn", [ECHO]), ([{"text": "a", "toolUse": BEDROCK_CALL["toolUse"]}], "tool_use", [ECHO]),
    ([BEDROCK_CALL], "end_turn", [ECHO]), ([BEDROCK_CALL], "max_tokens", [ECHO]),   # a call, another stop reason
    ([{"text": "Calling."}, BEDROCK_CALL], "stop_sequence", [ECHO]),
    ([BEDROCK_CALL], "malformed_tool_use", [ECHO]), ([{"text": "x"}], "malformed_tool_use", [ECHO]),
    ([{"text": "x"}], "guardrail_intervened", [ECHO]),
])
def test_an_ordinary_reply_with_a_wrong_tool_call_is_refused(content, stop, tools):
    sdk = Client(content=content, stop=stop)
    assert post(sdk, tools=tools).status_code == 502 and len(sdk.calls) == 1


def changed(index, **value):
    events_ = tool_events()
    kind = next(iter(events_[index]))
    events_[index] = {kind: {**events_[index][kind], **value}}
    return events_


def start(**tool_use):
    return {"start": {"toolUse": {"toolUseId": "tooluse_synthetic-1", "name": ECHO["name"], **tool_use}}}


BAD_STREAMS = [
    changed(3, **start(name="other")), changed(3, **start(name=None)), changed(3, **start(toolUseId="a b")),
    changed(3, **start(toolUseId=None)), changed(3, **start(input={})), changed(3, **start(type="server_tool_use")),
    changed(3, **start(type=None)), changed(3, **start(type="text")),
    changed(3, **start(type="TOOL_USE")), changed(3, **start(type="tool_use ")),
    changed(3, **start(type="mcp_tool_use")), changed(3, **start(type="")), changed(3, **start(extra=1)),
    changed(3, start={"toolUse": {"name": ECHO["name"]}}), changed(3, start={"toolUse": None}),
    changed(3, start={"toolResult": {}}), changed(3, start={"image": {}}), changed(3, start=None),
    changed(3, start={**start()["start"], "text": ""}), changed(3, contentBlockIndex=2),
    changed(4, delta={"text": "words"}), changed(4, delta={"toolUse": {"input": 7}}),
    changed(4, delta={"toolUse": {}}), changed(4, delta={"toolUse": {"input": '{"text": "MOCK', "more": 1}}),
    changed(4, delta={"toolUse": {"input": '{"text": "MOCK'}, "text": ""}), changed(4, delta=None),
    changed(4, contentBlockIndex=0), changed(4, contentBlockIndex=2),
    changed(7, stopReason="malformed_tool_use"), changed(7, stopReason="max_tokens"),
    changed(7, stopReason="end_turn"), tool_events(pieces=())[:6] + [{"messageStop": {"stopReason": "max_tokens"}},
                                                                 tool_events()[-1]],
    # A block that starts as something other than text or a tool call, then carries text.
    *([events()[0], {"contentBlockStart": {"contentBlockIndex": 0, "start": kind}}, *events()[1:]]
      for kind in ({"image": {}}, {"toolResult": {}}, {"text": ""})),
    tool_events(pieces=('{"text": "cut off',)), tool_events(pieces=("[]",)), tool_events(pieces=('"text"',)),
    tool_events(pieces=("{} {}",)), tool_events(pieces=('{"a": 1, "a": 2}',)), tool_events(pieces=('{"a": NaN}',)),
    tool_events(pieces=("[" * 100000,)), tool_events(pieces=(" " * (bedrock.LIMIT + 1),)),
    # A tool's input sent to a block that started as text, and a tool block left open.
    [tool_events()[0], tool_events()[4], *tool_events()[5:]],
    tool_events()[:6] + tool_events()[7:],
    # The stop reason without a call.
    events()[:-2] + [{"messageStop": {"stopReason": "tool_use"}}, events()[-1]],
]


@pytest.mark.parametrize("bad", BAD_STREAMS)
def test_a_streamed_reply_with_a_wrong_tool_call_has_no_success_terminal(bad):
    with pytest.raises(bedrock.AdapterError) as caught:
        list(bedrock.stream_events(bad, "alias", "id", names={ECHO["name"]}))
    assert caught.value.status == 502
    sdk = Client(bad)
    response = post(sdk, tools=[ECHO], stream=True)
    assert response is None or b"message_stop" not in response.content


@pytest.mark.parametrize("tools", [[], [DEFERRED]])
def test_a_streamed_tool_call_is_refused_when_no_tool_was_sent(tools):
    sdk = Client(tool_events())
    response = post(sdk, tools=tools, stream=True)
    assert response is None or b"tool_use" not in response.content
    assert list(bedrock.stream_events(tool_events(), "alias", "id", names={ECHO["name"]}))


def test_an_id_may_hold_the_dots_and_colons_bedrock_allows():
    odd = "tooluse_a.b:c"
    args = prepared(**after(call={**CALL, "id": odd}, result={**RESULT, "tool_use_id": odd}))
    assert args["messages"][1]["content"][0]["toolUse"]["toolUseId"] == odd
    sdk = Client(content=call_with(toolUseId=odd), stop="tool_use")
    assert post(sdk, tools=[ECHO]).json()["content"][0]["id"] == odd


def post_text(body):
    sdk = Client()

    async def call():
        async with httpx.AsyncClient(transport=bedrock.BedrockTransport(routes(tool_use=True), lambda _: sdk)) as client:
            return await client.post("http://fixture", content=body, headers={"content-type": "application/json"})
    return asyncio.run(call()).status_code, len(sdk.calls)


def test_a_tool_input_with_a_number_too_large_to_send_is_refused_with_400():
    body = json.dumps(payload(**after(call={**CALL, "input": {"n": "PLACE"}})))
    assert post_text(body.replace('"PLACE"', "1e999")) == (400, 0)
    assert post_text(body.replace('"PLACE"', "1e99")) == (200, 1)


def test_a_tool_input_nested_too_deep_to_write_out_is_refused_with_400():
    body = json.dumps(payload(**after(call={**CALL, "input": {"n": "PLACE"}})))

    def nested(depth):
        return body.replace('"PLACE"', "[" * depth + "]" * depth).encode()

    def readable(depth):
        try:
            return gateway.strict_json(nested(depth))
        except ValueError:
            return None
    # The deepest input the reader takes, found by halving.
    low, high = 1, 400000
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if readable(middle) is not None else (low, middle)
    # Just under it, reading works and writing may not. The reader's own refusal is a
    # ValueError, so an AdapterError here is the refusal to write.
    for depth in range(low, max(low - 300, 0), -1):
        try:
            bedrock.prepare(nested(depth), routes(tool_use=True))
        except ValueError:
            continue
        except bedrock.AdapterError as error:
            assert error.status == 400
            return
        break
    pytest.skip("on this Python nothing that can be read is too deep to write")


def test_kept_pieces_are_limited_by_their_number_as_well_as_their_size(monkeypatch):
    monkeypatch.setattr(bedrock, "LIMIT", 600)
    for pieces in ([""] * 601, ["{"] + [" "] * 300 + ["}"], ['{"a": "' + "a" * 600 + '"}']):
        with pytest.raises(bedrock.AdapterError):
            list(bedrock.stream_events(tool_events(pieces=pieces), "alias", "id", names={ECHO["name"]}))
    assert list(bedrock.stream_events(tool_events(pieces=["{"] + [" "] * 20 + ["}"]), "alias", "id",
                                      names={ECHO["name"]}))


def test_a_caller_who_leaves_during_a_tool_call_stops_the_worker(caplog):
    caplog.set_level(logging.WARNING, logger="uvicorn.error")
    released = threading.Event()

    class Endless(Stream):
        def __iter__(self):
            yield from tool_events()[:4]
            while not released.wait(0.001):
                yield {"contentBlockDelta": {"contentBlockIndex": 1, "delta": {"toolUse": {"input": ""}}}}

    sdk = Client()
    sdk.events = Endless(None)

    async def check():
        transport = bedrock.BedrockTransport(routes(tool_use=True), lambda _: sdk)
        async with httpx.AsyncClient(transport=transport) as client:
            async with client.stream("POST", "http://fixture", json=payload(tools=[ECHO], stream=True)) as response:
                async for chunk in response.aiter_bytes():
                    if b'"tool_use"' in chunk:
                        break
            for _ in range(2000):
                if not transport.capacity.locked():
                    return True
                await asyncio.sleep(0.001)
            return False
    try:
        assert asyncio.run(check()), "the worker kept reading for a caller who had left"
    finally:
        released.set()
    # Cutting the events short for a caller who left is not a reply that was refused.
    assert "reply_refused" not in caplog.text


REQUEST_ID = "0123456789abcdef0123456789abcdef"
MARK = "reply-canary"
# One stand-in reply for each word: (what Bedrock sends, the request's extra fields).
REFUSALS = {
    "event_shape": (Client([events()[0], {"contentBlockStop": {}, "messageStop": {}}]), {"stream": True}),
    "stream_error": (Client(events()[:2] + [{"internalServerException": {"message": MARK}}]), {"stream": True}),
    "throttled": (Client(events()[:2] + [{"throttlingException": {"message": MARK}}]), {"stream": True}),
    "event_order": (Client(events()[:2] + [{"contentBlockDelta": {"contentBlockIndex": 2, "delta": {"text": MARK}}}]),
                    {"stream": True}),
    "role": (Client([{"messageStart": {"role": "user"}}]), {"stream": True}),
    "content": (Client(content=[{"image": {"source": MARK}}]), {}),
    "tool_call": (Client(content=[{"text": MARK}, {"toolUse": {"toolUseId": MARK, "name": MARK, "input": {MARK: MARK}}}],
                         stop="tool_use"), {"tools": [ECHO]}),
    "tool_input": (Client(tool_events(pieces=('["' + MARK + '"]',))), {"tools": [ECHO], "stream": True}),
    "stop_reason": (Client(content=[{"text": MARK}], stop="guardrail_intervened"), {}),
    "usage": (Client(events()[:-1] + [{"metadata": {"usage": {"inputTokens": MARK}}}]), {"stream": True}),
    "too_large": (Client(content=[{"text": MARK * bedrock.LIMIT}]), {}),
    "incomplete": (Client(events()[:-1]), {"stream": True}),
}


def text(value, index=0):
    return {"contentBlockDelta": {"contentBlockIndex": index, "delta": {"text": value}}}


class Raising(Stream):
    """As the AWS library does it: an error event in a stream is raised while reading."""
    def __init__(self, code):
        super().__init__(None)
        self.code = code

    def __iter__(self):
        from botocore.exceptions import EventStreamError
        yield from events()[:2]
        raise EventStreamError({"Error": {"Code": self.code, "Message": MARK}}, "ConverseStream")


def raising(code):
    sdk = Client()
    sdk.events = Raising(code)
    return sdk


def frame(kind, name, payload):
    """One message of a Bedrock stream as it arrives, before the AWS library reads it."""
    import struct
    import zlib
    headers = b"".join(bytes([len(key)]) + key.encode() + b"\x07" + struct.pack(">H", len(value)) + value.encode()
                       for key, value in {":message-type": kind,
                                          ":error-code" if kind == "error" else f":{kind}-type": name,
                                          ":content-type": "application/json"}.items())
    body = json.dumps(payload).encode()
    prelude = struct.pack(">II", 16 + len(headers) + len(body), len(headers))
    message = prelude + struct.pack(">I", zlib.crc32(prelude)) + headers + body
    return message + struct.pack(">I", zlib.crc32(message))


class Wire:
    def __init__(self, data):
        self.data = data

    def stream(self):
        yield self.data

    def close(self):
        pass


def read_by_the_library(*frames):
    """A client whose stream the AWS library itself reads, so its error is the library's own."""
    import botocore.session
    from botocore.eventstream import EventStream
    from botocore.parsers import EventStreamJSONParser
    shape = botocore.session.get_session().get_service_model("bedrock-runtime").operation_model(
        "ConverseStream").output_shape.members["stream"]
    sdk = Client()
    sdk.events = EventStream(Wire(b"".join(frames)), shape, EventStreamJSONParser(), "ConverseStream")
    return sdk


START = frame("event", "messageStart", {"role": "assistant"})


@pytest.mark.parametrize(("name", "status", "word"), [
    ("throttlingException", 429, "throttled"), ("internalServerException", 502, "stream_error"),
    ("modelStreamErrorException", 502, "stream_error"), ("unknownException", 502, "stream_error")])
def test_an_error_the_library_raises_before_anything_was_sent_is_answered_as_the_same_event_is(
        name, status, word, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    response = refused_reply(read_by_the_library(frame("exception", name, {"message": MARK})), stream=True)
    as_an_event = refused_reply(Client([{name: {"message": MARK}}]), stream=True)
    assert response.status_code == as_an_event.status_code == status
    lines = [record.getMessage() for record in caplog.records if "reply_refused" in record.getMessage()]
    assert lines == [f"bedrock event=reply_refused reason={word} gateway_request_id={REQUEST_ID}"] * 2
    assert MARK not in caplog.text and MARK not in response.text


@pytest.mark.parametrize(("kind", "name", "status"), [
    ("error", "ThrottlingException", 429), ("error", "throttlingException", 429),
    ("error", "InternalServerException", 502),
    # Not a name the stream knows, so the library reports no code at all.
    ("exception", "ThrottlingException", 502)])
def test_an_error_that_is_not_one_of_the_streams_own_is_a_throttle_only_by_the_services_name(kind, name, status):
    response = refused_reply(read_by_the_library(frame(kind, name, {"message": MARK})), stream=True)
    assert response.status_code == status and MARK not in response.text


def test_a_throttle_after_the_reply_has_begun_cuts_it_off():
    sdk = read_by_the_library(START, frame("exception", "throttlingException", {"message": MARK}))
    assert refused_reply(sdk, stream=True) is None


# More replies, so that each place a reply is refused is tried and not only each word.
MORE_REFUSALS = [
    ("content", Client(content=[]), {}),
    ("content", Client([events()[0], {"contentBlockStart": {"contentBlockIndex": 0, "start": {"image": {}}}}]),
     {"stream": True}),
    ("content", Client([events()[0], {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"reasoning": MARK}}}]),
     {"stream": True}),
    ("event_shape", Client([events()[0], {"contentBlockStop": MARK}]), {"stream": True}),
    ("event_order", Client([events()[0], {"contentBlockStart": {"contentBlockIndex": 3, "start": {}}}]),
     {"stream": True}),
    ("event_order", Client([events()[0], text(MARK, 1)]), {"stream": True}),
    ("event_order", Client(events()[:3] + [{"contentBlockStop": {"contentBlockIndex": 1}}]), {"stream": True}),
    ("event_order", Client(events()[:3] + [{MARK: {}}]), {"stream": True}),
    ("tool_input", Client(changed(4, delta={"text": MARK})), {"tools": [ECHO], "stream": True}),
    ("tool_input", Client(content=[{"toolUse": {**BEDROCK_CALL["toolUse"], "input": {"n": float("nan")}}}],
                          stop="tool_use"), {"tools": [ECHO]}),
    ("too_large", Client(tool_events(pieces=(" " * (bedrock.LIMIT + 1),))), {"tools": [ECHO], "stream": True}),
    ("too_large", Client([events()[0], *[text("x" * (bedrock.LIMIT // 2))] * 3, *events()[3:]]), {"stream": True}),
    ("stop_reason", Client(events()[:-2] + [{"messageStop": {"stopReason": MARK}}, events()[-1]]), {"stream": True}),
    ("role", Client(content=[{"text": MARK}]), {"role": "user"}),
    ("throttled", raising("throttlingException"), {"stream": True}),
    ("stream_error", raising("internalServerException"), {"stream": True}),
    ("stream_error", raising(MARK), {"stream": True}),
]


def refused_reply(sdk, request_id=REQUEST_ID, **overrides):
    async def call():
        transport = bedrock.BedrockTransport(routes(tool_use=True), lambda _: sdk)
        async with httpx.AsyncClient(transport=transport) as client:
            try:
                response = await client.post("http://fixture", json=payload(**overrides),
                                             headers={"x-gateway-request-id": request_id})
            except httpx.RemoteProtocolError:
                response = None
        while sdk.calls and not sdk.closed:
            await asyncio.sleep(0.001)
        return response
    return asyncio.run(call())


def test_every_word_for_a_refused_reply_has_a_stand_in():
    assert set(REFUSALS) == set(bedrock.REASONS) and len(bedrock.REASONS) == len(set(bedrock.REASONS))


def fresh(sdk, role="assistant"):
    """The stand-in again, unused: a parameter is shared by every run of its test."""
    again = Client(sdk.events.values, content=sdk.content, stop=sdk.stop)
    if isinstance(sdk.events, Raising):
        again.events = Raising(sdk.events.code)
    if role != "assistant":
        standard = again.converse

        def converse(**args):
            result = standard(**args)
            result["output"]["message"]["role"] = role
            return result
        again.converse = converse
    return again


def test_no_reply_is_refused_without_a_word():
    source = open(bedrock.__file__).read().split("def usage")[1]
    raised = __import__("re").findall(r'raise \(?AdapterError\((?:502|429)(?:, "(\w+)")?\)', source)
    assert len(raised) > 20 and all(word in bedrock.REASONS for word in raised)


@pytest.mark.parametrize(("word", "sdk", "overrides"),
                         [(word, *REFUSALS[word]) for word in bedrock.REASONS] + MORE_REFUSALS)
def test_a_refused_reply_is_logged_with_its_reason_and_nothing_from_the_reply(word, sdk, overrides, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    overrides = dict(overrides)
    sdk = fresh(sdk, overrides.pop("role", "assistant"))
    response = refused_reply(sdk, **overrides)
    assert response is None or response.status_code == (429 if word == "throttled" else 502)
    lines = [record.getMessage() for record in caplog.records if "reply_refused" in record.getMessage()]
    assert lines == [f"bedrock event=reply_refused reason={word} gateway_request_id={REQUEST_ID}"]
    assert MARK not in caplog.text
    assert response is None or (MARK not in response.text and word not in response.text)


@pytest.mark.parametrize("request_id", ["", "not-the-gateways-form", "0123456789ABCDEF0123456789ABCDEF",
                                        REQUEST_ID + "\n", REQUEST_ID + "\n" + MARK])
def test_a_request_id_of_another_form_is_left_out_of_the_line(request_id, caplog):
    caplog.set_level(logging.WARNING, logger="uvicorn.error")
    sdk, overrides = REFUSALS["content"]
    refused_reply(Client(content=sdk.content), request_id, **overrides)
    assert "bedrock event=reply_refused reason=content" in [r.getMessage() for r in caplog.records]
    assert MARK not in caplog.text


def test_an_aws_library_error_keeps_its_own_line_and_gets_no_second_one(caplog):
    caplog.set_level(logging.WARNING, logger="uvicorn.error")
    assert refused_reply(Client(failure=SDKFailure("ValidationException"))).status_code == 502
    assert "bedrock event=sdk_error" in caplog.text and "reply_refused" not in caplog.text


def test_a_request_turned_away_because_the_adapter_is_busy_is_logged(caplog):
    caplog.set_level(logging.WARNING, logger="uvicorn.error")
    adapter = bedrock.BedrockTransport(routes(), lambda _: pytest.fail("Bedrock must not be called"))
    adapter.capacity.acquire()

    async def check():
        async with httpx.AsyncClient(transport=adapter) as client:
            return await client.post("http://fixture", json=payload(), headers={"x-gateway-request-id": REQUEST_ID})
    assert asyncio.run(check()).status_code == 429
    assert [r.getMessage() for r in caplog.records] == [f"bedrock event=busy gateway_request_id={REQUEST_ID}"]


def test_the_gateway_logs_the_reason_next_to_its_own_line(lab, tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    setup_gateway_dpop(lab, tmp_path)
    replies = [Client([{"messageStart": {"role": "user"}}]), Client(events()[:-1]),
               read_by_the_library(frame("exception", "throttlingException", {"message": MARK}))]
    app = gateway.create_app(
        __import__("certifi").where(), "", dpop_nonce_key=tmp_path / "nonce.key",
        dpop_replay_dir=tmp_path, trust_transport=httpx.MockTransport(lab.trust),
        bedrock_routes=routes(), bedrock_client_factory=lambda _: replies.pop(0),
    )
    signer = ProofClient()
    token = lab.token(cnf={"jkt": signer.jkt})

    async def check():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="https://127.0.0.1:8082") as client:
                challenge = await client.post("/v1/messages", json=payload(),
                                               headers=dpop_headers(token, signer.sign(GATEWAY, token)))
                signer.remember_nonce(GATEWAY, challenge)
                before = await client.post("/v1/messages", json=payload(stream=True),
                                            headers=dpop_headers(token, signer.sign(GATEWAY, token)))
                assert before.status_code == 502
                during = await client.post("/v1/messages", json=payload(stream=True),
                                            headers=dpop_headers(token, signer.sign(GATEWAY, token)))
                assert during.status_code == 200 and "event: error" in during.text
                assert "message_stop" not in during.text
                throttled = await client.post("/v1/messages", json=payload(stream=True),
                                               headers=dpop_headers(token, signer.sign(GATEWAY, token)))
                assert throttled.status_code == 429 and MARK not in throttled.text
                assert throttled.json()["error"]["type"] == "rate_limit_error"
                return before.headers["request-id"], during.headers["request-id"]
    before, during = asyncio.run(check())
    lines = [record.getMessage() for record in caplog.records]
    for request_id, word, event in ((before, "role", "bedrock_rejected"), (during, "incomplete", "bedrock_failed")):
        reason = lines.index(f"bedrock event=reply_refused reason={word} gateway_request_id={request_id}")
        assert reason < lines.index(f"gateway event={event} request_id={request_id}")
