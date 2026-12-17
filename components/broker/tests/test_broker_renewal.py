"""An interactive session kept alive: the broker renews its tokens for up to an hour."""
import argparse
import asyncio
import json
import logging
import time
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import broker
import broker_reasons
import gateway
from dpop import token_hash
from foundation import MCP_RESOURCE, MCP_SCOPE
from oidc import CLIENT_ID, ENDPOINTS, LoginError, LoginUnavailable, SignerFailed, Transaction
from oidc import ISSUER as KEYCLOAK_ISSUER
from test_broker_interactive import UNIX_TERMINAL, session_with
from test_broker_mcp import LIST, MCP_TOKEN, MODEL_TOKEN, json_reply, local, run_app, signed, start

START = 1_800_000_000
HOUR = broker.SESSION_LIFETIME


class Clock:
    """The broker's clock, moved only by its own one-second waits and by the test."""

    def __init__(self, monkeypatch):
        self.now = START
        # (seconds after the start, seconds asleep): the computer sleeps once.
        self.asleep = None
        real_sleep = asyncio.sleep

        async def sleep(seconds):
            self.now += seconds
            if self.asleep is not None and self.elapsed >= self.asleep[0]:
                self.now += self.asleep[1]
                self.asleep = None
            await real_sleep(0)

        monkeypatch.setattr(broker.time, "time", lambda: self.now)
        monkeypatch.setattr(broker.asyncio, "sleep", sleep)

    @property
    def elapsed(self):
        return self.now - START


def events(caplog):
    return [record.getMessage().split()[1].removeprefix("event=") for record in caplog.records
            if record.getMessage().startswith("broker event=")]


def kept_alive(monkeypatch, renew, *, ends=HOUR, lifetime=300, asleep=None):
    """Run `keep_alive` to its end on a controlled clock; return the reason, the session and the clock."""
    clock = Clock(monkeypatch)
    clock.asleep = asleep
    session = broker.Session("model-0", broker.ProofClient(), START + lifetime, mcp_token="mcp-0")

    async def check():
        return await broker.keep_alive(session, renew and (lambda: renew(clock, session)), START + ends)

    return asyncio.run(check()), session, clock


@pytest.mark.parametrize("cut_short", [0, 3, 40], ids=["to the second", "three seconds early", "well before the hour"])
def test_tokens_are_renewed_with_two_minutes_left_until_the_hour_is_up(monkeypatch, caplog, cut_short):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    renewed = []

    async def renew(clock, session):
        # Each renewal finds the tokens of the one before in place, both of them.
        assert (session.token, session.mcp_token) == (f"model-{len(renewed)}", f"mcp-{len(renewed)}")
        renewed.append((clock.elapsed, session.expiry - clock.now))
        number = len(renewed)
        # As Keycloak does: the last tokens are cut to end with the sign-in.
        return f"model-{number}", f"mcp-{number}", min(clock.now + 300, START + HOUR - cut_short)

    reason, session, clock = kept_alive(monkeypatch, renew)
    assert reason == "hour"
    # Every 180 seconds, each with 120 seconds left, and none once the tokens reach the hour.
    # When the services end the sign-in well before the broker's hour, one more is tried;
    # it brings nothing later, and that is the last.
    assert renewed == [(180 * n, 120) for n in range(1, 20)] + ([(3440, 120)] if cut_short == 40 else [])
    assert session.expiry == START + HOUR - cut_short and clock.elapsed == HOUR - cut_short
    assert (session.token, session.mcp_token) == ("model-19", "mcp-19")
    assert events(caplog) == ["session_renewed"] * 19


def test_tokens_that_would_outlast_the_hour_are_cut_to_it(monkeypatch):
    async def renew(clock, session):
        return "model", "mcp", clock.now + 100_000

    reason, session, clock = kept_alive(monkeypatch, renew)
    assert (reason, session.expiry - START, clock.elapsed) == ("hour", HOUR, HOUR)


def test_a_session_without_renewal_lasts_as_long_as_its_first_tokens(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    reason, session, clock = kept_alive(monkeypatch, None)
    assert (reason, clock.elapsed, session.token, events(caplog)) == ("expired", 300, "model-0", [])


@pytest.mark.parametrize("error", [LoginUnavailable("x"), httpx.ConnectError("x"), ConnectionResetError(),
                                   httpx.ReadTimeout("x"), broker.Failure(503, "x")])
def test_a_service_that_cannot_be_reached_is_tried_again_every_15_seconds(monkeypatch, caplog, error):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    tries = []

    async def renew(clock, session):
        tries.append(clock.elapsed)
        if len(tries) < 4:
            raise error
        return "model-1", "mcp-1", clock.now + 300

    async def stop_after_recovery(clock, session):
        if session.token == "model-1":
            raise LoginError("refused, to end the test")
        return await renew(clock, session)

    reason, session, clock = kept_alive(monkeypatch, stop_after_recovery)
    assert tries == [180, 195, 210, 225]
    # The recovered tokens were used to their end, and the later refusal was not tried again.
    assert (session.token, session.expiry - START, clock.elapsed, reason) == ("model-1", 525, 525, "refused")
    assert events(caplog) == ["session_renewal_unavailable"] * 3 + ["session_renewed", "session_renewal_refused"]


def test_a_service_that_stays_away_is_tried_until_the_tokens_end_and_no_longer(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    tries = []

    async def renew(clock, session):
        tries.append(clock.elapsed)
        raise LoginUnavailable("x")

    reason, session, clock = kept_alive(monkeypatch, renew)
    assert tries == list(range(180, 300, 15))
    assert (reason, clock.elapsed, session.token, session.mcp_token) == ("unreachable", 300, "model-0", "mcp-0")
    assert events(caplog) == ["session_renewal_unavailable"] * 8


def status_error(status):
    request = httpx.Request("POST", "https://127.0.0.1:8081/token")
    return httpx.HTTPStatusError("x", request=request, response=httpx.Response(status, request=request))


@pytest.mark.parametrize("error", [
    LoginError("x"), status_error(400), status_error(401), ValueError("x"), KeyError("x"), TypeError("x"),
    jwt.InvalidSignatureError("x"), broker.Failure(401, "x"), RuntimeError("not foreseen"),
])
def test_a_refusal_is_not_tried_again_and_the_tokens_are_used_to_their_end(monkeypatch, caplog, error):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    tries = []

    async def renew(clock, session):
        tries.append(clock.elapsed)
        raise error

    reason, session, clock = kept_alive(monkeypatch, renew)
    assert (tries, reason, clock.elapsed) == ([180], "refused", 300)
    assert (session.token, session.active, events(caplog)) == ("model-0", True, ["session_renewal_refused"])


def test_a_server_error_from_the_authorization_server_is_tried_again(monkeypatch):
    assert broker.renewal_failure(status_error(500)) == broker.renewal_failure(status_error(503)) == "unreachable"
    assert broker.renewal_failure(TimeoutError()) == "unreachable"


def test_a_signer_that_fails_ends_the_session_at_once(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    async def renew(clock, session):
        raise SignerFailed("x")

    reason, session, clock = kept_alive(monkeypatch, renew)
    assert (reason, clock.elapsed, session.active) == ("signer", 180, False)
    assert events(caplog) == ["session_renewal_signer_failed"]


def test_a_signer_that_fails_on_a_request_ends_the_session_with_that_reason(monkeypatch):
    async def renew(clock, session):
        if clock.elapsed > 400:
            # What `sign` does when a request's proof cannot be made.
            session.active = False
        return "model", "mcp", clock.now + 300

    reason, session, clock = kept_alive(monkeypatch, renew)
    assert reason == "signer" and clock.elapsed < 600


@pytest.mark.parametrize(("asleep", "renewals"), [((100, 2000), 0), ((400, 2000), 2)],
                         ids=["before the first renewal", "between renewals"])
def test_a_computer_that_slept_past_the_tokens_end_has_ended_its_session(monkeypatch, asleep, renewals):
    """Asleep between two looks at the clock: nothing is renewed afterwards."""
    tries = []

    async def renew(clock, session):
        tries.append(clock.elapsed)
        return f"model-{len(tries)}", "mcp", clock.now + 300

    reason, session, clock = kept_alive(monkeypatch, renew, asleep=asleep)
    assert (reason, len(tries), session.token) == ("expired", renewals, f"model-{renewals}")
    assert all(at < asleep[0] for at in tries)


def test_tokens_that_arrive_after_the_old_ones_expired_are_not_put_in_place(monkeypatch, caplog):
    """Asleep while the answer was on its way: a session that has ended stays ended."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    tries = []

    async def renew(clock, session):
        tries.append(clock.elapsed)
        if len(tries) == 1:
            raise LoginUnavailable("x")
        clock.now += 500
        return "model-late", "mcp-late", clock.now + 300

    reason, session, clock = kept_alive(monkeypatch, renew)
    # The reason is the true one: the last try was answered, too late.
    assert (reason, session.token, session.mcp_token, session.expiry - START) == ("expired", "model-0", "mcp-0", 300)
    assert events(caplog) == ["session_renewal_unavailable"]


def test_a_renewal_that_outlasts_the_tokens_is_given_up(monkeypatch):
    """Real time: the tokens end in under a second and the answer never comes."""
    monkeypatch.setattr(broker, "RENEW_BEFORE", 5)
    started = []

    async def renew():
        started.append(time.time())
        await asyncio.Event().wait()

    async def check():
        session = broker.Session("model-0", broker.ProofClient(), time.time() + 0.6)
        reason = await asyncio.wait_for(broker.keep_alive(session, renew, time.time() + HOUR), timeout=5)
        return reason, session

    began = time.time()
    reason, session = asyncio.run(check())
    assert (reason, session.token, len(started)) == ("unreachable", "model-0", 1) and time.time() - began < 3


# --- the swap, as requests see it ---

def test_requests_carry_the_renewed_tokens_and_one_in_flight_completes(monkeypatch):
    seen, release = [], asyncio.Event
    holding = {}

    def model(request):
        seen.append(("model", request))
        return json_reply({"ok": True})

    async def tools(request):
        seen.append(("mcp", request))
        if len([kind for kind, _ in seen if kind == "mcp"]) == 1:
            holding["arrived"].set()
            await holding["release"].wait()
        return json_reply({"jsonrpc": "2.0", "id": 1, "result": {"tools": []}})

    async def check(client, session):
        holding.update(arrived=release(), release=release())
        key = session.proof
        body = {"model": "lab", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 1}
        in_flight = asyncio.create_task(client.post("/mcp", json=LIST, headers=local(session)))
        await holding["arrived"].wait()

        async def renew():
            return "model-renewed", "mcp-renewed", int(time.time()) + 300

        keeper = asyncio.create_task(broker.keep_alive(session, renew, int(time.time()) + HOUR))
        async with asyncio.timeout(5):
            while session.token != "model-renewed":
                await asyncio.sleep(0.01)
        # The renewal did not wait for the request that is still on its way.
        assert not in_flight.done() and (session.token, session.mcp_token) == ("model-renewed", "mcp-renewed")
        holding["release"].set()
        assert (await in_flight).status_code == 200
        assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 200
        assert (await client.post("/v1/messages", json=body,
                                  headers={"authorization": f"Bearer {session.secret}"})).status_code == 200
        keeper.cancel()
        await asyncio.gather(keeper, return_exceptions=True)
        used = [(kind, request.headers["authorization"],
                 jwt.decode(request.headers["dpop"], key.key.public_key(), algorithms=["ES256"])["ath"])
                for kind, request in seen]
        # Every proof is from the session's one key, and names the token it travels with.
        assert used == [("mcp", f"DPoP {MCP_TOKEN}", token_hash(MCP_TOKEN)),
                        ("mcp", "DPoP mcp-renewed", token_hash("mcp-renewed")),
                        ("model", "DPoP model-renewed", token_hash("model-renewed"))]
        assert MODEL_TOKEN not in str(used[1:])

    run_app(check, tools, model)


# --- what a renewal asks the services ---

class Services:
    """A stand-in Keycloak for the real sign-in class, and a record of the exchanges."""

    def __init__(self, monkeypatch, tmp_path, *, refresh_token="refresh-1", sid="sign-in-1"):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.transaction = Transaction()
        self.requests, self.exchanged, self.closed, self.id_tokens = [], [], [], []
        self.first = {"refresh_token": refresh_token, "sid": sid}
        self.answer = None
        monkeypatch.setattr(broker, "read_exchange_key", lambda directory: "assertion-key")
        monkeypatch.setattr(broker, "tls_client", self.client)
        monkeypatch.setattr(broker, "login", self.browser)
        monkeypatch.setattr(broker, "exchange_token", self.exchange)
        self.args = argparse.Namespace(client_dir=tmp_path, keycloak_ca="ca", mcp_gateway_ca="ca", interactive=True)

    def client(self, ca):
        client = httpx.Client(transport=httpx.MockTransport(self.keycloak))
        close = client.close
        client.close = lambda: (self.closed.append(True), close())
        return client

    def id_token(self, **claims):
        now = int(time.time())
        token = jwt.encode({"iss": KEYCLOAK_ISSUER, "sub": "synthetic", "aud": [CLIENT_ID], "azp": CLIENT_ID,
                            "iat": now, "exp": now + 299, **{k: v for k, v in claims.items() if v is not None}},
                           self.key, algorithm="RS256", headers={"kid": "test"})
        self.id_tokens.append(token)
        return token

    def keycloak(self, request):
        self.requests.append(request)
        if self.answer is not None:
            return self.answer
        number = len(self.requests)
        claims = {"nonce": self.transaction.nonce} if number == 1 else {}
        reply = {"id_token": self.id_token(sid=self.first["sid"], jti=f"id-{number}", **claims),
                 "access_token": f"keycloak-access-{number}", "token_type": "DPoP", "expires_in": 300,
                 "refresh_token": self.first["refresh_token"] if number == 1 else f"refresh-{number}"}
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(
            {name: value for name, value in reply.items() if value is not None}).encode()))

    def browser(self, identity):
        identity.keys = {"test": self.key.public_key()}
        identity.keys_loaded_at = time.monotonic()
        identity.redeem("synthetic-code", self.transaction)

    def exchange(self, args, subject, proof, *, signing_key=None, mcp=False):
        number = jwt.decode(subject, options={"verify_signature": False})["jti"].removeprefix("id-")
        self.exchanged.append((number, mcp, proof, signing_key))
        return f"{'mcp' if mcp else 'model'}-{number}"


@pytest.mark.parametrize("hardware", [False, True])
def test_a_renewal_refreshes_at_keycloak_and_exchanges_the_new_id_token_for_both_targets(
        monkeypatch, tmp_path, hardware):
    services = Services(monkeypatch, tmp_path)
    given = broker.ProofClient() if hardware else None
    token, mcp_token, key, renewal = broker.acquire(services.args, given)
    assert (token, mcp_token) == ("model-1", "mcp-1") and (key is given) == hardware
    assert abs(renewal.ends - time.time() - HOUR) < 5 and not services.closed
    # The ID token and Keycloak's access token are dropped once the first exchange is done.
    assert (renewal.identity.subject_token, renewal.identity.upstream_access_token) == (None, None)

    assert renewal.renew() == ("model-2", "mcp-2")
    assert renewal.renew() == ("model-3", "mcp-3")
    forms = [parse_qs(request.content.decode()) for request in services.requests]
    assert forms[1:] == [
        {"grant_type": ["refresh_token"], "client_id": [CLIENT_ID], "refresh_token": ["refresh-1"]},
        {"grant_type": ["refresh_token"], "client_id": [CLIENT_ID], "refresh_token": ["refresh-2"]},
    ]
    for request in services.requests:
        assert str(request.url) == ENDPOINTS["token_endpoint"]
        proof, = request.headers.get_list("dpop")
        # Signed by the key the session's tokens are bound to.
        claims = jwt.decode(proof, key.key.public_key(), algorithms=["ES256"])
        assert jwt.get_unverified_header(proof)["jwk"] == key.jwk
        assert (claims["htm"], claims["htu"]) == ("POST", ENDPOINTS["token_endpoint"]) and "ath" not in claims
    # Each ID token is exchanged once per target, model first, with the same two keys as at the start.
    assert [(number, mcp) for number, mcp, _, _ in services.exchanged] == [
        ("1", False), ("1", True), ("2", False), ("2", True), ("3", False), ("3", True)]
    assert {signing for *_, signing in services.exchanged} == {"assertion-key"}
    assert all(proof.jkt == key.jkt for _, _, proof, _ in services.exchanged)
    # Used tokens are dropped; the refresh token is kept for the next renewal, in memory.
    identity = renewal.identity
    assert (identity.subject_token, identity.upstream_access_token, identity.refresh_token) == (None, None, "refresh-3")
    renewal.close()
    assert services.closed == [True]


def test_a_renewal_for_the_model_alone_asks_for_one_token(monkeypatch, tmp_path):
    services = Services(monkeypatch, tmp_path)
    services.args.mcp_gateway_ca = None
    *_, renewal = broker.acquire(services.args)
    assert renewal.renew() == ("model-2", None)
    assert [(number, mcp) for number, mcp, _, _ in services.exchanged] == [("1", False), ("2", False)]


@pytest.mark.parametrize(("answer", "kind"), [
    (httpx.Response(400, json={"error": "invalid_grant", "error_description": "User disabled"}), "refused"),
    (httpx.Response(400, json={"error": "invalid_grant", "error_description": "Session not active"}), "refused"),
    (httpx.Response(503), "unreachable"),
])
def test_keycloaks_answer_to_a_refresh_decides_whether_it_is_tried_again(monkeypatch, tmp_path, answer, kind):
    services = Services(monkeypatch, tmp_path)
    *_, renewal = broker.acquire(services.args)
    services.answer = answer
    with pytest.raises(LoginError) as caught:
        renewal.renew()
    assert broker.renewal_failure(caught.value) == kind and len(services.exchanged) == 2
    assert renewal.identity.refresh_token == "refresh-1"


def test_a_signer_that_fails_during_a_renewal_is_named_wherever_it_fails(monkeypatch, tmp_path):
    class Breaks(broker.ProofClient):
        broken = False

        def sign(self, endpoint, token=None):
            if self.broken:
                # Not the kind the sign-in code expects from a signer.
                raise RuntimeError("helper answered with something else")
            return super().sign(endpoint, token)

    services = Services(monkeypatch, tmp_path)
    key = Breaks()
    *_, renewal = broker.acquire(services.args, key)
    key.broken = True
    with pytest.raises(SignerFailed):
        renewal.renew()
    assert len(services.requests) == 1

    def exchange(args, subject, proof, *, signing_key=None, mcp=False):
        return proof.sign("https://127.0.0.1:8081/token")

    key.broken = False
    monkeypatch.setattr(broker, "exchange_token", exchange)
    assert renewal.renew()
    key.broken = True
    services.requests.clear()
    monkeypatch.setattr(renewal.identity, "refresh", lambda: None)
    with pytest.raises(SignerFailed):
        renewal.renew()


# --- renewed tokens are checked as the first ones are ---

def renewed_through_run(monkeypatch, tokens):
    """Start `run` with stand-in services and a renewer that returns `tokens(proof)`; call its renewal."""
    made = {}

    class Renewer:
        ends = int(time.time()) + HOUR

        def renew(self):
            made["thread"] = __import__("threading").current_thread().name
            return tokens(made["proof"])

    real_launch = {}

    def first(proof):
        made["proof"] = proof
        return signed(proof, gateway.TARGET, gateway.SCOPE), signed(proof, MCP_RESOURCE, MCP_SCOPE)

    async def launch(claude, model, session, llm, *, renew=None, ends=None, **others):
        real_launch.update(ends=ends, result=await renew(), others=others)
        return 0

    start(monkeypatch, first, renewal=Renewer(), launch=launch)
    return real_launch, made, Renewer


def test_renewed_tokens_are_checked_off_the_event_loop_and_their_expiry_returned(monkeypatch):
    def tokens(proof):
        soon = int(time.time()) + 200
        return (signed(proof, gateway.TARGET, gateway.SCOPE, exp=soon + 50),
                signed(proof, MCP_RESOURCE, MCP_SCOPE, exp=soon))

    launched, made, renewer = renewed_through_run(monkeypatch, tokens)
    model, mcp, expiry = launched["result"]
    # The earlier of the two expiries, and the hour's end from the renewer.
    assert jwt.decode(mcp, options={"verify_signature": False})["exp"] == expiry
    assert launched["ends"] == renewer.ends and made["thread"] != "MainThread"


@pytest.mark.parametrize("tokens", [
    lambda proof: (signed(broker.ProofClient(), gateway.TARGET, gateway.SCOPE), signed(proof, MCP_RESOURCE, MCP_SCOPE)),
    lambda proof: (signed(proof, gateway.TARGET, gateway.SCOPE), signed(broker.ProofClient(), MCP_RESOURCE, MCP_SCOPE)),
    lambda proof: (signed(proof, MCP_RESOURCE, MCP_SCOPE), signed(proof, MCP_RESOURCE, MCP_SCOPE)),
    lambda proof: (signed(proof, gateway.TARGET, gateway.SCOPE), signed(proof, gateway.TARGET, gateway.SCOPE)),
    lambda proof: (signed(proof, gateway.TARGET, gateway.SCOPE, client_id="another"), signed(proof, MCP_RESOURCE, MCP_SCOPE)),
    lambda proof: ("not-a-token", signed(proof, MCP_RESOURCE, MCP_SCOPE)),
    lambda proof: (signed(proof, gateway.TARGET, gateway.SCOPE), None),
], ids=["model token for another key", "MCP token for another key", "model token for the wrong audience",
        "MCP token for the wrong audience", "another client", "not a token", "no MCP token in MCP mode"])
def test_renewed_tokens_that_fail_a_check_are_a_refusal(monkeypatch, tokens):
    with pytest.raises(Exception) as caught:
        renewed_through_run(monkeypatch, tokens)
    assert not isinstance(caught.value, AssertionError)
    assert broker.renewal_failure(caught.value) == "refused"


def test_a_session_with_a_fixed_prompt_is_given_nothing_to_renew_with(monkeypatch):
    launched = start(monkeypatch, lambda proof: (signed(proof, gateway.TARGET, gateway.SCOPE),
                                                 signed(proof, MCP_RESOURCE, MCP_SCOPE)))
    assert launched["renew"] is None and launched["ends"] is None


# --- the session as the person sees it ---

async def refused(session):
    raise LoginError("x")


async def unreachable(session):
    raise LoginUnavailable("x")


async def signer(session):
    # Long enough for the stand-in Claude Code to have started.
    await asyncio.sleep(0.7)
    raise SignerFailed("x")


async def once(session):
    if session.token == "model-renewed":
        raise AssertionError("asked again with the hour reached")
    return "model-renewed", None, session.expiry + 2


@pytest.mark.parametrize(("renew", "line", "logged", "lasted"), [
    (refused, "it could not be renewed, because the request was refused.", ["session_renewal_refused"], 3),
    (unreachable, "it could not be renewed, because a service could not be reached.",
     ["session_renewal_unavailable"], 3),
    (once, "its sign-in has lasted one hour.", ["session_renewed"], 5),
], ids=["refused", "unreachable", "the hour"])
@UNIX_TERMINAL
def test_the_closing_line_and_the_log_say_why_the_session_ended(
        tmp_path, capfd, caplog, monkeypatch, renew, line, logged, lasted):
    caplog.set_level(logging.INFO)
    # Renewal is due at once: the tokens last three seconds, and the "hour" five. The
    # stand-in Claude Code has that long to start, on a busy machine too.
    monkeypatch.setattr(broker, "RENEW_BEFORE", 5)
    monkeypatch.setattr(broker, "LAST_SECONDS", 0)
    started = time.time()
    happened = session_with(tmp_path, mcp=False, lifetime=3, sleep=60, renew=renew, ends=5)
    # The session's end is a whole second, so up to a second less.
    assert happened["result"] == 0 and lasted - 1.5 <= time.time() - started < lasted + 4
    assert not happened["session"].active
    printed = capfd.readouterr().out
    assert f"This session is over: {line} Start the broker again for a new session." in printed
    # At the start the person is told the latest end, not the first tokens' end.
    latest = time.strftime("%H:%M:%S", time.localtime(happened["session"].expiry if renew is once else started + 5))
    assert "at the latest, one hour after the sign-in." in printed and "when its token expires" not in printed
    assert latest[:5] in printed
    assert events(caplog) == logged + ["session_ended"]
    if renew is once:
        assert happened["session"].token == "model-renewed"


@UNIX_TERMINAL
def test_a_signer_that_fails_during_a_renewal_is_a_failure_and_not_an_ending(tmp_path, capfd, caplog, monkeypatch):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(broker, "RENEW_BEFORE", 5)
    monkeypatch.setattr(broker, "LAST_SECONDS", 0)
    happened = session_with(tmp_path, mcp=False, lifetime=3, sleep=60, renew=signer, ends=5)
    assert broker_reasons.reason(happened["result"]) == broker_reasons.REASONS["signer_stopped"]
    assert not happened["session"].active and happened["after"] == happened["before"]
    assert "This session is over" not in capfd.readouterr().out
    assert events(caplog) == ["session_renewal_signer_failed"]


def test_an_interactive_start_without_a_refresh_token_stops_before_claude_code_and_names_the_fix(
        monkeypatch, tmp_path, capsys):
    """A Keycloak made from an older realm file issues none."""
    for missing in ({"refresh_token": None}, {"sid": None}):
        services = Services(monkeypatch, tmp_path, **missing)
        with pytest.raises(LoginError):
            broker.acquire(services.args)
        # Nothing was exchanged, and the connection is not left open.
        assert services.exchanged == [] and services.closed == [True]
        assert "docker compose down" in capsys.readouterr().err


def test_a_start_that_fails_at_the_exchange_closes_the_connection_to_keycloak(monkeypatch, tmp_path):
    services = Services(monkeypatch, tmp_path)

    def exchange(*args, **options):
        raise broker.Failure(401, "exchange_refused")

    monkeypatch.setattr(broker, "exchange_token", exchange)
    with pytest.raises(broker.Failure):
        broker.acquire(services.args)
    assert services.closed == [True]


def test_a_session_with_a_fixed_prompt_sends_no_refresh_and_keeps_no_connection(monkeypatch, tmp_path, capsys):
    for missing in ({}, {"refresh_token": None}):
        services = Services(monkeypatch, tmp_path, **missing)
        services.args.interactive = False
        token, mcp_token, _, renewal = broker.acquire(services.args)
        # It starts whether or not Keycloak issued a refresh token, and has nothing to use one with.
        assert (token, mcp_token, renewal) == ("model-1", "mcp-1", None)
        assert len(services.requests) == 1 and services.closed == [True]
        assert capsys.readouterr().err == ""


@UNIX_TERMINAL
def test_the_refresh_token_reaches_no_log_file_environment_argument_or_configuration(
        monkeypatch, tmp_path, capfd, caplog):
    """The real renewal, twice, under a session with a stand-in Claude Code."""
    caplog.set_level(logging.DEBUG)
    services = Services(monkeypatch, tmp_path, refresh_token="refresh-canary-1")
    services.args.mcp_gateway_ca = None
    *_, renewal = broker.acquire(services.args)
    monkeypatch.setattr(broker, "RENEW_BEFORE", 5)
    monkeypatch.setattr(broker, "LAST_SECONDS", 0)
    renewed = []

    async def renew(session):
        token, mcp_token = await asyncio.to_thread(renewal.renew)
        renewed.append(token)
        return token, mcp_token, session.expiry + 1

    workspace = tmp_path / "session"
    workspace.mkdir()
    happened = session_with(workspace, mcp=False, lifetime=3, sleep=60, renew=renew, ends=6)
    assert happened["result"] == 0 and renewed[:2] == ["model-2", "model-3"]
    held = renewal.identity.refresh_token
    assert held.startswith("refresh-") and held != "refresh-canary-1"
    output = capfd.readouterr()
    everything = (json.dumps(happened["seen"]) + output.out + output.err + caplog.text
                  + "".join(path.read_text() for path in tmp_path.rglob("*") if path.is_file())
                  + repr(vars(services.args)))
    # Nor the tokens Keycloak gave with it.
    for secret in ("refresh-", "keycloak-access", *services.id_tokens):
        assert secret not in everything
    assert len(services.id_tokens) >= 3
    # Nor the gateway tokens each renewal brought.
    for token in renewed:
        assert token not in output.out + output.err + caplog.text + json.dumps(happened["seen"])
    assert "broker event=session_renewed" in caplog.text
