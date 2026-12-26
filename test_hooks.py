from test_platform import client
import main, agent, tms, httpx


def test_hooks(client, monkeypatch):
    url = "/api/eval/conversations"
    data = {"awb": "LIVE23", "tms_api_key": "test-tenant"}
    monkeypatch.delenv("ENABLE_EVAL", raising=False)
    assert client.post(url, json=data).status_code == 404
    monkeypatch.setenv("ENABLE_EVAL", "true")

    def lookup(awb):
        assert tms.tenant.get() == "test-tenant"
        return dict(next(iter(main.pilot.values())), awb=awb)

    monkeypatch.setattr(tms, "by_awb", lookup)
    a = client.post(url, json=data).json()
    assert set(a) == {"conversation_id", "messages"} and set(a["messages"][0]) == {
        "text"
    }
    assert "test-tenant" not in client.get("/api/desk").text
    u = url + "/" + a["conversation_id"] + "/messages"
    assert client.post(u, json={"text": "cancel it"}).json()["messages"]
    calls = []
    monkeypatch.setattr(tms, "apply", lambda *args: calls.append(tms.tenant.get()))
    for m in ["yes", "yes", "STOP", "hello"]:
        reply = client.post(u, json={"text": m}).json()
        assert set(reply) == {"messages"}
    assert calls == ["test-tenant", "test-tenant"] and reply == {"messages": []}


def test_lost_response(monkeypatch):
    writes = set()
    attempts = []

    def fake(method, url, headers, **kw):
        key = headers["Idempotency-Key"]
        attempts.append(key)
        if key not in writes:
            writes.add(key)
            raise httpx.ReadTimeout("lost reply")
        return httpx.Response(200, json={}, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", fake)
    monkeypatch.setattr(tms.time, "sleep", lambda _: None)
    with tms.using("tenant"):
        tms.apply({"awb": "x", "ndr_id": "N"}, "reattempt", {"slot": "morning"})
    assert len(attempts) == 2 and len(writes) == 1


def test_channel(client):
    a = client.post("/api/sim/conversations", json={"awb": "DLVSAMPLE100000"}).json()
    c = client.get("/api/desk").json()["chats"][0]
    url = "/api/customer/" + a["conversation_id"]
    assert client.get(url).status_code == 403
    h = {"X-Chat": c["channel"]}
    assert (
        client.post(url, headers=h, json={"text": "cancel"}).json()["history"][-1][
            "role"
        ]
        == "assistant"
    )
    assert client.post(url, headers=h, json={"text": "STOP"}).json()["blocked"]


def test_mask():
    assert (
        agent.masked("Anita 9999999999 42 Park Avenue 123456")
        == "[MASK] " * 5 + "[MASK]"
    )
