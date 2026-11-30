# Kisan Saathi — Heritage Farmstead Redesign Report

**Completed:** 2026-11-30  
**Theme Source:** `stitch_kisan_saathi_rustic_redesign/` (`DESIGN.md`, `screen.png`, `code.html`)  
**Scope:** Visual & responsive UI redesign across Home (`/`), Report Grievance (`#report-interactive`), Track Status (`/track`), Web Voice Call (`/call.html` & `/call`), and Staff Admin (`/admin`). Zero backend, database, or rule-engine logic changes.

---

## 1. Files Created & Modified

### Design Tokens, Styles & Entry
- **Created:** `admin-ui/public/assets/tokens.css` — Single canonical CSS custom-property token file (RGB triples + resolved tokens for Heritage Farmstead colors, `Domine` + `Source Sans 3` + Devanagari font stacks, spacing, radii, shadows).
- **Modified:** `admin-ui/tailwind.config.js` — Mapped semantic color, font, shadow, and spacing utilities to `var(--ks-...)` RGB tokens.
- **Modified:** `admin-ui/index.html` — Non-blocking Google Fonts (`Domine`, `Source Sans 3`, `Noto Sans Devanagari`, `Noto Serif Devanagari`), responsive hero image preloads with `fetchpriority="high"`.
- **Modified:** `admin-ui/src/main.jsx` — Imports `../public/assets/tokens.css` directly into Vite's CSS bundle for Home/Track/Admin while keeping `tokens.css` available at `/assets/tokens.css` for standalone `/call.html`.
- **Modified:** `admin-ui/src/index.css` — Reusable Heritage button/input/card primitives, accessible `:focus-visible` outlines, 44px+ touch targets, and `@media (prefers-reduced-motion: reduce)`.

### Optimized Assets & Attributions
- **Created:** `assets/ATTRIBUTIONS.md`
- **Created (both `assets/images/` & `admin-ui/public/assets/images/`):**
  - `hero-farmer.webp` — `1280×714`, `131,050 B` (`128.0 KB`)
  - `hero-farmer-mobile.webp` — `640×357`, `43,170 B` (`42.2 KB`)
  - `heritage-seal.webp` — `192×192`, `10,234 B` (`10.0 KB`)
  - `voice-farmer.webp` — `512×279`, `35,678 B` (`34.8 KB`, lazy-loaded)

### React Components, i18n & Standalone Call Widget
- **Created:** `admin-ui/src/components/Icons.jsx` — Lightweight inline SVGs (5 custom Stitch woodcut category etchings + UI/nav icons) avoiding ~300 KB external icon font loading.
- **Created:** `admin-ui/src/components/StatusBadge.jsx` — Renders urgency/status badges alongside explicit **Internal** vs **Verified Official** tier tags.
- **Created:** `admin-ui/src/components/Layout.jsx` — Shared sticky `HeaderNav` (with persistent `EN / हिन्दी / मराठी` switcher visible across `375px–1280px` and mobile hamburger menu) and dark espresso `SiteFooter`.
- **Created:** `admin-ui/src/components/FarmerHome.jsx` — Redesigned Home + Interactive Report Grievance workbench (`AI Chat, Voice & Photo` + `Register on Behalf`), Honesty Guarantee ribbon (`#honesty-guarantee`), 5-category clickable catalog, 3-step How It Works, 3 Omnichannel cards, and 7-stage Transparent Redressal Pipeline.
- **Created:** `admin-ui/src/components/TrackComplaintPage.jsx` — Archival lookup ledger showing truthful empty/help state or real API result (`GET /api/complaints/{code}?phone=...`) with Internal vs Verified Official badges, stage ladder, and official department channels.
- **Created:** `admin-ui/src/components/AdminSection.jsx` — Heritage login card (`LoginPage`), live-metric ledger queue (`AdminSection`), and full dossier verification workspace (`ComplaintDetail`) preserving signed evidence links, transcript, slots, formal draft, strict `official_ref` + `verified` checkbox enforcement, and status timeline.
- **Modified:** `admin-ui/src/App.jsx` — Route wrapper with lazy-loaded `TrackComplaintPage` and `AdminSection`.
- **Modified:** `admin-ui/src/statusRules.js` — Added `isOfficialStatus()` and updated badge tokens for WCAG AA Heritage Farmstead contrast while preserving all validation logic.
- **Modified:** `admin-ui/src/i18n.js` — Added complete `en`, `hi`, and `mr` translations for all new sections while preserving 100% of existing keys.
- **Modified:** `admin-ui/public/call.html` — Full Heritage Farmstead redesign linked to `/assets/tokens.css`, preserving all existing DOM IDs, `"Call Kisan Saathi"`, `"MediaRecorder"`, WebSpeech continuous deduplication, TTS playback, WhatsApp sidebar (`/api/public/config`), 3-language mic guide, and EN/HI/MR persistence.
- **Created:** `docs/redesign_plan.md` & `docs/redesign_report.md`.

---

## 2. WCAG AA Contrast Adjustments Applied
1. **`--ks-on-secondary-container` (Mustard button/pill text):** Darkened from `#755e00` (`4.59:1` on `#fdda6a`) to Roasted Ink `#3e342d` (`8.89:1`).
2. **`--ks-on-primary-container` (Terracotta CTA text):** Lightened from `#ffddd8` (`4.54:1` on `#a8483a`) to `#ffffff` (`5.75:1`).
3. **Hero `"EN / हि / म"` badge inside Speak CTA:** Changed from translucent `bg-white/20` (`3.87:1` flagged by Lighthouse) to `bg-charcoal/85 border border-white/25 text-white` (> `11:1`).
4. **Borders vs Text:** Restricted `--ks-outline` (`#89726e`, `4.26:1`) to borders/lines; secondary text uses `--ks-on-surface-variant` (`#56423f`, `8.90:1`).

---

## 3. Stitch Elements Omitted, Wired Dynamically, or Adapted
- **Hardcoded dial-in numbers (`+91 98765 43210`) & WhatsApp numbers:** Bound dynamically to `GET /api/public/config` (`tel_url`, `call_number`, `whatsapp_url`, `whatsapp_sandbox_join_url`). Dialer button renders only when configured.
- **Third `"New Complaint Form"` tab in `#report-interactive`:** Kept the two functional tabs (`AI Chat, Voice & Photo`, `Register on Behalf (Direct Form)`) and the functional `"New Complaint"` reset button (`startNewConversation`).
- **Hardcoded chat location badge (`Yavatmal, MH`):** Omitted so farmers are not shown a false hardcoded district.
- **Mock Track Status farmer dossier (`KS-2026-000842`, `"Shri Rameshwar Vitthalrao Patil"`, `"6 Photos • 1 Audio"`, `"Dr. S. Kulkarni"`, `"Agronomic_Report_Lot88194.pdf"`, `"Forgot Tracking Code?"`, `"Voice SMS Lookup"`):** Omitted/replaced with truthful instructional guidance before lookup and strict real `GET /api/complaints/{code}` fields after lookup.
- **Voice Call telemetry (`"1,482 calls"`, `"98.4% Vernacular Recognition Accuracy"`) & `"Test Audio"` button:** Replaced with descriptive multilingual copy; preserved interactive transcript `#log`, stage/latency readout `#status`, `#regBox`, `#errorBox`, and `<audio id="player">` omitted by Stitch.
- **Staff Admin mock table (`"14 / 29 / 118"` stats, `District` dropdown, `Export Ledger`, pagination, inline row thumbnails):** KPI counters compute from real loaded queue items; filters wire to real backend query params (`status`, `category`, `urgency`, `search`); added full redesigned `LoginPage` and `ComplaintDetail` (no Stitch screen existed for either).
- **Footer links (`Privacy Policy`, `Terms of Service`, `Citizen Support Desk`):** Replaced dead `#` links with an inline localized Transparency Notice block and real helpline/WhatsApp info.

---

## 4. Test, Flow & Lighthouse Results

### Automated Suites (Run After Final Code Edit & Build)
- **Frontend Unit Tests (`admin-ui/`, `node --test tests/*.mjs`):** **9 / 9 passed** (0 failed, 0 selector changes needed; covers EN/HI/MR key completeness, `combineSpeechSegments`, and `validateStatusUpdate`).
- **Frontend Production Build (`npm run build` in `admin-ui/`):** Succeeded (`dist/index.html`, `dist/assets/index-D3cl6GpF.js` 82.99 KB gzip, code-split chunks `TrackComplaintPage` 3.53 KB gzip & `AdminSection` 5.77 KB gzip, `dist/assets/index-7E9Anvbe.css` 7.49 KB gzip).
- **Backend Pytest Suite (`backend/`, `.\.venv\Scripts\python.exe -m pytest -q`):** **117 / 117 passed** (50.28s, including `/call` widget assertions in `test_voice_and_webcall.py`).

### Lighthouse Audit (`http://127.0.0.1:8001/` Home, Post-Final Build)
- **Mobile Preset (Default Emulated Moto G Power / Slow 4G):**
  - **Performance:** **90 / 100** (target `85+`) — FCP `1.1 s`, Speed Index `1.9 s`, TBT `130 ms`, CLS `0.02`
  - **Accessibility:** **100 / 100**
- **Desktop Preset:**
  - **Performance:** **100 / 100** — FCP `0.2 s`, LCP `0.7 s`, TBT `0 ms`, CLS `0.004`
  - **Accessibility:** **100 / 100**

### Interactive Browser Verification Summary (`http://127.0.0.1:8001/`)
- **(1) Complaint by Typing:** Submitted `"My soybean seeds from Krishi Kendra did not germinate"` on Home (`+919822990011`); verified stage `GREETING -> CATEGORY_FOLLOWUPS` and assistant reply `"What is your full name?"`.
- **(2) Photo Upload:** Uploaded `seed_bill.png` via both chat `Photo / PDF` (`[Attached: seed_bill.png]` + follow-up reply) and Direct Form (`KS-2026-000012` registered).
- **(3) Speak Control:** Clicking **Speak** toggled cleanly to `Stop Mic` (and on `/call.html` toggled dial to `Live` / `Stop & Send`), then handled headless mic cleanly with localized alert and zero crash.
- **(4) Language Switch Persistence:** Switched between `EN`, `हिन्दी`, and `मराठी` across Home, Track Status, `/call.html`, and Staff Admin; `localStorage.ks_ui_lang` persisted across navigations.
- **(5) Track Status Lookup:** Verified internal lookup (`KS-2026-000012`) showing `Internal` tag + amber notice and official lookup (`KS-2026-000008`) showing `Verified Official` green badge + `PMFBY-AHM-2026-773`.
- **(6) Web Voice Call (`/call.html`):** Verified dial toggle, `#resetBtn` reset, WhatsApp sidebar (`+15551789833`), localized banners, and zero overflow.
- **(7) Staff Admin Login & Status Update:** Logged in (`admin@kisansaathi.local`), inspected `KS-2026-000012` with signed-URL `seed_bill.png` preview, verified `SUBMITTED_OFFICIAL` requires `official_ref` + verification checkbox, and transitioned status to `READY_FOR_SUBMISSION` confirming updated timeline entry.
- **Responsive Overflow Check (`375px`, `768px`, `1280px`):** `0 px` horizontal page overflow across all 4 pages in EN, HI, and MR; Hero + Honesty Guarantee banner verified above the fold at `1280×800` (`bottom: 652.5 px`) and `375×812` (`bottom: 563.1 px`).

---

## 5. Saved Screenshots (Artifacts Index)

All verified multi-width screenshots are stored under the conversation artifact directory (`redesign_screenshots/`):
- **Home (`/`):** `home_1280_en.png`, `home_1280_en_chat_upload.png`, `home_1280_en_direct_form.png`, `home_1280_en_trust_footer.png`, `home_768_hi.png`, `home_375_mr.png`, `home_375_mr_chat.png`
- **Track Status (`/track`):** `track_1280_en_internal.png`, `track_1280_en_official.png`, `track_768_hi.png`, `track_375_mr.png`
- **Web Voice Call (`/call.html`):** `call_1280_en.png`, `call_1280_en_live.png`, `call_768_hi.png`, `call_375_mr.png`
- **Staff Admin (`/admin`):** `admin_login_1280_en.png`, `admin_login_375_en.png`, `admin_1280_en.png`, `admin_768_hi.png`, `admin_375_mr.png`, `admin_detail_1280_en_initial.png`, `admin_detail_1280_en_updated.png`
