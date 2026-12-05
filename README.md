# matrix-service

Combined Matrix pod for your home server (`matrix.urdaibayc.com`), running both:

1. **Continuwuity (`continuwuity`)** — a lightweight Rust Matrix homeserver (~80–120 MB RAM) giving you `@cosme:urdaibayc.com` and encrypted private rooms.
2. **Matrix Notifier (`notifier`)** — a small FastAPI webhook bridge (`POST /notify/lead`) that `home_sweet_home` (or `me.urdaibayc.com`) can call to drop new lead/contact notifications into your private Matrix room.
3. **Caddy + Cloudflared** — exposes `matrix.urdaibayc.com` via Cloudflare Tunnel with zero open router ports.

## How the two pieces work together

```text
home_sweet_home (Cloud Run) ──POST /notify/lead (X-Webhook-Secret)──▶ caddy ──▶ notifier ──▶ continuwuity:6167 ──▶ Your Matrix Room
Element / Matrix clients     ──HTTPS /_matrix/*──────────────────────▶ caddy ──▶ continuwuity:6167
urdaibayc.com (hub Worker)   ──/.well-known/matrix/*─────────────────▶ delegates @user:urdaibayc.com to matrix.urdaibayc.com
```

## First-time home server setup

1. Create persistent storage:
   ```sh
   sudo mkdir -p /srv/matrix/data
   sudo chown -R "$USER:$USER" /srv/matrix
   ```
2. Create a Cloudflare Tunnel in Zero Trust → **Networks → Tunnels** routing `matrix.urdaibayc.com` → `http://caddy:8080`.
3. Copy `.env.example` to `/opt/matrix_service/.env` and set `WEBHOOK_SECRET` and `CLOUDFLARE_TUNNEL_TOKEN`.
4. Start the stack (`podman compose up -d --build`), create your user + bot account using Continuwuity's admin room / temporary registration token, then copy the bot's `MATRIX_ACCESS_TOKEN` and target `MATRIX_ROOM_ID` into `.env` and restart `notifier`.
5. To enable `@cosme:urdaibayc.com` discovery from `urdaibayc.com`, add `"MATRIX_HOMESERVER": "matrix.urdaibayc.com"` to `hub/wrangler.jsonc` `vars` and push `hub`.

## CI / Deploy

- **Pull requests:** runs `notifier` pytest suite, validates `compose.yml` + `Caddyfile`, and builds the `notifier` container image.
- **Push to `main`:** joins Tailscale via `tailscale/github-action` (`tag:ci`) and deploys to your home server over SSH once `TS_OAUTH_CLIENT_ID`, `TS_OAUTH_SECRET`, `VPS_HOST`, `VPS_USER`, and `VPS_SSH_KEY` are configured in the `production` GitHub environment.
