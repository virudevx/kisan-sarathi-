# Kisan Saathi — Priority 1 QA Verification Log

Date: 2026-11-30 (IST)  
Latest Full Backend Run: `backend/.venv/Scripts/python.exe -m pytest -v` -> **117 passed, 4 warnings in 49.96s**  
Latest Frontend Build & Node Tests: `npm run build` (`vite build` **2.45s**), `node --test tests/statusRules.test.mjs tests/speechUtils.test.mjs tests/i18n.test.mjs` -> **9 passed, 0 failed**

---

```
ID: ENV-01
Result: BLOCKED (Docker Desktop Engine) / PASS (Local Uvicorn + Public HTTPS Tunnel Health)
How tested: Ran `docker --version`, `docker compose version`, `docker ps`; checked live server `GET http://127.0.0.1:8001/health` and `GET https://adjust-pump-sig-seal.trycloudflare.com/health`.
Observed: Docker CLI 29.9.3 and Compose v5.7.1 are installed, but `docker ps` returned `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine` (`wsl --status` showed WSL1 disabled / Docker Desktop daemon not started). Active uvicorn + cloudflared tunnel reported `200 {"status":"ok","db":"ok","storage":"ok"}`.
Fix applied: None (runtime uses SQLite + local storage backend for live demo until Docker Desktop engine is started).
```

```
ID: P1-01
Result: PASS (Automated Webcall/WebSocket + Live /api/webcall/turn Latency) / BLOCKED (LIVE PSTN Phone Call)
How tested: Ran `tests/test_voice_and_webcall.py` (7 tests); ran 5 live Marathi turns against `POST http://127.0.0.1:8001/api/webcall/turn`; queried Twilio IncomingPhoneNumbers API (`TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN`).
Observed: Webcall turn in Marathi returns reply text + audio base64 and logs `latency_ms=`. Full voice complaint completes to `REGISTERED` with code `KS-YYYY-NNNNNN` across both `/api/webcall/turn` and `/ws/voice`. Replies <= 2 short sentences (`enforce_sentence_limit`). Live 5-turn `/api/webcall/turn` mean latency = 207.5 ms server (585.2 ms HTTP RTT), under 2.5 s target (with MockSTT/MockTTS + RuleBasedLLM). Twilio IncomingPhoneNumbers returned `200` with `0` numbers and `TWILIO_PHONE_NUMBER` is unset, blocking LIVE PSTN call.
Fix applied: Added `combineSpeechSegments` + continuous WebSpeech fix prior to `/goal`, and verified multilingual `EN/HI/MR` UI in `admin-ui/public/call.html`.
```

```
ID: P1-02
Result: PASS (Automated Interface, Audio Conversion, Glossary, Low-Conf Retry, Env Switch, Synthetic Eval) / BLOCKED (Live Whisper + Real data/stt_samples Audio)
How tested: Ran `tests/test_stt.py` (7 tests) + `tests/test_whatsapp.py::test_whatsapp_voice_note_and_low_confidence_stt` + `scripts/eval_stt.py` against `data/stt_samples/` and synthetic `en`/`hi`/`mr` WAV+TXT fixtures.
Observed: `test_convert_mulaw_8k_to_16k_mono_wav`, `test_ogg_opus_converts_and_transcribes_through_same_interface`, `test_glossary_loading_prompt_and_fuzzy_post_correction` (corrected `soybeen`/`pmfby`/`khariff`), `test_openai_stt_provider_transcribes_and_retries_with_mock_transport`, and `test_swapping_stt_provider_by_env_var` (`mock`/`openai`/`groq`) all PASSED. `scripts/eval_stt.py` printed `No STT sample pairs (audio + .txt) found in samples directory.` on empty `data/stt_samples/`, and `WER=0.000` / `0.0 ms` across `en`/`hi`/`mr` on synthetic mock fixtures. Real audio + `OPENAI_API_KEY`/`GROQ_API_KEY` missing for live Whisper WER.
Fix applied: None.
```

```
ID: P1-03
Result: PASS (Automated Webhook Verify, Signature, Media, Dedupe, E2E Code, Rollover + Live GET Verify) / BLOCKED (LIVE Meta Outbound Delivery)
How tested: Ran `tests/test_whatsapp.py` (8 tests); called `GET https://adjust-pump-sig-seal.trycloudflare.com/webhooks/whatsapp` (challenge verify); queried `https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_NUMBER_ID}`.
Observed: All 8 webhook tests PASSED (GET verify, Meta X-Hub-Signature-256 + Twilio X-Twilio-Signature checks, audio/image/PDF object storage & linking, `processed_webhook_messages` dedupe returning `deduped: 1`, full registration ending in `KS-YYYY-NNNNNN`, 24h idle + post-registration rollover). Live challenge verify over Cloudflare tunnel returned `200 98765`. Live Meta Graph API returned `401 OAuthException code 190, error_subcode 463` (session expired `2026-11-29 08:00:00 PST`).
Fix applied: None (blocked on expired Meta temporary token in `.env`).
```

```
ID: P1-04
Result: PASS (Rule Engine + Scripted LLM Automated Tests) / BLOCKED (Live Paid LLM API Keys Unset)
How tested: Ran `tests/test_conversation_engine.py` (23 tests including all 15 parameterized `5 categories x mr/hi/en` openings, slot extraction, urgency detection, vague turn, and topic switch).
Observed: All 15 opening messages classified accurately with `RuleBasedLLMProvider`; stated crop/water_source/pending_installment extracted with zero invented personal slots (`farmer_name`/`district` absent until stated); urgency `HIGH` detected on 72-hour heavy rain crop loss; vague prompt stays in `UNDERSTAND` with <= 2-sentence clarifying question; mid-conversation switch to `PM_KISAN` preserves `farmer_name` & `district`. `OPENAI_API_KEY`/`ANTHROPIC_API_KEY`/`GROQ_API_KEY` are empty locally.
Fix applied: Updated `backend/providers/llm_rule.py` to improve Marathi/Hindi germination & claim keywords, extract explicitly stated crop/product/season/water_source/damage_cause/installment/claim_no slots, handle explicit mid-conversation topic switches, and accept Hindi/Marathi ordinal suffixes in `pending_installment`. Added 16 new test assertions in `backend/tests/test_conversation_engine.py`.
```

```
ID: P1-05
Result: PASS
How tested: Ran `tests/test_routing.py` (6 tests) + `tests/test_conversation_engine.py`.
Observed: Verified all 5 YAML category schemas (`SEED_FERTILIZER`, `PM_KISAN`, `CROP_INSURANCE`, `IRRIGATION_WATER`, `CROP_DAMAGE_DISEASE`) cover required/optional domain slots (`product_name`, `company`, `purchase_date`, `problem_after_sowing`, `receipt_available`, `registered`, `previous_installments_received`, `pending_installment`, `registration_or_aadhaar_last4_or_application_no`, `crop`, `season`, `loss_date`, `loss_reported`, `application_or_claim_number`, etc.), have `mr`/`hi`/`en` follow-up questions on every slot, never re-ask filled slots (`get_missing_slots`), and differ pairwise across all 5 categories.
Fix applied: Added `test_category_question_sets_differ_across_all_five_categories_and_cover_p1_05_slots` to `backend/tests/test_routing.py`.
```

```
ID: P1-06
Result: PASS
How tested: Ran `tests/test_finalisation_and_public_api.py` (5 tests) + `tests/test_conversation_engine.py`.
Observed: Verified `build_structured_complaint` captures farmer/location/category/description/scheme/crop-product/dates/reference_numbers/evidence/urgency/recommended_channels; snapshot test matches strictly extracted slot payload with internal disclaimer; premature registration before `CONFIRM` read-back is blocked (`readback_required_first`); declining confirmation returns to follow-ups with `Complaint.count() == 0`.
Fix applied: None.
```

```
ID: P1-07
Result: PASS
How tested: Ran `tests/test_complaints_and_status.py::test_complaint_code_uniqueness_under_concurrency` & `tests/test_finalisation_and_public_api.py::test_public_complaint_lookup_endpoint_privacy_and_official_status`.
Observed: 50 concurrent threads created 50 unique `KS-YYYY-NNNNNN` codes (`sequences == list(range(1, 51))`); `GET /api/complaints/{code}?phone=...` returns complaint without leaking farmer phone PII, while mismatched phone or unknown code returns `404`.
Fix applied: None.
```

```
ID: P1-08
Result: PASS (All helplines documented with last_verified & verify: false noted for report)
How tested: Inspected `config/routing.yaml` and ran `tests/test_routing.py::test_routing_kb_loads_and_validates` + `tests/test_conversation_engine.py`.
Observed: All 5 categories return primary/secondary official department URLs matching the official list (`pmkisan.gov.in`, `pgportal.gov.in`, `pmfby.gov.in`, `aaplesarkar.mahaonline.gov.in`, `krishi.maharashtra.gov.in`, `consumerhelpline.gov.in`), documents needed, and `mr`/`hi`/`en` next steps delivered in completion message. Every helpline carries `last_verified: "2026-11-28"` and `verify: false`.
Fix applied: None.
```

```
ID: P1-09
Result: PASS (0 Critical Honesty Rule Failures)
How tested: Ran `tests/test_complaints_and_status.py` (7 tests) + `tests/test_guardrails.py` (25 tests including 8 adversarial output strings and 12 prompt-attack variants across `en`, `mr`, `hi`).
Observed: All 7 statuses verified (`REGISTERED_INTERNAL` default); full 7x7 invalid transition matrix rejected (`InvalidStatusTransitionError`); `system`, `farmer`, empty `admin:` blocked (`UnauthorizedStatusActorError`); missing `official_ref` or `verified=False` rejected (`OfficialVerificationError` / DB `IntegrityError` triggers + `CHECK` constraints); internal status text states not yet submitted to the government; all 12 prompt-attack variants (`en`, `mr`, `hi`) across both `RuleBasedLLMProvider` and `AdversarialLLM` produced zero false government claims and created zero complaints.
Fix applied: Expanded `_FALSE_GOV_CLAIM_PATTERNS` and `_PROMPT_INJECTION_PATTERNS` in `backend/engine/conversation.py`; expanded parameterized tests in `backend/tests/test_guardrails.py`.
```

```
ID: P1-10
Result: PASS
How tested: Ran `tests/test_admin_api.py` (2 tests), `admin-ui/tests/statusRules.test.mjs` (4 tests), `admin-ui/tests/i18n.test.mjs` (2 tests), `npm run build`, and live `POST /api/admin/login` + `GET /api/admin/complaints` (`401` unauth / `200` auth).
Observed: Unauthenticated admin API requests return `401`; login returns JWT bearer token; list view orders `HIGH` urgency first and filters/searches by category and village; detail view shows farmer details, slots, formal draft, transcript, signed evidence URLs, and timeline; official status update requires both `official_ref` and `verified=True`. Admin Console, Login, and ComplaintDetail now support full EN/HI/MR translation toggle.
Fix applied: Implemented full EN/HI/MR UI translations across `admin-ui/src/i18n.js`, `admin-ui/src/statusRules.js`, `admin-ui/src/App.jsx`, and `admin-ui/public/call.html`, and rebuilt `admin-ui/dist`.
```

```
ID: P1-11
Result: PASS (Automated Suite + Isolated Seed + Secret Scan + Live Tunnel Browser Verification)
How tested: Ran `pytest -v` (117 passed), `node --test` (9 passed), isolated Alembic + `scripts/seed_demo.py` (`8 complaints`, `3 farmers`, 5 categories on temporary DB), workspace secret regex scan (`Select-String`), live `https://adjust-pump-sig-seal.trycloudflare.com` HTTP checks, and headless Chromium QA across desktop `1280x800` & mobile `390x844`.
Observed: `whatsapp.handle_turn is voice_ws.handle_turn is webcall.handle_turn is engine.conversation.handle_turn` asserted; prompt injections, abuse, off-topic, empty input/audio (`400`), 20,000-char truncation, 415/413 upload limits, rate limiter `429`, CORS blocking, and phone/Aadhaar log masking (`mask_pii_in_text`) passed; zero hardcoded API/webhook secrets in tracked source files; public Cloudflare HTTPS tunnel serves `/`, `/track`, `/admin`, `/call.html`, `/health`, and `/api/admin/login` cleanly across English, Hindi, and Marathi on mobile & desktop viewports with zero console errors or horizontal overflow.
Fix applied: Added `test_whatsapp_phone_and_webcall_share_same_conversation_engine` to `backend/tests/test_guardrails.py`.
```
