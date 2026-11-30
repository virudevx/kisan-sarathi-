# Kisan Saathi

**AI-Powered Farmer Grievance Assistant** (Marathi, Hindi, English) — voice-first and WhatsApp-first.

> **Honesty Rule:** Registering a complaint with Kisan Saathi creates an internal record (`KS-YYYY-NNNNNN`) only. It is **never** presented as an official government submission until an authorised admin records a real `official_ref` and marks `verified=true` (enforced in the service layer, API, UI, and PostgreSQL/SQLite DB constraints + triggers).

---

## Architecture Overview

- **Channels**:
  - **Voice Call (`WS /ws/voice`)**: Twilio Media Streams / Exotel Voicebot WebSocket with mu-law RMS VAD (~500 ms silence), TTS barge-in (`clear`), slow-turn filler audio (`> 2.5 s`), and digit-grouped complaint code readout.
  - **Browser Voice Fallback (`GET /call`, `POST /api/webcall/turn`)**: `MediaRecorder` web widget hitting the exact same conversation engine and DB (no telecom KYC needed).
  - **WhatsApp (`GET/POST /webhooks/whatsapp`, `/webhooks/whatsapp/twilio`)**: Signature verification (`X-Hub-Signature-256`), message deduplication, 24 h / `REGISTERED` conversation rollover, text, voice notes (OGG/Opus -> 16 kHz WAV -> STT), and image/PDF evidence uploads to S3/MinIO.
- **Conversation Engine (`backend/engine/`)**: Tool-calling slot-filling state machine (`GREETING -> UNDERSTAND -> CATEGORY_FOLLOWUPS -> EVIDENCE -> CONFIRM -> REGISTERED | TRACKING`), YAML-driven schemas (`config/categories/*.yaml`), official routing KB (`config/routing.yaml`), prompt-injection & abuse guardrails, <= 2-sentence voice replies, and factual formal draft generation (`services/docs.py`).
- **Admin Console (`admin-ui/`)**: React + Vite + Tailwind SPA with JWT login, urgency-prioritized filtering/search, signed evidence links, conversation transcripts, status timeline, and verified status-update enforcement.

---

## STT Provider Choice & How Wispr Flow Was Used

- **Runtime STT behind `STTProvider` (`backend/providers/stt_openai.py`)**: Wispr Flow is a desktop voice-dictation tool rather than a server-side telephony STT API, so the backend places speech-to-text behind the `STTProvider` interface. Supported adapters: `mock` (offline deterministic tests), `openai` (OpenAI Whisper), and `groq` (`whisper-large-v3`), conditioned with an agricultural glossary (`config/stt_glossary.txt`) and evaluated with `scripts/eval_stt.py` (WER & latency per language). Sarvam Saarika or Deepgram can be swapped in via `STT_PROVIDER`.
- **Development with Wispr Flow**: Wispr Flow was used during the build window for voice dictation of prompts, Marathi/Hindi test utterances, and documentation.

---

## Quick Start

### 1. Docker Compose (Full Stack: Postgres 16 + MinIO + FastAPI + Admin UI)
```bash
cp .env.example .env
docker compose up --build
```
Then apply migrations and optionally seed demo data (3 farmers, 8 complaints across all 5 categories):
```bash
docker compose exec api alembic upgrade head
docker compose exec api python ../scripts/seed_demo.py
```
- Admin UI: `http://localhost:5173` (or `http://localhost:8000/` when `admin-ui/dist` is built)
- Browser Call Widget: `http://localhost:8000/call`
- Health Check: `http://localhost:8000/health` (`{"status":"ok","db":"ok","storage":"ok"}`)
- MinIO Console: `http://localhost:9001`

### 2. Local Development (SQLite, No Docker Required)
From `backend/`:
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL="sqlite:///./local_dev.db"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe ..\scripts\seed_demo.py --skip-storage
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
```

---

## Environment Variables

See [.env.example](.env.example) for the complete list:
- **Core & DB**: `APP_ENV`, `SECRET_KEY`, `DATABASE_URL`, `POSTGRES_*`
- **Object Storage**: `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET_NAME`, `S3_REGION`, `S3_USE_SSL`
- **Providers (`mock` by default)**: `STT_PROVIDER`, `TTS_PROVIDER`, `LLM_PROVIDER`, `VISION_PROVIDER`, `MESSAGING_PROVIDER`, `TELEPHONY_PROVIDER`
- **External Keys**: `OPENAI_API_KEY`, `GROQ_API_KEY`, `SARVAM_API_KEY`, `WHATSAPP_*`, `TWILIO_*`, `EXOTEL_*`
- **Admin & Security**: `ADMIN_BOOTSTRAP_EMAIL`, `ADMIN_BOOTSTRAP_PASSWORD`, `CORS_ALLOWED_ORIGINS`, `MAX_REQUEST_BODY_BYTES`, `RATE_LIMIT_PER_MINUTE`

---

## Testing & Verification Commands

- **Backend tests (offline, mock providers only)**:
  ```bash
  cd backend && pytest -v
  ```
- **Admin UI build & status-form rule tests**:
  ```bash
  cd admin-ui && npm install && npm run build && node --test tests/statusRules.test.mjs
  ```
- **CLI chat simulator**:
  ```bash
  python scripts/simulate_chat.py
  ```
- **WhatsApp webhook simulator**:
  ```bash
  python scripts/simulate_whatsapp.py --type text --content "माझ्या सोयाबीन बियाण्याची उगवण झाली नाही"
  ```
- **STT evaluation (WER & latency)**:
  ```bash
  python scripts/eval_stt.py --provider mock
  ```

---

## Honest List of Current Limitations

1. **Live `LLMProvider` adapter not yet wired**: `get_llm_provider()` currently instantiates `MockLLMProvider` (`LLM_PROVIDER=mock`). Real multi-turn AI calls require adding an Anthropic/OpenAI adapter class behind `LLMProvider` in `backend/providers/`.
2. **Official portal submission is manual-verified only**: Kisan Saathi does not auto-submit or scrape PMFBY/PM-KISAN/CPGRAMS/Aaple Sarkar portals; staff must file externally and enter a real `official_ref` + `verified=true` in the Admin Console.
3. **Priority 2 & Priority 3 features not yet implemented**: Multimodal Vision extraction (`VisionProvider` real adapter), WeasyPrint Devanagari PDF export, proactive WhatsApp template notifications outside the 24 h window, and Recharts dashboard analytics remain in P2/P3.
4. **Routing KB verification**: Official URLs and helplines in `config/routing.yaml` carry `last_verified: 2026-11-28` and should be re-checked against live portals before public rollout.
5. **In-memory rate limiting**: `SlidingWindowRateLimiter` in `backend/app/security.py` is per-process in-memory; multi-worker production deployments should back it with Redis.
