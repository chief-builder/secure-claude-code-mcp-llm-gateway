"""The probe's stop-sequence check, against stand-in replies."""

import json
import re
from types import SimpleNamespace

import httpx
import pytest

import lab_invoke

PLAIN = {"type": "message", "role": "assistant", "content": [{"type": "text", "text": "1, 2, 3, 4, "}],
         "stop_reason": "stop_sequence", "stop_sequence": "5"}


def events(*pairs):
    return "".join(f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n" for kind, data in pairs).encode()


def stream(text="1, 2, 3, 4, ", reason="stop_sequence", sequence="5", finish=True):
    parts = [("message_start", {"message": {"content": []}}),
             ("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": text[:4]}}),
             ("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": text[4:]}}),
             ("message_delta", {"delta": {"stop_reason": reason, "stop_sequence": sequence}, "usage": {}})]
    return events(*parts, *([("message_stop", {})] if finish else []))


class Chunks(httpx.SyncByteStream):
    """A reply body that arrives in pieces, for the probe's ordinary (not async) client."""

    def __init__(self, data):
        self.data = data

    def __iter__(self):
        yield self.data[:7]
        yield self.data[7:]


def run(plain, streamed, capsys):
    """Run the check against a gateway stand-in; return its verdict, what it sent and what it printed."""
    sent = []

    def gateway(request):
        body = json.loads(request.content)
        sent.append(body)
        if body.get("stream"):
            return httpx.Response(200, stream=Chunks(streamed), headers={"content-type": "text/event-stream"})
        return httpx.Response(200, stream=Chunks(json.dumps(plain).encode()),
                              headers={"content-type": "application/json"})

    with httpx.Client(transport=httpx.MockTransport(gateway)) as client:
        verdict = lab_invoke.stop_sequence_check(client, "synthetic-token", None)
    return verdict, sent, capsys.readouterr().out


def test_a_matched_stop_sequence_passes_and_only_the_facts_are_printed(capsys):
    verdict, sent, printed = run(PLAIN, stream(), capsys)
    assert verdict is True
    # The same request twice, the second streamed, asking to stop at the digit.
    assert [body.get("stream", False) for body in sent] == [False, True]
    assert all(body["stop_sequences"] == ["5"] and body["model"] == "lab-claude-text" for body in sent)
    assert printed == ("plain: stop_reason=stop_sequence stop_sequence=5 text_ends_before_it=True\n"
                       "streamed: stop_reason=stop_sequence stop_sequence=5 text_ends_before_it=True\n")
    # The model's words are not printed.
    assert "1, 2" not in printed


@pytest.mark.parametrize(("plain", "streamed"), [
    # The plain reply ended on its own, or names no sequence, or another, or ran past the digit.
    ({**PLAIN, "stop_reason": "end_turn", "stop_sequence": None}, stream()),
    ({**PLAIN, "stop_reason": "end_turn"}, stream()),
    ({**PLAIN, "stop_sequence": None}, stream()),
    ({**PLAIN, "stop_sequence": "6"}, stream()),
    ({**PLAIN, "content": [{"type": "text", "text": "1, 2, 3, 4, 5"}]}, stream()),
    ({**PLAIN, "content": [{"type": "text", "text": " "}]}, stream()),
    ({**PLAIN, "content": []}, stream()),
    # The same four faults in the stream, and a stream that never finishes.
    (PLAIN, stream(reason="end_turn", sequence=None)),
    (PLAIN, stream(reason="max_tokens")),
    (PLAIN, stream(sequence=None)),
    (PLAIN, stream(sequence="6")),
    (PLAIN, stream(text="1, 2, 3, 4, 5, 6")),
    (PLAIN, stream(text="")),
    (PLAIN, stream(finish=False)),
])
def test_anything_else_fails(plain, streamed, capsys):
    verdict, _, printed = run(plain, streamed, capsys)
    assert verdict is False
    # Still two lines of facts and nothing else: a failing reply's text is not printed either.
    lines = printed.splitlines()
    assert [line.split(":")[0] for line in lines] == ["plain", "streamed"]
    for line in lines:
        assert re.fullmatch(r"\w+: stop_reason=\w+ stop_sequence=\w+ text_ends_before_it=(True|False)", line)


@pytest.mark.parametrize(("text", "flag"), [("1, 2, 3, 4, ", "True"), ("1, 2, 3, 4, 5", "False"), ("", "False")])
def test_the_printed_flag_says_whether_the_text_stopped_in_time(text, flag, capsys):
    _, _, printed = run({**PLAIN, "content": [{"type": "text", "text": text}]}, stream(text=text), capsys)
    assert printed.count(f"text_ends_before_it={flag}") == 2


def test_the_first_reply_is_on_record_when_the_second_request_fails(capsys):
    def gateway(request):
        if json.loads(request.content).get("stream"):
            return httpx.Response(429, stream=Chunks(b"{}"))
        return httpx.Response(200, stream=Chunks(json.dumps(PLAIN).encode()))

    with httpx.Client(transport=httpx.MockTransport(gateway)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            lab_invoke.stop_sequence_check(client, "synthetic-token", None)
    assert capsys.readouterr().out == "plain: stop_reason=stop_sequence stop_sequence=5 text_ends_before_it=True\n"


def test_the_option_runs_the_check_with_the_dpop_token_and_returns_its_verdict(monkeypatch, capsys):
    """From the option to the requests: a proof on each, within the route's limit, and the verdict back."""
    sent = []

    def gateway(request):
        sent.append(request)
        body = json.loads(request.content)
        if "dpop-nonce-seen" not in request.headers and len(sent) == 1:
            return httpx.Response(401, headers={"www-authenticate": 'DPoP error="use_dpop_nonce"',
                                                "dpop-nonce": "N" * 75})
        if body.get("stream"):
            return httpx.Response(200, stream=Chunks(stream(sequence=None)), headers={"content-type": "text/event-stream"})
        return httpx.Response(200, stream=Chunks(json.dumps(PLAIN).encode()))

    monkeypatch.setattr(lab_invoke, "ExchangeLogin", lambda client, proof: SimpleNamespace(subject_token="subject"))
    monkeypatch.setattr(lab_invoke, "login", lambda keycloak: None)
    monkeypatch.setattr(lab_invoke, "exchange_token", lambda args, subject, proof, **more: "bound-token")
    monkeypatch.setattr(lab_invoke, "tls_client", lambda ca: httpx.Client(transport=httpx.MockTransport(gateway)))
    args = SimpleNamespace(keycloak_ca="a", as_ca="b", gateway_ca="c", dpop=True, mcp=False,
                           mcp_gateway_ca=None, stop_sequence_check=True)
    # As live Bedrock answers today: the stream names no sequence, so the verdict is a failure.
    assert lab_invoke.probe(args) is False
    assert len(sent) == 3
    for request in sent:
        assert request.headers["authorization"] == "DPoP bound-token" and request.headers["dpop"].count(".") == 2
        body = json.loads(request.content)
        assert body["max_tokens"] <= 128 and body["model"] == "lab-claude-text"
    assert "stop_sequence=None" in capsys.readouterr().out


@pytest.mark.parametrize("arguments", [
    ["--stop-sequence-check"],
    ["--dpop", "--mcp", "--stop-sequence-check"],
])
def test_the_check_needs_dpop_and_stands_alone(monkeypatch, capsys, arguments):
    monkeypatch.setattr("sys.argv", ["lab_invoke.py", "client", "--keycloak-ca", "a", "--as-ca", "b",
                                     "--gateway-ca", "c", *arguments])
    with pytest.raises(SystemExit) as stopped:
        lab_invoke.main()
    assert stopped.value.code == 2 and "--stop-sequence-check requires --dpop" in capsys.readouterr().err


@pytest.mark.parametrize(("verdict", "code", "stream_name", "word"), [
    (True, 0, "out", "stop_sequence_check_succeeded"), (False, 1, "err", "stop_sequence_check_failed"),
])
def test_the_command_reports_the_verdict(monkeypatch, capsys, verdict, code, stream_name, word):
    monkeypatch.setattr("sys.argv", ["lab_invoke.py", "client", "--keycloak-ca", "a", "--as-ca", "b",
                                     "--gateway-ca", "c", "--dpop", "--stop-sequence-check"])
    monkeypatch.setattr(lab_invoke, "probe", lambda args: verdict)
    assert lab_invoke.main() == code
    printed = capsys.readouterr()
    assert getattr(printed, stream_name) == word + "\n"
    assert "component_05" not in printed.out + printed.err


def test_a_request_that_does_not_complete_is_reported_as_the_checks_failure(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["lab_invoke.py", "client", "--keycloak-ca", "a", "--as-ca", "b",
                                     "--gateway-ca", "c", "--dpop", "--stop-sequence-check"])

    def refused(args):
        raise KeyError("content")

    monkeypatch.setattr(lab_invoke, "probe", refused)
    assert lab_invoke.main() == 1
    assert capsys.readouterr().err == "stop_sequence_check_failed: a request did not complete\n"


# The tool check -------------------------------------------------------------------

CALL = {"type": "tool_use", "id": "tooluse_synthetic-1", "name": "lab_echo", "input": {"text": "LAB_TOOL_CALL"}}
PLAIN_CALL = {"type": "message", "role": "assistant", "stop_reason": "tool_use", "stop_sequence": None,
              "content": [{"type": "text", "text": "Calling the tool."}, CALL]}


def call_stream(name="lab_echo", pieces=('{"text": "LAB', '_TOOL_CALL"}'), reason="tool_use", finish=True, call=True):
    parts = [("message_start", {"message": {"content": []}}),
             ("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}),
             ("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": "words of the model"}}),
             ("content_block_stop", {"index": 0})]
    if call:
        parts += [("content_block_start", {"index": 1, "content_block": {**CALL, "name": name, "input": {}}}),
                  *(("content_block_delta", {"index": 1, "delta": {"type": "input_json_delta", "partial_json": piece}})
                    for piece in pieces),
                  ("content_block_stop", {"index": 1})]
    parts.append(("message_delta", {"delta": {"stop_reason": reason, "stop_sequence": None}, "usage": {}}))
    return events(*parts, *([("message_stop", {})] if finish else []))


def run_tool_check(plain, streamed, capsys):
    sent = []

    def gateway(request):
        body = json.loads(request.content)
        sent.append(body)
        if body.get("stream"):
            return httpx.Response(200, stream=Chunks(streamed), headers={"content-type": "text/event-stream"})
        return httpx.Response(200, stream=Chunks(json.dumps(plain).encode()),
                              headers={"content-type": "application/json"})

    with httpx.Client(transport=httpx.MockTransport(gateway)) as client:
        verdict = lab_invoke.tool_check(client, "synthetic-token", None)
    return verdict, sent, capsys.readouterr().out


def test_a_call_in_both_forms_passes_and_only_the_facts_are_printed(capsys):
    verdict, sent, printed = run_tool_check(PLAIN_CALL, call_stream(), capsys)
    assert verdict is True
    assert [body.get("stream", False) for body in sent] == [False, True]
    for body in sent:
        assert body["model"] == "lab-claude-text" and body["max_tokens"] <= 128
        assert [tool["name"] for tool in body["tools"]] == ["lab_echo"] and "tool_choice" not in body
        assert "LAB_TOOL_CALL" in body["messages"][0]["content"]
    assert printed == ("plain: stop_reason=tool_use tool=lab_echo input_holds_the_word=True\n"
                       "streamed: stop_reason=tool_use tool=lab_echo input_holds_the_word=True\n")


@pytest.mark.parametrize(("plain", "streamed"), [
    ({**PLAIN_CALL, "stop_reason": "end_turn"}, call_stream()),
    ({**PLAIN_CALL, "content": PLAIN_CALL["content"][:1]}, call_stream()),
    ({**PLAIN_CALL, "content": [{**CALL, "name": "lab_add"}]}, call_stream()),
    ({**PLAIN_CALL, "content": [{**CALL, "input": {"text": "another word"}}]}, call_stream()),
    ({**PLAIN_CALL, "content": [{**CALL, "input": {}}]}, call_stream()),
    ({**PLAIN_CALL, "content": [{**CALL, "input": "LAB_TOOL_CALL"}]}, call_stream()),
    ({**PLAIN_CALL, "content": [{k: v for k, v in CALL.items() if k != "input"}]}, call_stream()),
    (PLAIN_CALL, call_stream(reason="end_turn")),
    (PLAIN_CALL, call_stream(reason="max_tokens")),
    (PLAIN_CALL, call_stream(name="lab_add")),
    (PLAIN_CALL, call_stream(pieces=('{"text": "another word"}',))),
    (PLAIN_CALL, call_stream(pieces=('{"text": "LAB_TOOL',))),
    (PLAIN_CALL, call_stream(pieces=())),
    (PLAIN_CALL, call_stream(pieces=('["LAB_TOOL_CALL"]',))),
    (PLAIN_CALL, call_stream(call=False)),
    (PLAIN_CALL, call_stream(finish=False)),
])
def test_a_reply_that_is_not_the_call_asked_for_fails(plain, streamed, capsys):
    verdict, _, printed = run_tool_check(plain, streamed, capsys)
    assert verdict is False
    # Never the model's words, nor a tool name that came from the reply.
    assert "words of the model" not in printed and "Calling" not in printed and "lab_add" not in printed
    for line in printed.splitlines():
        assert re.fullmatch(r"\w+: stop_reason=\w+ tool=(lab_echo|another|None) input_holds_the_word=(True|False)",
                            line)


def test_the_first_call_is_on_record_when_the_second_request_is_refused(capsys):
    def gateway(request):
        if json.loads(request.content).get("stream"):
            return httpx.Response(502, stream=Chunks(b"{}"))
        return httpx.Response(200, stream=Chunks(json.dumps(PLAIN_CALL).encode()))

    with httpx.Client(transport=httpx.MockTransport(gateway)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            lab_invoke.tool_check(client, "synthetic-token", None)
    assert capsys.readouterr().out == "plain: stop_reason=tool_use tool=lab_echo input_holds_the_word=True\n"


def test_the_tool_option_runs_the_check_with_the_dpop_token(monkeypatch, capsys):
    sent = []

    def gateway(request):
        sent.append(request)
        if json.loads(request.content).get("stream"):
            return httpx.Response(200, stream=Chunks(call_stream()), headers={"content-type": "text/event-stream"})
        return httpx.Response(200, stream=Chunks(json.dumps(PLAIN_CALL).encode()))

    monkeypatch.setattr(lab_invoke, "ExchangeLogin", lambda client, proof: SimpleNamespace(subject_token="subject"))
    monkeypatch.setattr(lab_invoke, "login", lambda keycloak: None)
    monkeypatch.setattr(lab_invoke, "exchange_token", lambda args, subject, proof, **more: "bound-token")
    monkeypatch.setattr(lab_invoke, "tls_client", lambda ca: httpx.Client(transport=httpx.MockTransport(gateway)))
    args = SimpleNamespace(keycloak_ca="a", as_ca="b", gateway_ca="c", dpop=True, mcp=False,
                           mcp_gateway_ca=None, stop_sequence_check=False, tool_check=True)
    assert lab_invoke.probe(args) is True and len(sent) == 2
    for request in sent:
        assert request.headers["authorization"] == "DPoP bound-token" and request.headers["dpop"].count(".") == 2


@pytest.mark.parametrize("arguments", [
    ["--tool-check"], ["--dpop", "--mcp", "--tool-check"], ["--dpop", "--stop-sequence-check", "--tool-check"],
])
def test_the_tool_check_needs_dpop_and_stands_alone(monkeypatch, capsys, arguments):
    monkeypatch.setattr("sys.argv", ["lab_invoke.py", "client", "--keycloak-ca", "a", "--as-ca", "b",
                                     "--gateway-ca", "c", *arguments])
    with pytest.raises(SystemExit) as stopped:
        lab_invoke.main()
    assert stopped.value.code == 2 and "--tool-check requires --dpop" in capsys.readouterr().err


@pytest.mark.parametrize(("verdict", "code", "stream_name", "word"), [
    (True, 0, "out", "tool_check_succeeded\n"), (False, 1, "err", "tool_check_failed\n"),
    (KeyError("content"), 1, "err", "tool_check_failed: a request did not complete\n"),
])
def test_the_command_reports_the_tool_checks_verdict(monkeypatch, capsys, verdict, code, stream_name, word):
    monkeypatch.setattr("sys.argv", ["lab_invoke.py", "client", "--keycloak-ca", "a", "--as-ca", "b",
                                     "--gateway-ca", "c", "--dpop", "--tool-check"])

    def probe(args):
        if isinstance(verdict, Exception):
            raise verdict
        return verdict

    monkeypatch.setattr(lab_invoke, "probe", probe)
    assert lab_invoke.main() == code
    printed = capsys.readouterr()
    assert getattr(printed, stream_name) == word and "component_05" not in printed.out + printed.err


def two_calls(first=('{"text": "LAB', '_TOOL_CALL"}'), name="lab_add", second=('{"a": 1, "b": 2}',)):
    """Two calls in one stream, as the gateway sends them: each call's input in its own block."""
    start = call_stream(pieces=first).decode().split("event: message_delta")[0]
    rest = events(("content_block_start", {"index": 2, "content_block": {**CALL, "name": name, "input": {}}}),
                  *(("content_block_delta", {"index": 2, "delta": {"type": "input_json_delta", "partial_json": piece}})
                    for piece in second),
                  ("content_block_stop", {"index": 2}),
                  ("message_delta", {"delta": {"stop_reason": "tool_use", "stop_sequence": None}, "usage": {}}),
                  ("message_stop", {})).decode()
    return (start + rest).encode()


def test_the_first_of_two_calls_is_the_one_judged_in_both_forms(capsys):
    word = ('{"text": "LAB_TOOL_CALL"}',)
    two = {**PLAIN_CALL, "content": [CALL, {**CALL, "name": "lab_add", "input": {"a": 1, "b": 2}}]}
    assert run_tool_check(two, two_calls(), capsys)[0] is True
    assert run_tool_check(two, two_calls(name="lab_echo", second=word), capsys)[0] is True
    # The first call is not ours, or has no input, and a later one would pass.
    assert run_tool_check({**PLAIN_CALL, "content": two["content"][::-1]}, call_stream(), capsys)[0] is False
    assert run_tool_check(PLAIN_CALL, two_calls(first=(), second=word), capsys)[0] is False
    assert run_tool_check(PLAIN_CALL, two_calls(first=('{"text": "other"}',), name="lab_echo", second=word),
                          capsys)[0] is False


@pytest.mark.parametrize(("plain", "streamed"), [
    ({**PLAIN_CALL, "content": [{**CALL, "input": {"text": "LAB_TOOL_CALL and more"}}]}, call_stream()),
    (PLAIN_CALL, call_stream(pieces=('{"text": "say LAB_TOOL_CALL"}',))),
])
def test_the_word_inside_a_longer_text_is_not_the_word(plain, streamed, capsys):
    assert run_tool_check(plain, streamed, capsys)[0] is False


def test_text_after_the_call_is_not_taken_for_its_input(capsys):
    whole = call_stream().decode().split("event: message_delta")[0]
    more = events(("content_block_delta", {"index": 2, "delta": {"type": "text_delta", "text": "}"}}),
                  ("message_delta", {"delta": {"stop_reason": "tool_use", "stop_sequence": None}, "usage": {}}),
                  ("message_stop", {})).decode()
    assert run_tool_check(PLAIN_CALL, (whole + more).encode(), capsys)[0] is True


def test_the_pieces_kept_for_a_call_are_limited(monkeypatch, capsys):
    monkeypatch.setattr(lab_invoke, "PIECE_LIMIT", 1)
    assert run_tool_check(PLAIN_CALL, call_stream(), capsys)[0] is False
    assert run_tool_check(PLAIN_CALL, call_stream(pieces=('{"text": "LAB_TOOL_CALL"}',)), capsys)[0] is True


@pytest.mark.parametrize("reason", ["WORDS OF THE MODEL", {"a": 1}, ["tool_use"], 5])
def test_an_unknown_stop_reason_is_not_printed(reason, capsys):
    verdict, _, printed = run_tool_check({**PLAIN_CALL, "stop_reason": reason}, call_stream(reason=reason), capsys)
    assert verdict is False
    assert printed == ("plain: stop_reason=another tool=lab_echo input_holds_the_word=True\n"
                       "streamed: stop_reason=another tool=lab_echo input_holds_the_word=True\n")


def test_a_reply_nested_too_deep_to_read_is_a_request_that_did_not_complete(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["lab_invoke.py", "client", "--keycloak-ca", "a", "--as-ca", "b",
                                     "--gateway-ca", "c", "--dpop", "--tool-check"])

    def too_deep(args):
        raise RecursionError

    monkeypatch.setattr(lab_invoke, "probe", too_deep)
    assert lab_invoke.main() == 1
    assert capsys.readouterr().err == "tool_check_failed: a request did not complete\n"


@pytest.mark.parametrize("dpop", [True, False])
def test_the_sign_in_is_signed_by_the_session_key_and_bearer_mode_has_none(monkeypatch, dpop):
    signers, exchanged, sent = [], [], []

    def sign_in(client, proof):
        signers.append(proof)
        return SimpleNamespace(subject_token="subject")

    def exchange(args, subject, proof, **more):
        exchanged.append(proof)
        return "gateway-token"

    def gateway(request):
        sent.append(request)
        if json.loads(request.content).get("stream"):
            return httpx.Response(200, stream=Chunks(events(
                ("content_block_delta", {"delta": {"text": "MOCK_OK"}}), ("message_stop", {}))),
                headers={"content-type": "text/event-stream"})
        return httpx.Response(200, stream=Chunks(json.dumps({"content": [{"text": "MOCK_OK"}]}).encode()))

    monkeypatch.setattr(lab_invoke, "ExchangeLogin", sign_in)
    monkeypatch.setattr(lab_invoke, "login", lambda keycloak: None)
    monkeypatch.setattr(lab_invoke, "exchange_token", exchange)
    monkeypatch.setattr(lab_invoke, "tls_client", lambda ca: httpx.Client(transport=httpx.MockTransport(gateway)))
    lab_invoke.probe(SimpleNamespace(keycloak_ca="a", as_ca="b", gateway_ca="c", dpop=dpop, mcp=False,
                                     mcp_gateway_ca=None, stop_sequence_check=False))
    assert len(signers) == 1 and exchanged == signers and len(sent) == 2
    if dpop:
        # One key: it signs the sign-in, the exchange and the gateway requests.
        assert isinstance(signers[0], lab_invoke.ProofClient)
        assert all(request.headers["authorization"] == "DPoP gateway-token" and "dpop" in request.headers
                   for request in sent)
    else:
        # No session key is handed to the sign-in, and the gateway request is as it was.
        assert signers == [None]
        assert all(request.headers["authorization"] == "Bearer gateway-token" and "dpop" not in request.headers
                   for request in sent)


@pytest.mark.parametrize("dpop", [True, False])
def test_the_request_to_keycloak_carries_a_proof_from_the_right_key(monkeypatch, dpop):
    """The real sign-in class, with Keycloak replaced by a stand-in that keeps the request."""
    import time

    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from oidc import CLIENT_ID, ENDPOINTS, ISSUER, SignInKey, Transaction

    issuer_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    transaction = Transaction()
    to_keycloak, exchanged, signers = [], [], []

    def service(request):
        if str(request.url) == ENDPOINTS["token_endpoint"]:
            to_keycloak.append(request)
            now = int(time.time())
            token = jwt.encode({"iss": ISSUER, "sub": "synthetic", "aud": [CLIENT_ID], "azp": CLIENT_ID,
                                "nonce": transaction.nonce, "iat": now, "exp": now + 299},
                               issuer_key, algorithm="RS256", headers={"kid": "test"})
            return httpx.Response(200, stream=Chunks(json.dumps({
                "id_token": token, "access_token": "opaque", "token_type": "DPoP", "expires_in": 300}).encode()))
        if json.loads(request.content).get("stream"):
            return httpx.Response(200, stream=Chunks(events(
                ("content_block_delta", {"delta": {"text": "MOCK_OK"}}), ("message_stop", {}))),
                headers={"content-type": "text/event-stream"})
        return httpx.Response(200, stream=Chunks(json.dumps({"content": [{"text": "MOCK_OK"}]}).encode()))

    def browser(keycloak):
        signers.append(keycloak.proof)
        keycloak.keys = {"test": issuer_key.public_key()}
        keycloak.keys_loaded_at = time.monotonic()
        keycloak.redeem("synthetic-code", transaction)

    def exchange(args, subject, proof, **more):
        exchanged.append(proof)
        return "gateway-token"

    monkeypatch.setattr(lab_invoke, "login", browser)
    monkeypatch.setattr(lab_invoke, "exchange_token", exchange)
    monkeypatch.setattr(lab_invoke, "tls_client", lambda ca: httpx.Client(transport=httpx.MockTransport(service)))
    lab_invoke.probe(SimpleNamespace(keycloak_ca="a", as_ca="b", gateway_ca="c", dpop=dpop, mcp=False,
                                     mcp_gateway_ca=None, stop_sequence_check=False))
    request, = to_keycloak
    proof, = request.headers.get_list("dpop")
    signer, = signers
    assert jwt.get_unverified_header(proof)["jwk"] == signer.jwk
    jwt.decode(proof, signer.key.public_key(), algorithms=["ES256"])
    if dpop:
        # The key that signed for Keycloak is the one the exchange is made with.
        assert exchanged == [signer] and isinstance(signer, lab_invoke.ProofClient)
    else:
        # Bearer mode: a key made for the sign-in alone, and none for the exchange.
        assert exchanged == [None] and isinstance(signer, SignInKey)
