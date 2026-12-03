"""The probe's stop-sequence check, against stand-in replies."""

import json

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
    assert verdict is False and printed.count("\n") == 2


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
