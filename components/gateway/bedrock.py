"""Bounded offline-testable Converse adapter behind the gateway HTTP relay."""

import asyncio
import concurrent.futures
import json
import logging
import re
import threading
import uuid

import httpx

from gateway import strict_json as read_object

LIMIT = 1024 * 1024
REQUIRED_CAPABILITIES = {"text_input", "text_output", "converse", "converse_stream"}
PARAMETERS = {"max_tokens": "maxTokens", "temperature": "temperature",
              "top_p": "topP", "stop_sequences": "stopSequences"}
STOP = {"end_turn": "end_turn", "max_tokens": "max_tokens", "stop_sequence": "stop_sequence",
        "tool_use": "tool_use"}
# The forms Bedrock gives for a tool's name and for the ID of one call to it.
NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
CALL_ID = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
TOOL_LIMIT = 16
LOG = logging.getLogger("uvicorn.error")


# Why a reply from Bedrock was refused, for the log: one word for each group of checks.
REASONS = ("event_shape", "stream_error", "throttled", "event_order", "role", "content", "tool_call",
           "tool_input", "stop_reason", "usage", "too_large", "incomplete")


class AdapterError(Exception):
    def __init__(self, status, reason=None):
        self.status = status
        self.reason = reason


def note(event, gateway_id):
    """A log line of the adapter's own. Only fixed words and the gateway's request ID."""
    known = isinstance(gateway_id, str) and re.fullmatch(r"[0-9a-f]{32}", gateway_id)
    LOG.warning("bedrock event=%s%s", event, f" gateway_request_id={gateway_id}" if known else "")


def load_routes(path):
    return validate_routes(read_object(path.read_bytes()))


def validate_routes(routes):
    if not isinstance(routes, dict) or len(routes) != 1:
        raise ValueError("The initial Bedrock lab requires one route")
    alias, route = next(iter(routes.items()))
    expected = {"region", "model_id", "resource_arns", "capabilities", "max_output_tokens",
                "allowed_parameters", "route_version"}
    if (not isinstance(alias, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", alias)
            or not isinstance(route, dict) or not expected <= set(route)
            or set(route) - expected - {"additional_model_request_fields"}):
        raise ValueError("Invalid Bedrock route")
    if ("additional_model_request_fields" in route
            and route["additional_model_request_fields"] != {"thinking": {"type": "disabled"}}):
        raise ValueError("Only disabled provider thinking is supported")
    if (not isinstance(route["region"], str) or not re.fullmatch(r"[a-z]{2}(?:-[a-z]+)+-[0-9]+", route["region"])
            or not isinstance(route["model_id"], str) or not route["model_id"]
            or len(route["model_id"]) > 2048 or any(c.isspace() for c in route["model_id"])
            or "<" in route["model_id"] or "://" in route["model_id"]
            or not isinstance(route["resource_arns"], list) or not route["resource_arns"]
            or any(not isinstance(arn, str) or not arn.startswith("arn:aws") or "*" in arn
                   for arn in route["resource_arns"])
            or not isinstance(route["capabilities"], list)
            or any(not isinstance(c, str) for c in route["capabilities"])
            or set(route["capabilities"]) - {"tool_use"} != REQUIRED_CAPABILITIES
            or len(route["capabilities"]) != len(set(route["capabilities"]))
            or type(route["max_output_tokens"]) is not int or not 1 <= route["max_output_tokens"] <= 10_000
            or not isinstance(route["allowed_parameters"], list)
            or any(not isinstance(p, str) or p not in PARAMETERS for p in route["allowed_parameters"])
            or len(set(route["allowed_parameters"])) != len(route["allowed_parameters"])
            or "max_tokens" not in route["allowed_parameters"]
            or not isinstance(route["route_version"], str)
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", route["route_version"])):
        raise ValueError("Invalid Bedrock route")
    return json.loads(json.dumps(routes))


def text_blocks(value):
    if isinstance(value, str) and value:
        return [{"text": value}]
    if (isinstance(value, list) and value and all(isinstance(block, dict)
            and set(block) == {"type", "text"} and block["type"] == "text"
            and isinstance(block["text"], str) and block["text"] for block in value)):
        return [{"text": block["text"]} for block in value]
    raise AdapterError(400)


def offered_tools(value):
    """Tool definitions for Bedrock. A tool marked as deferred is hidden from the model
    on the Anthropic API until it is searched for; Converse has no such idea, so it is left out."""
    if not isinstance(value, list) or len(value) > TOOL_LIMIT:
        raise AdapterError(400)
    names, tools = set(), []
    for tool in value:
        if (not isinstance(tool, dict) or not {"name", "input_schema"} <= set(tool)
                or set(tool) - {"name", "description", "input_schema", "defer_loading"}
                or not isinstance(tool["name"], str) or not NAME.fullmatch(tool["name"])
                or tool["name"] in names
                or ("description" in tool and (not isinstance(tool["description"], str) or not tool["description"]))
                or not isinstance(tool["input_schema"], dict) or tool["input_schema"].get("type") != "object"
                or type(tool.get("defer_loading", False)) is not bool):
            raise AdapterError(400)
        names.add(tool["name"])
        if tool.get("defer_loading"):
            continue
        spec = {"name": tool["name"], "inputSchema": {"json": tool["input_schema"]}}
        if "description" in tool:
            spec["description"] = tool["description"]
        tools.append({"toolSpec": spec})
    return tools


def content_blocks(value, role, names):
    """Text, and on a request that sends tools: a call in an assistant message, a result in a user message."""
    if isinstance(value, str):
        return text_blocks(value)
    if not isinstance(value, list) or not value:
        raise AdapterError(400)
    blocks = []
    for block in value:
        kind = block.get("type") if isinstance(block, dict) else None
        if kind == "tool_use" and role == "assistant" and names:
            if (set(block) != {"type", "id", "name", "input"}
                    or not isinstance(block["id"], str) or not CALL_ID.fullmatch(block["id"])
                    or not isinstance(block["name"], str) or block["name"] not in names
                    or not isinstance(block["input"], dict)):
                raise AdapterError(400)
            blocks.append({"toolUse": {"toolUseId": block["id"], "name": block["name"], "input": block["input"]}})
        elif kind == "tool_result" and role == "user" and names:
            if (not {"type", "tool_use_id", "content"} <= set(block)
                    or set(block) - {"type", "tool_use_id", "content", "is_error"}
                    or not isinstance(block["tool_use_id"], str) or not CALL_ID.fullmatch(block["tool_use_id"])
                    or type(block.get("is_error", False)) is not bool):
                raise AdapterError(400)
            blocks.append({"toolResult": {"toolUseId": block["tool_use_id"], "content": text_blocks(block["content"]),
                                          "status": "error" if block.get("is_error") else "success"}})
        else:
            blocks.extend(text_blocks([block]))
    return blocks


def text_profile(data):
    """Validate and remove only inert CLI fields and bounded attribution metadata."""
    normalized = dict(data)
    defaults = {"tools": [], "thinking": {"type": "disabled"},
                "context_management": {"edits": []}, "output_config": {}}
    for name, disabled in defaults.items():
        if name in normalized:
            value = normalized.pop(name)
            if type(value) is not type(disabled) or value != disabled:
                raise AdapterError(400)
    if "metadata" in normalized:
        metadata = normalized.pop("metadata")
        if (not isinstance(metadata, dict) or set(metadata) - {"user_id"}
                or ("user_id" in metadata and (
                    not isinstance(metadata["user_id"], str) or len(metadata["user_id"]) > 4096))):
            raise AdapterError(400)
    return normalized


def prepare(body, routes):
    data = read_object(body)
    tools = []
    model = data.get("model")
    if isinstance(model, str) and model in routes and "tool_use" in routes[model]["capabilities"]:
        # Only a route that asks for tool use reads these two fields. On any other route
        # a tool is refused below as it always was.
        tools = offered_tools(data.pop("tools", []))
        if data.pop("tool_choice", {"type": "auto"}) != {"type": "auto"}:
            raise AdapterError(400)
    data = text_profile(data)
    if (set(data) - ({"model", "messages", "system", "stream"} | PARAMETERS.keys())
            or type(data.get("stream", False)) is not bool):
        raise AdapterError(400)
    alias = data.get("model")
    if not isinstance(alias, str) or alias not in routes:
        raise AdapterError(400)
    route = routes[alias]
    if (any(p not in route["allowed_parameters"] for p in PARAMETERS if p in data)
            or type(data.get("max_tokens")) is not int
            or not 1 <= data["max_tokens"] <= route["max_output_tokens"]):
        raise AdapterError(400)
    for field in ("temperature", "top_p"):
        # The range check alone refuses infinity, and never raises for a huge whole number.
        if field in data and (type(data[field]) not in (int, float) or not 0 <= data[field] <= 1):
            raise AdapterError(400)
    if "stop_sequences" in data and (
        not isinstance(data["stop_sequences"], list) or len(data["stop_sequences"]) > 4
        or any(not isinstance(s, str) or not 1 <= len(s) <= 256 for s in data["stop_sequences"])
    ):
        raise AdapterError(400)
    # A route opts into one of the two sampling controls to avoid unsupported combinations.
    if "temperature" in data and "top_p" in data:
        raise AdapterError(400)
    messages = data.get("messages")
    if not isinstance(messages, list) or not messages:
        raise AdapterError(400)
    converted = []
    names = {tool["toolSpec"]["name"] for tool in tools}
    for message in messages:
        if (not isinstance(message, dict) or set(message) != {"role", "content"}
                or message["role"] not in ("user", "assistant")):
            raise AdapterError(400)
        converted.append({"role": message["role"],
                          "content": content_blocks(message["content"], message["role"], names)})
    args = {"modelId": route["model_id"], "messages": converted,
            "inferenceConfig": {PARAMETERS[p]: data[p] for p in PARAMETERS if p in data}}
    if "additional_model_request_fields" in route:
        args["additionalModelRequestFields"] = json.loads(json.dumps(route["additional_model_request_fields"]))
    if "system" in data:
        args["system"] = text_blocks(data["system"])
    if tools:
        args["toolConfig"] = {"tools": tools}
        try:
            # A schema or a call's input can hold a number too large to send, or be
            # nested too deep to write out.
            json.dumps(args, allow_nan=False)
        except (ValueError, RecursionError):
            raise AdapterError(400) from None
    if data.get("stop_sequences"):
        # Converse returns the matched sequence only when asked for it.
        args["additionalModelResponseFieldPaths"] = ["/stop_sequence"]
    return alias, args, data.get("stream", False)


def usage(value):
    if (not isinstance(value, dict) or any(type(value.get(name)) is not int or value[name] < 0
                                          for name in ("inputTokens", "outputTokens"))):
        raise AdapterError(502, "usage")
    return {"input_tokens": value["inputTokens"], "output_tokens": value["outputTokens"]}


def tool_call(value, names, keys):
    """One call from Bedrock: only to a tool that was sent, with an ID and a name of the known form."""
    # Bedrock marks an ordinary call with the type "tool_use" (seen live on 2026-12-07; its
    # library names only "server_tool_use"). The mark may be absent; any other type is refused.
    if (not isinstance(value, dict) or set(value) - {"type"} != keys
            or value.get("type", "tool_use") != "tool_use"
            or not isinstance(value["toolUseId"], str) or not CALL_ID.fullmatch(value["toolUseId"])
            or not isinstance(value["name"], str) or value["name"] not in names
            or not isinstance(value.get("input", {}), dict)):
        raise AdapterError(502, "tool_call")
    return {"type": "tool_use", "id": value["toolUseId"], "name": value["name"], "input": value.get("input", {})}


def output_blocks(value, names=()):
    if not isinstance(value, list) or not value:
        raise AdapterError(502, "content")
    blocks = []
    for block in value:
        if isinstance(block, dict) and set(block) == {"toolUse"}:
            blocks.append(tool_call(block["toolUse"], names, {"toolUseId", "name", "input"}))
        elif isinstance(block, dict) and set(block) == {"text"} and isinstance(block["text"], str):
            blocks.append({"type": "text", "text": block["text"]})
        else:
            raise AdapterError(502, "content")
    return blocks


def packed(value):
    try:
        data = json.dumps(value, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()
    except (ValueError, RecursionError):
        # Only a tool call's input can hold a number that cannot be written, or be nested too deep.
        raise AdapterError(502, "tool_input") from None
    if len(data) > LIMIT:
        raise AdapterError(502, "too_large")
    return data


def sse(event, **fields):
    return b"event: " + event.encode() + b"\ndata: " + packed({"type": event, **fields}) + b"\n\n"


def matched_stop(reason, extra, requested):
    if reason != "stop_sequence":
        return None
    value = extra.get("stop_sequence") if isinstance(extra, dict) else None
    if value is None and len(requested) == 1:
        # Bedrock's streaming API says that a stop sequence matched but not which.
        # With one asked for, it was that one. With several, it stays unnamed.
        return requested[0]
    return value if value in requested else None


def message(alias, identity, content, stop, tokens, sequence=None):
    if (not isinstance(stop, str) or stop not in STOP
            # A call is passed on only when the model stopped to wait for it, and the other way round.
            or (stop == "tool_use") != any(block["type"] == "tool_use" for block in content)):
        raise AdapterError(502, "stop_reason")
    return {"id": identity, "type": "message", "role": "assistant", "model": alias,
            "content": content, "stop_reason": STOP[stop], "stop_sequence": sequence, "usage": tokens}


def stream_events(events, alias, identity, requested=(), names=()):
    started = stopped = metadata = called = False
    active = None
    # The pieces of a tool call's input, kept until the block ends. None in a text block.
    pieces = None
    kept = 0
    next_index = 0
    reason = sequence = None
    for event in events:
        if not isinstance(event, dict) or len(event) != 1:
            raise AdapterError(502, "event_shape")
        kind, value = next(iter(event.items()))
        if kind.endswith("Exception"):
            raise (AdapterError(429, "throttled") if kind == "throttlingException"
                   else AdapterError(502, "stream_error"))
        if not isinstance(value, dict):
            raise AdapterError(502, "event_shape")
        if kind == "messageStart" and not started:
            if value.get("role") != "assistant":
                raise AdapterError(502, "role")
            started = True
            initial = message(alias, identity, [], "end_turn", {"input_tokens": 0, "output_tokens": 0})
            initial["stop_reason"] = None
            yield sse("message_start", message=initial)
        elif kind == "contentBlockStart" and started and not stopped and active is None:
            # Text blocks can start implicitly at the first delta. A tool call always starts here.
            start = value.get("start")
            if value.get("contentBlockIndex") != next_index or not isinstance(start, dict):
                raise AdapterError(502, "event_order")
            block = {"type": "text", "text": ""}
            if start:
                if set(start) != {"toolUse"}:
                    raise AdapterError(502, "content")
                block = tool_call(start["toolUse"], names, {"toolUseId", "name"})
                pieces = []
                kept = 0
                called = True
            active = next_index
            yield sse("content_block_start", index=active, content_block=block)
        elif kind == "contentBlockDelta" and started and not stopped and pieces is not None:
            delta = value.get("delta")
            if (value.get("contentBlockIndex") != active or not isinstance(delta, dict) or set(delta) != {"toolUse"}
                    or not isinstance(delta["toolUse"], dict) or set(delta["toolUse"]) != {"input"}
                    or not isinstance(delta["toolUse"]["input"], str)):
                raise AdapterError(502, "tool_input")
            pieces.append(delta["toolUse"]["input"])
            # Counts each piece as well as its length, so empty pieces cannot be kept without end.
            kept += len(pieces[-1]) + 1
            if kept > LIMIT:
                raise AdapterError(502, "too_large")
        elif kind == "contentBlockDelta" and started and not stopped:
            index, delta = value.get("contentBlockIndex"), value.get("delta")
            if type(index) is not int or not isinstance(delta, dict) or set(delta) != {"text"} or not isinstance(delta["text"], str):
                raise AdapterError(502, "content")
            if active is None:
                if index != next_index:
                    raise AdapterError(502, "event_order")
                active = index
                yield sse("content_block_start", index=index, content_block={"type": "text", "text": ""})
            if index != active:
                raise AdapterError(502, "event_order")
            yield sse("content_block_delta", index=index, delta={"type": "text_delta", "text": delta["text"]})
        elif kind == "contentBlockStop" and active is not None and not stopped:
            if value.get("contentBlockIndex") != active:
                raise AdapterError(502, "event_order")
            if pieces is not None:
                # Sent on only once the pieces are known to be one JSON object.
                text = "".join(pieces) or "{}"
                try:
                    read_object(text.encode())
                except Exception:
                    raise AdapterError(502, "tool_input") from None
                yield sse("content_block_delta", index=active, delta={"type": "input_json_delta", "partial_json": text})
                pieces = None
            yield sse("content_block_stop", index=active)
            active = None
            next_index += 1
        elif kind == "messageStop" and started and not stopped and active is None and next_index:
            reason = value.get("stopReason")
            if not isinstance(reason, str) or reason not in STOP or (reason == "tool_use") != called:
                raise AdapterError(502, "stop_reason")
            sequence = matched_stop(reason, value.get("additionalModelResponseFields"), requested)
            stopped = True
        elif kind == "metadata" and stopped and not metadata:
            tokens = usage(value.get("usage"))
            metadata = True
            # Update input usage after Bedrock supplies its trailing metadata.
            yield sse("message_delta", delta={"stop_reason": reason, "stop_sequence": sequence}, usage=tokens)
        else:
            raise AdapterError(502, "event_order")
    if not (started and stopped and metadata):
        raise AdapterError(502, "incomplete")
    yield sse("message_stop")


def stream_failure(error):
    """An error event in a stream. The AWS library raises it; a list of events has it as a member."""
    if type(error).__name__ != "EventStreamError":
        return None
    response = getattr(error, "response", {})
    code = response.get("Error", {}).get("Code", "") if isinstance(response, dict) else ""
    # The same answers as for the member form in stream_events. The stream's own name for a
    # throttle starts in lower case; an error that is not one of the stream's members can carry
    # the name the service uses everywhere else.
    return (AdapterError(429, "throttled") if code in ("throttlingException", "ThrottlingException")
            else AdapterError(502, "stream_error"))


def sdk_error(error):
    response = getattr(error, "response", {})
    code = response.get("Error", {}).get("Code", "") if isinstance(response, dict) else ""
    categories = {"ClientError", "ParamValidationError", "NoCredentialsError", "PartialCredentialsError",
                  "CredentialRetrievalError", "ReadTimeoutError", "ConnectTimeoutError",
                  "EndpointConnectionError", "SSLError"}
    codes = {"ThrottlingException", "ServiceQuotaExceededException", "AccessDeniedException",
             "UnrecognizedClientException", "ExpiredTokenException", "ResourceNotFoundException",
             "ServiceUnavailableException", "ModelTimeoutException", "ValidationException",
             "ModelErrorException", "InternalServerException", "ModelNotReadyException"}
    # The library raises a refusal as a class named after it, made from ClientError.
    names = [base.__name__ for base in type(error).__mro__]
    LOG.warning("bedrock event=sdk_error category=%s code=%s",
                next((name for name in names if name in categories), "UnexpectedError"),
                code if isinstance(code, str) and code in codes else "Unclassified")
    if code in ("ThrottlingException", "ServiceQuotaExceededException", "ModelNotReadyException"):
        return AdapterError(429)
    if code in ("AccessDeniedException", "UnrecognizedClientException", "ExpiredTokenException",
                "ResourceNotFoundException", "ServiceUnavailableException"):
        return AdapterError(503)
    if code == "ModelTimeoutException" or type(error).__name__ in ("ReadTimeoutError", "ConnectTimeoutError"):
        return AdapterError(504)
    if type(error).__name__ in ("NoCredentialsError", "PartialCredentialsError", "CredentialRetrievalError"):
        return AdapterError(503)
    return AdapterError(502)


def workload_client(region):
    """Only invoked on the AWS host in the separately reviewed live stage."""
    import boto3
    from botocore.config import Config
    import botocore.session
    from botocore.credentials import CredentialResolver, InstanceMetadataProvider
    from botocore.utils import InstanceMetadataFetcher

    provider = InstanceMetadataProvider(
        iam_role_fetcher=InstanceMetadataFetcher(timeout=2, num_attempts=1,
                                                 config={"ec2_metadata_v1_disabled": True})
    )
    core = botocore.session.get_session()
    core.register_component("credential_provider", CredentialResolver([provider]))
    session = boto3.Session(botocore_session=core, region_name=region)
    return session.client("bedrock-runtime", config=Config(
        connect_timeout=2, read_timeout=15, retries={"total_max_attempts": 1, "mode": "standard"},
        max_pool_connections=1, proxies={}, ignore_configured_endpoint_urls=True,
    ))


class WorkerStream(httpx.AsyncByteStream):
    def __init__(self, queue, stop, first):
        self.queue, self.stop, self.first = queue, stop, first

    async def __aiter__(self):
        item = self.first
        while item is not None:
            if isinstance(item, AdapterError):
                raise httpx.RemoteProtocolError("Bedrock stream failed")
            yield item
            item = await self.queue.get()

    async def aclose(self):
        self.stop.set()


class BedrockTransport(httpx.AsyncBaseTransport):
    def __init__(self, routes, client_factory=workload_client):
        self.routes = validate_routes(routes)
        self.client_factory = client_factory
        self.capacity = threading.Lock()

    async def handle_async_request(self, request):
        try:
            body = await request.aread()
            if len(body) > LIMIT:
                raise AdapterError(413)
            alias, args, streamed = prepare(body, self.routes)
        except (ValueError, TypeError, KeyError):
            return httpx.Response(400, json={"error": "Invalid inference request"})
        except AdapterError as error:
            return httpx.Response(error.status, json={"error": "Invalid inference request"})
        # Made before the lock is taken, so that nothing between taking it and starting
        # the worker can fail.
        stopped = threading.Event()
        gateway_id = request.headers.get("x-gateway-request-id", "")
        if not self.capacity.acquire(blocking=False):
            note("busy", gateway_id)
            return httpx.Response(429, json={"error": "Inference capacity unavailable"})
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue(maxsize=2)
        route = self.routes[alias]
        requested = args["inferenceConfig"].get("stopSequences", ())
        names = {tool["toolSpec"]["name"] for tool in args.get("toolConfig", {}).get("tools", ())}
        identity = "msg_" + uuid.uuid4().hex

        def emit(value):
            if stopped.is_set() or loop.is_closed():
                return False
            operation = queue.put(value)
            try:
                pending = asyncio.run_coroutine_threadsafe(operation, loop)
            except RuntimeError:
                operation.close()
                return False
            while True:
                try:
                    pending.result(timeout=0.1)
                    return True
                except concurrent.futures.TimeoutError:
                    if stopped.is_set():
                        pending.cancel()
                        return False

        def until_stopped(source):
            for event in source:
                if stopped.is_set():
                    return
                yield event

        def worker():
            client = events = None
            try:
                client = self.client_factory(route["region"])
                result = (client.converse_stream if streamed else client.converse)(**args)
                request_id = result.get("ResponseMetadata", {}).get("RequestId", "")
                if re.fullmatch(r"[A-Za-z0-9-]{1,128}", request_id) and re.fullmatch(r"[0-9a-f]{32}", gateway_id):
                    LOG.info("bedrock event=response route=%s revision=%s gateway_request_id=%s aws_request_id=%s",
                             alias, route["route_version"], gateway_id, request_id)
                if streamed:
                    events = result["stream"]
                    # While a tool call's input is kept nothing is sent on, so a caller
                    # who left is noticed here and not at the next write.
                    chunks = stream_events(until_stopped(events), alias, identity, requested, names)
                else:
                    output = result["output"]["message"]
                    if output["role"] != "assistant":
                        raise AdapterError(502, "role")
                    sequence = matched_stop(result["stopReason"],
                                            result.get("additionalModelResponseFields"), requested)
                    chunks = [packed(message(alias, identity, output_blocks(output["content"], names),
                                              result["stopReason"], usage(result["usage"]), sequence))]
                size = 0
                for chunk in chunks:
                    size += len(chunk)
                    if size > LIMIT:
                        raise AdapterError(502, "too_large")
                    if not emit(chunk):
                        break
            except Exception as error:
                if not isinstance(error, AdapterError):
                    error = stream_failure(error) or sdk_error(error)
                if error.reason in REASONS and not stopped.is_set():
                    # Not for a caller who has left: cutting the events short looks like "incomplete".
                    note(f"reply_refused reason={error.reason}", gateway_id)
                emit(error)
            finally:
                try:
                    for resource in (events, client):
                        if resource is not None:
                            try:
                                resource.close()
                            except Exception:
                                LOG.warning("bedrock event=cleanup_failed")
                finally:
                    self.capacity.release()
                    emit(None)

        try:
            threading.Thread(target=worker, name="bedrock-inference", daemon=True).start()
        except RuntimeError:
            # The process is out of threads. Only the worker frees the lock, and it never ran.
            self.capacity.release()
            LOG.warning("bedrock event=worker_not_started")
            return httpx.Response(503, json={"error": "Inference capacity unavailable"})
        try:
            first = await queue.get()
            if isinstance(first, AdapterError):
                stopped.set()
                return httpx.Response(first.status, json={"error": "Inference dependency failed"})
            if first is None:
                stopped.set()
                return httpx.Response(502)
            return httpx.Response(200, stream=WorkerStream(queue, stopped, first),
                                  headers={"content-type": "text/event-stream" if streamed else "application/json"})
        except BaseException:
            stopped.set()
            raise
