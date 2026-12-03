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

    monkeypatch.setattr(lab_invoke, "ExchangeLogin", lambda client: SimpleNamespace(subject_token="subject"))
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
