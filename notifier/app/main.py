from __future__ import annotations

import hmac
import html
import os
import urllib.parse
import uuid
from dataclasses import dataclass

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field


@dataclass(frozen=True)
class Settings:
    env: str
    webhook_secret: str
    matrix_homeserver_url: str
    matrix_access_token: str
    matrix_room_id: str

    @property
    def configured(self) -> bool:
        return bool(self.matrix_homeserver_url and self.matrix_access_token and self.matrix_room_id)

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            env=os.getenv("ENV", "production").strip().lower(),
            webhook_secret=os.getenv("WEBHOOK_SECRET", "").strip(),
            matrix_homeserver_url=os.getenv("MATRIX_HOMESERVER_URL", "http://continuwuity:6167").strip().rstrip("/"),
            matrix_access_token=os.getenv("MATRIX_ACCESS_TOKEN", "").strip(),
            matrix_room_id=os.getenv("MATRIX_ROOM_ID", "").strip(),
        )


class LeadNotification(BaseModel):
    tenant: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    phone: str | None = Field(default=None, max_length=60)
    message: str | None = Field(default=None, max_length=4000)
    source: str = Field(default="web", max_length=80)


def format_lead_message(payload: LeadNotification) -> tuple[str, str]:
    plain_lines = [
        f"[{payload.tenant}] New lead from {payload.source}",
        f"Name: {payload.name}",
        f"Email: {payload.email}",
    ]
    if payload.phone:
        plain_lines.append(f"Phone: {payload.phone}")
    if payload.message:
        plain_lines.append(f"Message: {payload.message}")
    plain = "\n".join(plain_lines)

    html_lines = [
        f"<p><strong>[{html.escape(payload.tenant)}]</strong> New lead via <code>{html.escape(payload.source)}</code></p>",
        "<ul>",
        f"<li><strong>Name:</strong> {html.escape(payload.name)}</li>",
        f"<li><strong>Email:</strong> {html.escape(payload.email)}</li>",
    ]
    if payload.phone:
        html_lines.append(f"<li><strong>Phone:</strong> {html.escape(payload.phone)}</li>")
    if payload.message:
        html_lines.append(f"<li><strong>Message:</strong> {html.escape(payload.message)}</li>")
    html_lines.append("</ul>")
    return plain, "".join(html_lines)


def create_app(settings: Settings | None = None, http_client: httpx.AsyncClient | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="matrix-notifier", version="0.1.0")

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "env": settings.env,
            "configured": settings.configured,
        }

    @app.post("/notify/lead")
    async def notify_lead(
        payload: LeadNotification,
        x_webhook_secret: str | None = Header(default=None),
    ) -> dict[str, object]:
        if not settings.webhook_secret:
            raise HTTPException(status_code=503, detail="Webhook secret not configured")
        if not x_webhook_secret or not hmac.compare_digest(x_webhook_secret, settings.webhook_secret):
            raise HTTPException(status_code=403, detail="Invalid webhook secret")
        if not settings.configured:
            raise HTTPException(status_code=503, detail="Matrix credentials not configured")

        plain, formatted_html = format_lead_message(payload)
        room_encoded = urllib.parse.quote(settings.matrix_room_id, safe="")
        txn_id = uuid.uuid4().hex
        url = f"{settings.matrix_homeserver_url}/_matrix/client/v3/rooms/{room_encoded}/send/m.room.message/{txn_id}"
        body = {
            "msgtype": "m.text",
            "body": plain,
            "format": "org.matrix.custom.html",
            "formatted_body": formatted_html,
        }
        headers = {"Authorization": f"Bearer {settings.matrix_access_token}"}

        if http_client is not None:
            resp = await http_client.put(url, json=body, headers=headers, timeout=10.0)
        else:
            async with httpx.AsyncClient() as client:
                resp = await client.put(url, json=body, headers=headers, timeout=10.0)

        if resp.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"Matrix API error ({resp.status_code})")

        data = resp.json()
        return {"ok": True, "event_id": data.get("event_id")}

    return app


app = create_app()
