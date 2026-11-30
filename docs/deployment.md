# Deployment Guide (Docker Compose + HTTPS + Uptime Monitoring)

Kisan Saathi is packaged as a 4-service Docker Compose stack (`db`, `minio`, `api`, `admin-ui`) designed for Render, Railway, Fly.io, or an Ubuntu VPS behind HTTPS.

## 1. Environment Setup
1. Copy `.env.example` to `.env` and set strong production values:
   - `APP_ENV=production`, `DEBUG=false`
   - `SECRET_KEY=<32+ random bytes>`
   - `POSTGRES_PASSWORD`, `DATABASE_URL`
   - `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_ENDPOINT_URL` (MinIO or AWS S3/R2)
   - `ADMIN_BOOTSTRAP_EMAIL`, `ADMIN_BOOTSTRAP_PASSWORD`
   - `CORS_ALLOWED_ORIGINS=https://your-domain.example`
   - Provider flags & keys (`STT_PROVIDER`, `TTS_PROVIDER`, `LLM_PROVIDER`, `MESSAGING_PROVIDER`, `TELEPHONY_PROVIDER`)

## 2. Build, Migrate, and Seed on VPS / Docker Host
```bash
docker compose up -d --build
docker compose exec api alembic upgrade head
docker compose exec api python ../scripts/seed_demo.py
```

## 3. HTTPS & Webhook URLs
Terminate TLS at your platform router (Render/Railway/Fly) or Nginx/Caddy reverse proxy in front of `admin-ui` (port `80`, which already proxies `/api/`, `/webhooks/`, `/ws/`, `/health`, and `/call` to `api:8000`):
- **Health check (for UptimeRobot / BetterStack 5-min ping):** `GET https://<live-domain>/health` -> expects HTTP `200` `{"status":"ok","db":"ok","storage":"ok"}`
- **Admin UI:** `https://<live-domain>/`
- **Browser Voice Fallback:** `https://<live-domain>/call`
- **Meta WhatsApp Webhook:** `https://<live-domain>/webhooks/whatsapp` (with `WHATSAPP_VERIFY_TOKEN` and `WHATSAPP_APP_SECRET`)
- **Twilio WhatsApp Webhook:** `https://<live-domain>/webhooks/whatsapp/twilio`
- **Twilio / Exotel Media Stream:** `wss://<live-domain>/ws/voice?caller_id={{From}}&lang=mr`

## 4. Mobile Data Verification Checklist
- [ ] Open `https://<live-domain>/health` from a phone on mobile data (Wi-Fi off): returns `200 ok`.
- [ ] Open `https://<live-domain>/` on phone: sign in with bootstrap admin credentials, inspect a seeded complaint and signed evidence link.
- [ ] Open `https://<live-domain>/call` on phone: record a test turn and verify `POST /api/webcall/turn` returns `200`.
