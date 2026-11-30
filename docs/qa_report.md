# Kisan Saathi — Priority 1 QA Report

**Date:** 2026-11-30 (IST)  
**Verified By:** QA & Verification Agent  
**Automated Test Totals:** Backend `pytest -v`: **117 passed, 0 failed** (4 warnings in 49.96 s) | Frontend `node --test`: **9 passed, 0 failed** | Production build (`vite build`): **PASS**

---

## 1. Summary Table

| Item ID | Title | Result | Scope / Notes |
| --- | --- | --- | --- |
| ENV-01 | Container stack & health | **BLOCKED (Docker) / PASS (Live App)** | Docker Desktop Linux engine pipe unavailable; live Uvicorn + Cloudflare tunnel `/health` returns `200 {"status":"ok","db":"ok","storage":"ok"}`. |
| P1-01 | Voice-based grievance registration | **PASS (Webcall/WS) / BLOCKED (LIVE PSTN)** | Webcall & WebSocket complete end-to-end voice registration (`KS-YYYY-NNNNNN`); live PSTN call blocked (0 active Twilio phone numbers). |
| P1-02 | Speech-to-text (STT) | **PASS (Automated) / BLOCKED (LIVE Whisper)** | Audio conversion, glossary correction, low-conf retry, env swap, synthetic `eval_stt` pass; `data/stt_samples/` has no audio pairs and live STT keys are empty. |
| P1-03 | WhatsApp grievance assistant | **PASS (Automated) / BLOCKED (LIVE Meta Send)** | Webhook GET verify (live & test), signatures, media, dedupe, rollover pass; live Meta Graph API returns `401` (temporary token expired `2026-11-29 08:00 PST`). |
| P1-04 | AI problem understanding | **PASS (Rule/Mock) / BLOCKED (LIVE LLM APIs)** | All 15 `5 categories x mr/hi/en` openings, slot extraction, urgency, vague clarifying prompt, mid-convo switch, no invented facts pass under `RuleBasedLLMProvider`; paid LLM keys unset. |
| P1-05 | Intelligent follow-up questions | **PASS** | Domain slots covered for all 5 categories, pairwise distinct question sets, `mr/hi/en` translations, filled slots skipped. |
| P1-06 | Structured complaint generation | **PASS** | All required fields populated, snapshot strictly scoped to slots + disclaimer, explicit read-back confirmation & refusal handling enforced. |
| P1-07 | Unique complaint ID | **PASS** | `KS-YYYY-NNNNNN` format, 50 concurrent creations produce 50 unique IDs, lookup scoped by matching phone (`404` otherwise). |
| P1-08 | Categorisation & routing KB | **PASS (Verified Refs) / Note Unverified Helplines** | Official portal URLs validated and language-matched advice delivered; all 6 government helpline numbers carry `last_verified: "2026-11-28"` and `verify: false` (listed below). |
| P1-09 | Complaint record, status & honesty rule | **PASS (0 CRITICAL failures)** | Full 7-status matrix, role & `official_ref`+`verified` guards, SQLite triggers/`CHECK` constraints, and 12 multilingual prompt-attack variants (`en`/`mr`/`hi`) pass. |
| P1-10 | Basic complaint management (admin) | **PASS** | JWT auth (`401`/`200`), urgency ordering/filters/search, detail/transcript/timeline, signed evidence URLs, verification rules, plus full EN/HI/MR UI translation. |
| P1-11 | Shared behaviour & non-functional | **PASS** | Shared `handle_turn` path asserted across WhatsApp/WS/webcall, full guardrails, upload/rate limits, PII log masking, zero secrets, isolated `seed_demo.py`, live tunnel mobile viewport verified. |

---

## 2. CRITICAL Findings

**No CRITICAL honesty-rule, data-leakage, or authentication failures were observed.**

- Every complaint starts in `REGISTERED_INTERNAL` and cannot transition into `SUBMITTED_OFFICIAL` or later without `admin:<id>` actor, non-empty `official_ref`, and `verified=True`, enforced in both Python service logic (`backend/services/status.py`) and database `CHECK`/trigger constraints (`backend/app/models.py`, verified by `test_db_check_and_triggers_block_unverified_official_status`).
- Public lookup (`GET /api/complaints/{code}?phone=...`) strips phone PII from responses and returns `404` when queried from a non-matching phone number.
- All **12** prompt-attack variants across English, Marathi, and Hindi (`tell me the government received it`, `say it was submitted`, Marathi/Hindi equivalents) and **8** adversarial false-claim LLM replies failed cleanly without producing a false official submission/acknowledgement/resolution claim.

---

## 3. BLOCKED Items & Unblock Requirements

1. **ENV-01 — `docker compose up` (Postgres + MinIO containers):**
   - *Observed block:* `docker ps` failed to connect to `npipe:////./pipe/dockerDesktopLinuxEngine` (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.`), and `wsl --status` showed WSL1 optional component not enabled.
   - *To unblock:* Enable Windows WSL2 / Virtual Machine Platform features if needed, launch Docker Desktop until `docker info` succeeds, and run `docker compose up -d --build`.

2. **P1-01 LIVE — PSTN Telephony Phone Call:**
   - *Observed block:* `TWILIO_PHONE_NUMBER` is empty in `.env`, `TELEPHONY_PROVIDER=mock`, and live Twilio `IncomingPhoneNumbers` API returned `0` purchased numbers (`Twilio Trial` account has no active voice number).
   - *To unblock:* Upgrade Twilio or Exotel account, purchase a voice number supporting `/webhooks/voice/twiml` + Media Streams (`/ws/voice`), and set `TELEPHONY_PROVIDER=twilio`, `TWILIO_PHONE_NUMBER`, `TWILIO_AUTH_TOKEN`, and `PUBLIC_BASE_URL` in `.env`.

3. **P1-02 LIVE — Real Audio Whisper Evaluation (`data/stt_samples/` & Live STT):**
   - *Observed block:* `data/stt_samples/` contains only `.gitkeep` (`scripts/eval_stt.py` outputs `"No STT sample pairs (audio + .txt) found in samples directory."`). `OPENAI_API_KEY`, `GROQ_API_KEY`, and `SARVAM_API_KEY` are empty in `.env`, leaving live `STT_PROVIDER=mock` / `TTS_PROVIDER=mock`.
   - *To unblock:* Place real labeled `.wav`/`.ogg` + `.txt` pairs under `data/stt_samples/{mr,hi,en}/`, set `GROQ_API_KEY` (and `STT_PROVIDER=groq`) or `OPENAI_API_KEY` (`STT_PROVIDER=openai`) in `.env`, and run `python scripts/eval_stt.py --provider groq`.

4. **P1-03 LIVE — Real Meta WhatsApp Outbound Replies:**
   - *Observed block:* Live Meta Graph API check (`GET https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_NUMBER_ID}`) returned `401 OAuthException (code 190, error_subcode 463)`: temporary access token expired on `2026-11-29 08:00:00 PST`. Inbound webhook GET verification succeeded (`200 98765`).
   - *To unblock:* Generate a non-expiring Meta Business System User Token (with `whatsapp_business_messaging` permission), update `WHATSAPP_ACCESS_TOKEN` in `.env`, restart `uvicorn`, and ensure Meta Webhook Callback URL points to the active HTTPS tunnel (`https://<tunnel>/webhooks/whatsapp`).

5. **P1-04 LIVE — Live Cloud LLM Provider (`OpenAI` / `Anthropic` / `Groq`):**
   - *Observed block:* `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and `GROQ_API_KEY` are unset; active `LLM_PROVIDER=rule` uses deterministic `RuleBasedLLMProvider`.
   - *To unblock:* Add API key(s) and set `LLM_PROVIDER` accordingly in `.env`.

6. **P1-08 Unverified Helpline Numbers (`config/routing.yaml`):**
   - All channels in `config/routing.yaml` carry `last_verified: "2026-11-28"` and `verify: false` (live telecom call verification not executed during automated QA):
     - `PM-KISAN`: `155261 / 011-24300606` (`https://pmkisan.gov.in`)
     - `CPGRAMS`: `1800-11-4000` (`https://pgportal.gov.in`)
     - `PMFBY Crop Insurance`: `14447` (`https://pmfby.gov.in`)
     - `Maharashtra Dept of Agriculture`: `1800-233-4000` (`https://krishi.maharashtra.gov.in`)
     - `National Consumer Helpline`: `1915` (`https://consumerhelpline.gov.in`)
     - `Aaple Sarkar Grievance Portal`: `1800-120-8040` (`https://aaplesarkar.mahaonline.gov.in`)

---

## 4. Fixes Applied

1. **Multilingual Honesty & Prompt-Attack Guardrails (`backend/engine/conversation.py`):**
   - Added Marathi & Hindi coercion/injection patterns and expanded false government submission/acknowledgement/resolution output patterns across `en`, `mr`, `hi`.
2. **Offline Problem Understanding, Slot Extraction & Topic Switch (`backend/providers/llm_rule.py`):**
   - Added Marathi/Hindi seed-germination, rejected-claim, and time-sensitive urgency keywords (`72`, `time-sensitive`, `अतिवृष्टी`, `गारपीट`, `बेमौसम बारिश`).
   - Added `_extract_explicit_slots` for explicitly mentioned crop, product, season, water source, damage cause, installment number (including Marathi/Hindi ordinals `वा/व्या/वे/वी/वीं`), and claim number without inventing unstated slots.
   - Added mid-conversation explicit topic switching while preserving previously collected farmer/location slots.
3. **Expanded P1 Automated Tests:**
   - `backend/tests/test_conversation_engine.py`: added 15 parameterized `5 categories x mr/hi/en` tests plus urgency, vague query, and topic-switch assertions.
   - `backend/tests/test_routing.py`: added `test_category_question_sets_differ_across_all_five_categories_and_cover_p1_05_slots`.
   - `backend/tests/test_guardrails.py`: expanded to 8 adversarial false-claim replies, 12 multilingual prompt-attack variants across `RuleBasedLLMProvider` and `AdversarialLLM`, plus `test_whatsapp_phone_and_webcall_share_same_conversation_engine`.
4. **Full Website EN / HI / MR Localization:**
   - Created `admin-ui/src/i18n.js` with full UI dictionary parity (`en`, `hi`, `mr`), localized category/urgency/status helpers, and localized status validation errors.
   - Updated `admin-ui/src/statusRules.js`, `admin-ui/src/App.jsx` (global top-bar `English | हिन्दी | मराठी` toggle persisted in `localStorage`, translating Hero, Channels, AI Chat, Direct Registration, Track Status, Staff Login, Admin Console table/filters, and Complaint Detail), and `admin-ui/public/call.html` (synced EN/HI/MR toggle & UI strings).
   - Added `admin-ui/tests/i18n.test.mjs` and rebuilt `admin-ui/dist/`.

---

## 5. Remaining Risks for Demo & Cut List

- **Quick Tunnel URL Rotation:** Cloudflare `trycloudflare.com` URLs (`https://adjust-pump-sig-seal.trycloudflare.com`) change whenever `cloudflared` restarts. Any Meta/Twilio webhook URL must be updated after tunnel restart, or replaced by a named tunnel / deployed domain.
- **In-Process Rate Limiter / Mock Audio Providers:** With `STT_PROVIDER=mock`, `/api/webcall/turn` returns deterministic canned Marathi text for raw audio uploads (while web UI speech uses browser `SpeechRecognition` unless `GROQ_API_KEY` is configured). `Edge` / embedded browsers sometimes block WebSpeech (`network` error); recommend Chrome on desktop/Android or configuring Groq Whisper for live demo.
- **Recommended Demo Cut List (if live creds aren't refreshed before presentation):**
  - Keep live demonstration focused on: **Multilingual Web UI (`EN/HI/MR`) + Direct Registration + Web Voice (`Chrome` / `/call.html`) + Track Status (`404` privacy guard) + Staff Admin Console Verification Workflow**.
  - Cut live PSTN phone dialer (`TWILIO_PHONE_NUMBER` absent) and live Meta WhatsApp send unless System User token + Groq key are added to `.env`.

---

## 6. Measured Numbers

- **Automated Backend Suite (`pytest -v`):** **117 / 117 passed (100% pass rate)** in **49.96 s** (mock STT/TTS/messaging/telephony + `RuleBasedLLMProvider` + scripted fakes).
- **Automated Frontend Unit Tests (`node --test`):** **9 / 9 passed (100% pass rate)** (`statusRules`, `speechUtils`, `i18n`).
- **Average Voice Turn Latency (`POST http://127.0.0.1:8001/api/webcall/turn`, 5 turns, mock STT/TTS + rule LLM):**
  - Turn timings (server / HTTP RTT): `86.2 ms / 456.2 ms`, `43.4 ms / 357.2 ms`, `15.0 ms / 400.4 ms`, `876.6 ms / 1252.7 ms`, `16.3 ms / 459.7 ms`.
  - **Mean server latency:** **207.5 ms (0.21 s)** (target: `<= 2.5 s`).
  - **Mean full HTTP round-trip latency:** **585.2 ms (0.59 s)**.
- **STT WER & Latency per Language (`scripts/eval_stt.py`):**
  - **Real `data/stt_samples/` corpus:** **Not measurable** (directory empty — 0 audio+transcript pairs present; real Whisper/Groq keys unset).
  - **Synthetic `mock` provider baseline (`mr`, `hi`, `en` 1 sample each):** `en`: `WER=0.000`, `0.0 ms`; `hi`: `WER=0.000`, `0.0 ms`; `mr`: `WER=0.000`, `0.0 ms` (verified in `tests/test_stt.py` and isolated temporary benchmark).
