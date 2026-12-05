from __future__ import annotations

import httpx
from fastapi.testclient import TestClient

from app.main import Settings, create_app


def make_settings(*, token: str = "mat_token", room: str = "!room:urdaibayc.com") -> Settings:
    return Settings(
        env="test",
        webhook_secret="hook-secret",
        matrix_homeserver_url="http://continuwuity:6167",
        matrix_access_token=token,
        matrix_room_id=room,
    )


def test_health() -> None:
    client = TestClient(create_app(make_settings()))
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "env": "test", "configured": True}


def test_rejects_missing_or_invalid_webhook_secret() -> None:
    client = TestClient(create_app(make_settings()))
    payload = {"tenant": "coyoacan", "name": "Ana", "email": "ana@example.com"}

    assert client.post("/notify/lead", json=payload).status_code == 403
    assert client.post("/notify/lead", json=payload, headers={"X-Webhook-Secret": "wrong"}).status_code == 403


def test_sends_formatted_and_escaped_matrix_message() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["json"] = request.read().decode("utf-8")
        return httpx.Response(200, json={"event_id": "$evt123"})

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = TestClient(create_app(make_settings(), http_client=async_client))

    res = client.post(
        "/notify/lead",
        headers={"X-Webhook-Secret": "hook-secret"},
        json={
            "tenant": "coyoacan",
            "name": "Ana <script>",
            "email": "ana@example.com",
            "phone": "+525500000000",
            "message": "Quiero agendar visita",
            "source": "landing",
        },
    )
    assert res.status_code == 200
    assert res.json() == {"ok": True, "event_id": "$evt123"}
    assert captured["method"] == "PUT"
    assert "/_matrix/client/v3/rooms/%21room%3Aurdaibayc.com/send/m.room.message/" in str(captured["url"])
    assert captured["auth"] == "Bearer mat_token"
    assert "&lt;script&gt;" in str(captured["json"])
    import json
    sent = json.loads(str(captured["json"]))
    assert "&lt;script&gt;" in sent["formatted_body"]
    assert "<script>" not in sent["formatted_body"]


def test_returns_503_when_matrix_unconfigured() -> None:
    client = TestClient(create_app(make_settings(token="", room="")))
    res = client.post(
        "/notify/lead",
        headers={"X-Webhook-Secret": "hook-secret"},
        json={"tenant": "coyoacan", "name": "Ana", "email": "ana@example.com"},
    )
    assert res.status_code == 503
