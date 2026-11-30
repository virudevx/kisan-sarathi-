# Kisan Saathi — 4-Minute Demo Script

## 0:00 – 0:25 | The Problem & Core Promise
- **Story:** Ramesh, a soybean farmer in Latur, suffered hailstorm crop loss and missed his PM-KISAN installment. Government portals (`pmfby.gov.in`, `pgportal.gov.in`) are English-heavy, form-heavy, and confusing on a basic smartphone.
- **Core Promise:** Every farmer can report a problem simply by **speaking on a phone call** or **sending a WhatsApp message** in Marathi, Hindi, or English.

## 0:25 – 1:40 | Voice Call in Marathi (Crop Insurance)
- **Primary path:** Call the configured Twilio/Exotel number (`WS /ws/voice`).
- **Fallback path (zero telecom dependency):** Open `https://<live-url>/call` on a mobile phone.
- **Flow:**
  1. Kisan Saathi greets in Marathi/Hindi/English and locks onto Marathi on the first utterance.
  2. Farmer describes hailstorm damage to soybean (`CROP_INSURANCE`, flagged `HIGH` urgency).
  3. Assistant asks concise category-specific follow-ups (1 question per turn, <=2 sentences: crop, season, loss date).
  4. Assistant reads back the summary, confirms `yes`, speaks the complaint code (`KS-2026-000001`) slowly in digit groups, and states clearly: *"Registered with Kisan Saathi only — not yet submitted to the government"* plus PMFBY helpline `14447`.

## 1:40 – 2:40 | WhatsApp Voice Note + Seed Packet Photo
- Send a Marathi voice note (or run `scripts/simulate_whatsapp.py --type audio`) about non-germinating soybean seeds (`SEED_FERTILIZER`).
- Send a photo of the seed packet / cash memo; Kisan Saathi stores it privately in MinIO/S3 under `evidence/...` and attaches it to the complaint.
- Receive the structured WhatsApp reply with `KS-YYYY-NNNNNN`, District Agriculture Officer routing, required documents, and internal-only disclaimer.

## 2:40 – 3:30 | Admin Dashboard Review & Verified Status Update
- Open `https://<live-url>/` and sign in to the Admin Console.
- Show `HIGH` urgency complaints sorted at the top, open the `CROP_INSURANCE` complaint detail:
  - Structured slots, formal Marathi + English draft, signed photo evidence link, conversation transcript, and status timeline.
- Demonstrate the **Honesty Rule** on the status update form:
  - Trying to set `SUBMITTED_OFFICIAL` without `official_ref` or the `Verified` checkbox is blocked in both UI and API/DB.
  - Enter a real `official_ref` (e.g. `PMFBY-2026-8801`), check `Verified`, and submit.

## 3:30 – 4:00 | Tracking by Code & Closing
- Query `GET /api/complaints/KS-2026-000001?phone=%2B919822000101` (or ask via WhatsApp):
  - Show that internal registrations always display *"Registered with Kisan Saathi, not yet submitted to the government"*, while verified official updates show the recorded `official_ref`.
- Close with the core promise and roadmap (P2 PDF export, Vision extraction, notifications; P3 official portal adapters).
