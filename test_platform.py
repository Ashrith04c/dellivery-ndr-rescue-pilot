import os

for name in ["TMS_KEY", "OLLAMA_URL", "REDIS_URL", "DESK_TOKEN"]:
    os.environ.pop(name, None)
os.environ["DATABASE_URL"] = "sqlite://"
import pytest, httpx
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
import main, agent, tms


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        main,
        "engine",
        create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        ),
    )
    monkeypatch.setattr(main, "worker", lambda: None)
    with TestClient(main.app) as c:
        yield c


@pytest.mark.parametrize(
    "text,action",
    [
        ("cancel it", "rto"),
        ("tomorrow morning", "reattempt"),
        ("online", "prepaid"),
        ("Flat 1, near bank, 560038", "address_update"),
    ],
)
def test_confirmation(text, action):
    day = date(2026, 12, 14)
    c = agent.turn(dict(city="Pune"), text, day)
    assert c["action"] == "confirm" and "body" not in c
    assert agent.turn(c, "yes, but no", day)["action"] != action
    assert agent.turn(c, "yes", day)["action"] == action


def test_dates():
    assert (
        agent.turn({}, "tomorrow evening", date(2026, 12, 19))["action"]
        == "invalid_date"
    )
    assert (
        agent.turn({}, "2026-12-24 morning", date(2026, 12, 19))["action"]
        == "invalid_date"
    )


def test_stop(client):
    url = "/api/sim/conversations"

    def new():
        return client.post(url, json={"awb": "DLVSAMPLE100000"}).json()

    key = new()["conversation_id"]

    def send(text):
        return client.post(url + "/" + key + "/messages", json={"message": text}).json()

    assert send("cancel")["action"] == "confirm"
    assert client.post("/api/desk/" + key, json={"message": "/take"}).is_success
    assert send("yes")["reply"] is None
    assert send("STOP")["reply"] is None
    assert send("hello")["reply"] is None
    assert new()["message"] is None
    assert client.post("/api/desk/" + key, json={"message": "hello"}).status_code == 409
    assert len(client.get("/api/pilot").json()) == 2000


def test_retry(monkeypatch):
    keys = []

    def fake(method, url, headers, **kwargs):
        keys.append(headers["Idempotency-Key"])
        return httpx.Response(
            [429, 500, 200][len(keys) - 1], json={}, request=httpx.Request(method, url)
        )

    monkeypatch.setattr(tms, "KEY", "fake")
    monkeypatch.setattr(httpx, "request", fake)
    monkeypatch.setattr(tms.time, "sleep", lambda _: None)
    tms.apply(dict(awb="X", ndr_id="1"), "opt_out", {})
    assert len(keys) == 3 and len(set(keys)) == 1


def test_pages(monkeypatch):
    pages = iter([{"items": [1], "next_page": 2}, {"items": [2], "next_page": None}])
    monkeypatch.setattr(tms, "request", lambda _: next(pages))
    monkeypatch.setattr(tms.time, "sleep", lambda _: None)
    assert list(tms.pages()) == [[1], [2]]


def test_live_contract_and_suppression(client, monkeypatch):
    event = dict(next(iter(main.pilot.values())), awb="LIVE100", ndr_id="ONE")
    calls = []
    monkeypatch.setattr(tms, "pages", lambda: iter([[event]]))
    monkeypatch.setattr(tms, "apply", lambda e, a, b: calls.append((a, b)))
    monkeypatch.setattr(tms, "valid", lambda pin: pin == "560038")
    main.sync()
    main.sync()
    assert len(client.get("/api/desk").json()["chats"]) == 1
    url = "/api/sim/conversations"
    key = client.post(url, json={"awb": "LIVE100"}).json()["conversation_id"]

    def send(text):
        return client.post(url + "/" + key + "/messages", json={"message": text}).json()

    assert send("Flat 302, near school, 560039")["action"] == "invalid_pin"
    assert send("560038")["action"] == "confirm"
    assert not calls
    send("yes")
    send("yes")
    assert len(calls) == 1 and calls[0][0] == "address_update"
    assert send("STOP")["reply"] is None
    assert calls[-1] == ("opt_out", {})
    assert send("hi")["reply"] is None
    assert len(calls) == 2


def test_model_cannot_authorize(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://localhost:11434")

    def fake(url, **kw):
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "response": '{"intent":"return","reply":"Guaranteed refund"}',
                "eval_count": 7,
            },
        )

    monkeypatch.setattr(httpx, "post", fake)
    c = agent.turn({}, "hello")
    assert c["action"] == "clarify" and "refund" not in c["reply"]
    assert c["tokens"] == 7
