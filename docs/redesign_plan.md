# Kisan Saathi — UI Redesign & Stitch Merge Plan

**Design Source:** `stitch_kisan_saathi_rustic_redesign/` (Heritage Farmstead theme)  
**Target Frontend:** `admin-ui/` (React 18 + Vite + Tailwind CSS v3 + `public/call.html`)  
**Rule:** Visual design comes from Stitch (`screen.png` visual truth, `code.html` / `DESIGN.md` structure & tokens); all functionality, APIs, routes, tests, and honesty guarantees come from the existing app without modifying backend, database, or engine logic.

---

## 1. Stitch Export Inventory & Screen-to-Route Mapping (Step 1a)

All contents found under `stitch_kisan_saathi_rustic_redesign/` (already extracted):

| Stitch Export Folder | Files Present | Target Route / Component | Match Status & Notes |
|---|---|---|---|
| `heritage_farmstead/` | `DESIGN.md` (10 KB) | Global design system (`public/assets/tokens.css`, `tailwind.config.js`) | Maps directly to CSS variables & Tailwind theme tokens (colors, Domine + Source Sans 3 + Devanagari fallbacks, spacing, radii, button/card styles). |
| `kisan_saathi_circular_heritage_seal/` | `screen.png` (320×320, 47 KB) | Shared Header & Footer brand emblem across all pages (`/`, `/track`, `/admin`, `/call.html`) | Exported brand seal asset (used in `code.html` top nav & footer as circular logo). Needs WebP conversion & placement under `assets/images/` + `admin-ui/public/assets/images/`. |
| `editorial_documentary_photography_of_an_indian_farmer_wearing_traditional_white/` | `screen.png` (1376×768, 1836 KB) | Hero background image on Home (`/`) | Hero photograph referenced by `kisan_saathi_farmer_grievance_redesign/code.html`. Needs WebP conversion (< 200 KB) & placement under `assets/images/` + `admin-ui/public/assets/images/`. |
| `kisan_saathi_farmer_grievance_redesign/` | `screen.png` (510×1600), `code.html` (57 KB) | **Home & Report Grievance (`/`)** -> `FarmerHome` in `admin-ui/src/App.jsx` | Maps to Hero, Honesty Guarantee banner, 5-category showcase cards, 3-step How It Works dark section, 3 Omnichannel cards (Track Status, Web Voice Call, WhatsApp Channel), `#report-interactive` card (AI Chat/Voice/Photo + Register on Behalf + New Complaint), and 6-card Trust Pipeline dark section + Footer. |
| `track_status_kisan_saathi/` | `screen.png` (1600×2952), `code.html` (34 KB) | **Track Status (`/track`)** -> `TrackComplaintPage` in `admin-ui/src/App.jsx` | Maps to Archival header banner, lookup form (Code + Phone), status dossier card, and Internal vs Verified Official badge distinction. **API Gap:** Public API `GET /api/complaints/{code}` returns status summary & channels, NOT mock farmer name/photos/4-step audit timestamps — must show real API data & empty/guide state cleanly without fabricating facts. |
| `web_voice_call_kisan_saathi/` | `screen.png` (1034×1600), `code.html` (33 KB) | **Voice Call (`/call.html` & `/call`)** -> `admin-ui/public/call.html` | Maps to top breadcrumb bar, terminal call card (phone input, language pills synced with global language switcher, circular pulse visualizer & controls, 3-language mic guide), WhatsApp fallback sidebar, and Call Recommendations sidebar. **Missing in Stitch:** Live transcript log (`#log`), stage/latency readout (`#status`), audio playback (`#player`), and registration receipt box (`#regBox`) — must be styled in Heritage Farmstead look and preserved. |
| `staff_admin_kisan_saathi_console/` | `screen.png` (1600×1860), `code.html` (42 KB) | **Staff Admin List (`/admin` when logged in)** -> `AdminSection` in `admin-ui/src/App.jsx` | Maps to Ledger header with live summary counts, search + filter toolbar (`status`, `category`, `urgency`), complaints queue table with Internal vs Verified Official status tags, and divisional guidance cards. **Missing in API:** District dropdown (covered by search), CSV export, audio duration preview in table. |

### Flagged Gaps (Screens Without Match)

1. **Existing pages with NO Stitch screen:**
   - **Admin Login (`LoginPage` inside `/admin`)**: Email & password form (`POST /api/admin/login`). Will be designed in Heritage Farmstead parchment card style.
   - **Staff Complaint Detail & Verification Workspace (`ComplaintDetail` inside `/admin`)**: Stitch drew a lightweight slide-over `#action-drawer`, whereas the real app displays full farmer metadata, collected slots key/value grid, formal draft text, signed-URL evidence gallery (`ev.signed_url`), conversation transcript with STT confidence %, strict status transition form (`official_ref` + `verified` checkbox validation), and chronological `status_events` audit timeline. Will design `ComplaintDetail` in full Heritage Farmstead editorial ledger style preserving every control and validation rule.
2. **Stitch elements with NO matching route or backend endpoint (handled cleanly):**
   - Hero hardcoded toll-free number (`+91 98765 43210`) & Track Status hardcoded dialer (`+91 98765 43210`): Wire dynamically to `/api/public/config` (`call_number` / `tel_url`); only render phone dialer when `publicConfig.call_number` is configured (or show WhatsApp / Web Voice Call instead, never a fake/hardcoded dial-in number!).
   - Footer legal links (`Privacy Policy`, `Terms of Service`, `Citizen Support Desk`): No separate backend routes exist (`main.py` only serves `/`, `/track`, `/admin`, `/call`, `/call.html`). Render clean informational notice or inline modal/tooltip without broken `#` navigation, and list in final report.
   - Report Grievance 3rd tab (`New Complaint Form`): In the existing app, tabs are `"AI Chat, Voice & Photo"` and `"Register on Behalf (Direct Form)"`, plus a separate `"New Complaint"` reset action button. Preserve the two functional tabs + `"New Complaint"` reset button (`startNewConversation`) rather than introducing a duplicate broken tab.
   - Location badge (`Yavatmal, MH`) in `#report-interactive` chat toolbar: Purely visual unless district is known from conversation/form -> omit fake hardcoded district pill so we don't misrepresent farmer location.
   - Track Status `Forgot Tracking Code?` / `Voice SMS Lookup` / hardcoded mock dossier (`KS-2026-000842`, `Batch JS-335`, `Dr. S. Kulkarni`, `6 Photos`, `Agronomic_Report_Lot88194.pdf`): Strictly avoid showing fake farmer or mock official submission claims! Before lookup, show a crisp empty state explaining how to track with `KS-YYYY-NNNNNN` + registered phone; after lookup, render 100% real fields from `GET /api/complaints/{code}`.
   - Voice Call `1,482 calls` / `98.4%` unverified metric + `Test Audio` button: Replace unverified telemetry numbers with localized descriptive copy (honesty rule); wire `Test Audio` to browser speech synthesis / chime test or omit if non-functional.
   - Admin Table `District` dropdown, `Export Ledger` button, table `Audio Log` / `Field Evidences` thumbnails, and pagination buttons: Keep only real backend-supported filters (`status`, `category`, `urgency`, `search`) and live computed counts from fetched `complaints`/`total` (`Total`, `Pending / Internal`, `Verified Official`). Wait: CSV export of loaded table rows is pure client-side (if kept, or omitted if not needed — safer to either wire CSV download of visible table cleanly or omit unbacked controls and list cleanly). Let's keep controls clean and strictly truthful!

---

## 2. Existing Codebase Inventory (Step 1b)

### Stack & Serving Topology
- **Framework:** React 18.3.1 (`admin-ui/src/App.jsx`, `main.jsx`), Vite 5.4.11, Tailwind CSS 3.4.15 + PostCSS. Standalone Web Voice Call page at `admin-ui/public/call.html` (vanilla HTML/CSS/JS).
- **Routing:** Client-side `window.location.pathname` + `history.pushState` in `App.jsx` (`/` -> `home`, `/track` -> `track`, `/admin` -> `admin`), plus static `/call.html` (and FastAPI `/call`). Note `backend/app/main.py` mounts `/assets` -> `admin-ui/dist/assets` and serves `index.html` ONLY for `/`, `/admin`, `/track`. Therefore shared CSS tokens (`tokens.css`) and local image assets MUST reside in `admin-ui/public/assets/` (copied to `dist/assets/` on build, and mirrored/authored alongside `assets/images/` & `assets/ATTRIBUTIONS.md` at repo root).
- **Styling:** Currently inline Tailwind utility classes (`emerald-*`, `slate-*`) in `App.jsx` and inline `<style>` in `public/call.html`. No custom font imports or CSS variables yet.
- **i18n System:** `admin-ui/src/i18n.js` exports `UI_LANGS` (`["en", "hi", "mr"]`), `UI_LANG_LABELS`, `TRANSLATIONS`, `normalizeUiLang`, `getTranslations`, `formatT`, `translateCategory`, `translateStatus`, `translateUrgency`, `getStatusValidationError`. Persisted in `localStorage.ks_ui_lang`. `public/call.html` maintains a parallel `I18N` table sharing `localStorage.ks_ui_lang`.
- **Tests:**
  - Frontend Node tests (`node --test tests/*.mjs` in `admin-ui/`):
    - `admin-ui/tests/i18n.test.mjs` — asserts identical non-empty leaf keys across `en`, `hi`, `mr` (>100 keys) + helper functions. (Currently 2 tests pass)
    - `admin-ui/tests/speechUtils.test.mjs` — tests `combineSpeechSegments()` deduplication for Android Chrome WebSpeech. (Currently 3 tests pass)
    - `admin-ui/tests/statusRules.test.mjs` — tests `validateStatusUpdate()` enforcing `official_ref`, `verified`, and `note` rules across rules/languages. (Currently 4 tests pass)
  - Backend Pytest (`pytest -q` in `backend/`): 117 tests pass. Note `test_voice_and_webcall.py` asserts `GET /call` returns 200 and contains `"Call Kisan Saathi"` and `"MediaRecorder"`.

### Interactive Elements & Handlers Inventory

| Area / Component | Element / Control | Handler / Behavior | Backend API / Storage |
|---|---|---|---|
| **Global Header (`App.jsx`)** | Brand button | `navigate("home", "/")` | — |
| Global Header | Nav buttons (`report`, `track`, `voiceCall`, `staffAdmin`) | `navigate(...)` for `/`, `/track`, `/admin`; `<a href="/call.html">` for Voice Call | — |
| Global Header | EN / हिन्दी / मराठी switcher | `handleChangeUiLang(code)` -> `localStorage.ks_ui_lang`, `document.documentElement.lang` | `localStorage` |
| **Home Channels (`FarmerHome`)** | Dialer CTA (`publicConfig.tel_url`) | Opens `tel:` link if configured | `GET /api/public/config` |
| Home Channels | Web Voice Call CTA | Navigates to `/call.html` | — |
| Home Channels | Join Sandbox CTA / Chat on WhatsApp CTA | Opens `whatsapp_sandbox_join_url` / `whatsapp_url` (`target="_blank"`) | `GET /api/public/config` |
| **Grievance Widget (`FarmerHome`)** | Mode tabs (`tabChat`, `tabDirect`) | `setReportMode("chat" | "direct")` | — |
| Grievance Widget | New Complaint button | `startNewConversation()` + clears `whatsappNotice` | — |
| Grievance Widget | Mobile `<input type="tel">` (`phone`) | `setPhone` (validated >= 10 chars before API calls) | — |
| Grievance Widget | Chat/Form Language `<select>` (`lang`) | `setLang` (synced with `uiLang` switcher via `useEffect`) | — |
| Chat Mode | Photo / PDF upload button + hidden file input (`chatFileRef`) | `handleChatFileUpload(e)` (`accept="image/jpeg,image/png,image/webp,application/pdf"`) | `POST /api/webchat/evidence` |
| Chat Mode | Speak / Stop Mic button | `toggleMic()`: WebSpeech continuous session + `combineSpeechSegments` -> `submitTextTurn(..., { speakReply: true })`, OR `MediaRecorder` -> `/api/webcall/turn` + TTS audio playback | `POST /api/webchat/turn` or `POST /api/webcall/turn` |
| Chat Mode | Message input + Send button (`sendTextTurn`) | Validates phone + non-empty text -> `submitTextTurn` -> updates `conversationId`, `stage`, `messages`, `registeredInfo`, `whatsappNotice` | `POST /api/webchat/turn` |
| Chat Mode / Direct Form | Registered card "Track Status" button | `onTrackCode(code, phone)` -> sets `trackInit` & navigates to `/track` | — |
| Direct Form (`direct`) | Inputs (`farmer_name`, `village`, `taluka`, `district`, `category`, `urgency`, `description`, `extra_detail`, `files`, `send_whatsapp`) + Submit | `handleDirectSubmit(e)` -> uploads FormData -> displays `directResult` | `POST /api/complaints/direct` |
| **Track Page (`TrackComplaintPage`)** | Reference Code input, Phone input, Check Status submit (`lookup`) | Validates code & phone -> displays status card (`code`, `urgency`, `status`, `is_official_submission`, `disclaimer`, `category`, `scheme`, `official_ref`, `recommended_channels`) | `GET /api/complaints/{code}?phone=...` |
| **Voice Call (`call.html`)** | `#homeLink`, `#trackLink`, `[data-ui-lang]` buttons | Navigation & `applyUiTranslations(true)` synced with `localStorage.ks_ui_lang` | — |
| Voice Call (`call.html`) | `#waLinks` | Populated from `/api/public/config` (`whatsapp_sandbox_join_url`, `whatsapp_url`) | `GET /api/public/config` |
| Voice Call (`call.html`) | `#phone`, `#lang`, `#callBtn`, `#resetBtn` | Validates phone >= 10 chars; toggles continuous WebSpeech (`POST /api/webchat/turn`) or `MediaRecorder` (`POST /api/webcall/turn`); resets session & `#log`/`#regBox`/`#errorBox`; plays TTS audio (`#player` or `speechSynthesis`) | `POST /api/webchat/turn` or `POST /api/webcall/turn` |
| **Staff Admin (`AdminSection`)** | `LoginPage` email/password form (`handleSubmit`) | Saves `ks_admin_token` & `ks_admin_user` | `POST /api/admin/login` |
| Staff Admin Queue | `search` form, `statusFilter`, `categoryFilter`, `urgencyFilter`, `logout`, row click (`setSelectedCode`) | Fetches filtered complaint list & opens detail view | `GET /api/admin/complaints` |
| `ComplaintDetail` | Back button, Evidence signed links (`ev.signed_url`), Status update form (`toStatus`, `officialRef`, `note`, `verified`), Timeline | Validates via `validateStatusUpdate(...)` (`statusRules.js`) before submit; reloads detail after update | `GET /api/admin/complaints/{code}`, `POST /api/admin/complaints/{code}/status` |

---

## 3. Design System Extraction & WCAG Contrast Audit (Step 2 Preview)

From `heritage_farmstead/DESIGN.md` and `code.html`:
- **Typography:**
  - Display & headings: `'Domine', 'Noto Serif Devanagari', Georgia, serif`
  - Body, inputs & functional UI: `'Source Sans 3', 'Noto Sans Devanagari', 'Mukta', system-ui, sans-serif`
  - Loaded via Google Fonts preconnect + stylesheet in `index.html` and `call.html` (ensuring crisp Devanagari rendering for Hindi & Marathi without heavy bundle bloat).
- **Color Palette & WCAG AA Adjustments:**
  - Surface hierarchy: `--ks-surface: #fff8f5` (canvas), `--ks-surface-low: #fff1e9`, `--ks-surface-container: #fcebe0`, `--ks-surface-high: #f6e5db`, `--ks-surface-highest: #f0dfd5`, `--ks-surface-lowest: #ffffff`, `--ks-inverse-surface: #382e28`, `--ks-charcoal: #1e1a17`.
  - Brand accents: Primary Terracotta `--ks-primary: #893125`, Primary Container `--ks-primary-container: #a8483a`, Secondary Mustard `--ks-secondary-container: #fdda6a` / `--ks-mustard: #d9b84c`, Tertiary Forest Green `--ks-tertiary: #295735`, On-Surface Ink `--ks-on-surface: #221a14`, On-Surface Variant `--ks-on-surface-variant: #56423f`.
  - **WCAG AA Contrast Adjustments Made (reported upfront):**
    1. `on-secondary-container`: Stitch used `#755e00` on `#fdda6a` (**4.59:1**, borderline in sunlight) -> **Adjust button/pill text on `#fdda6a` / `#d9b84c` to Roasted Ink `#3e342d` (`8.89:1` on `#fdda6a`, `6.29:1` on `#d9b84c`) or `#231b00` (`12.55:1`)** matching `DESIGN.md` button spec.
    2. `on-primary-container` on `#a8483a`: Stitch used `#ffddd8` (**4.54:1**, borderline) -> **Adjust primary-container button text to `#ffffff` (`5.75:1`)** for crisp legibility on terracotta Speak/CTA buttons.
    3. `outline` (`#89726e`) on `#fff8f5`: Only **4.26:1** -> reserve `#89726e` / `#c8c0b2` strictly for borders/dividers (`>= 3:1` UI graphics) and use `#56423f` (**8.90:1**) for all secondary text, labels, and captions.

---

## 4. Planned Assets & File Conversions (Step 3 Preview)

- Exported assets in `stitch_kisan_saathi_rustic_redesign/` will be converted to WebP and placed in **both** `assets/images/` (with `assets/ATTRIBUTIONS.md`) **and** `admin-ui/public/assets/images/` (so Vite, Nginx, and FastAPI `/assets` all serve them cleanly without backend edits):
  1. `hero-farmer.webp` — converted from `editorial_documentary_photography_of_an_indian_farmer_wearing_traditional_white/screen.png` (target `< 200 KB`, hero eager load with `fetchpriority="high"` & intrinsic width/height).
  2. `heritage-seal.webp` — converted from `kisan_saathi_circular_heritage_seal/screen.png` (target `< 30 KB`, square 320×320 or 128×128 optimized for header/footer emblem).
  3. `voice-field.webp` — cropped/resized WebP derivative for the Voice Call sidebar card (target `< 120 KB`, lazy-loaded below the fold / sidebar).
  4. Document origin & Stitch export attribution (plus any replacements if needed) in `assets/ATTRIBUTIONS.md`.

---

## 5. Components & Files to Create / Modify (Step 1c)

### New / Extracted Files
1. `admin-ui/public/assets/tokens.css` — Single canonical design tokens stylesheet (CSS variables for colors, typography, spacing, radii, engraved borders, pressed shadows, focus rings, `prefers-reduced-motion`).
2. `admin-ui/public/assets/images/*` + `assets/images/*` + `assets/ATTRIBUTIONS.md` — Optimized WebP images and attributions.
3. `admin-ui/src/components/Layout.jsx` — Shared sticky Heritage Farmstead Header (brand seal, EN/HI/MR language switcher, nav links, mobile drawer/menu for 375px width!) and Footer (helpline from `publicConfig`, quick links, language pills, official non-government honesty notice).
4. `admin-ui/src/components/StatusBadge.jsx` — Accessible Status & Urgency pills with explicit **"Internal"** vs **"Verified Official"** demarcation icons/tags (`isOfficialStatus`).
5. `admin-ui/src/components/FarmerHome.jsx` — Redesigned Home + Interactive Report Grievance section (`Hero`, `HonestyGuarantee`, `CategoryCatalog`, `HowItWorks`, `OmnichannelCards`, `GrievanceWorkbench` with AI Chat/Voice/Photo + Register on Behalf form, `TrustPipeline`, and footer integration).
6. `admin-ui/src/components/TrackComplaintPage.jsx` — Redesigned Track Status archival ledger page showing real API lookup results cleanly.
7. `admin-ui/src/components/AdminSection.jsx` (and subcomponents `AdminLogin`, `AdminQueue`, `ComplaintDetail`) — Redesigned Staff Admin console (Login card, Queue metrics & filters, Table, Full Verification & Audit Workspace).

### Modified Files
1. `admin-ui/index.html` — Google Fonts (`Domine`, `Source Sans 3`, `Noto Sans Devanagari`, `Noto Serif Devanagari`), link `/assets/tokens.css`, page title & rustic background class.
2. `admin-ui/tailwind.config.js` — Map Tailwind theme colors, font families, spacing, borderRadius to `var(--ks-...)` tokens.
3. `admin-ui/src/index.css` — Import Tailwind layers, add reusable utility classes (`.ks-card`, `.ks-btn-primary`, `.ks-btn-secondary`, `.ks-input`, hairline borders, accessible 44px touch target & focus-visible rules, `@media (prefers-reduced-motion)`).
4. `admin-ui/src/i18n.js` — Retain 100% of existing keys untouched; add new copy keys across **all three languages (`en`, `hi`, `mr`)** for hero overline/pills, 5 category cards, 3-step How It Works, Omnichannel cards, 7-step Trust Pipeline, Track guide/labels, Admin stats & login heritage labels, Voice Call guide/tips, and Footer. Ensure `node --test tests/i18n.test.mjs` remains green.
5. `admin-ui/src/statusRules.js` — Align `STATUS_BADGE_CLASSES` / helpers with Heritage Farmstead palette tokens (`var(--ks-...)` or Tailwind token classes) while keeping `ALL_STATUSES`, `OFFICIAL_STATUSES`, `NOTE_REQUIRED_STATUSES`, and `validateStatusUpdate()` behavior identical.
6. `admin-ui/src/App.jsx` — Slim root router shell wiring `Layout`, `FarmerHome`, `TrackComplaintPage`, `AdminSection`, `publicConfig`, `uiLang`, `trackInit`, and smooth scrolling to `#report-interactive`.
7. `admin-ui/public/call.html` — Restyle in Heritage Farmstead look linking `/assets/tokens.css` & `/assets/images/heritage-seal.webp`, matching `web_voice_call_kisan_saathi` while **preserving all element IDs** (`phone`, `lang`, `callBtn`, `resetBtn`, `status`, `errorBox`, `regBox`, `player`, `log`, etc.), `"Call Kisan Saathi"` + `"MediaRecorder"` for `test_voice_and_webcall.py`, transcript log, WhatsApp fallback from `/api/public/config`, and EN/HI/MR translations synced with `localStorage.ks_ui_lang`.

*(No files under `backend/`, `config/`, or DB schema will be altered.)*

---

## 6. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| **Mobile overflow in Nav & Hindi/Marathi text wrapping (375px)** | Devanagari labels (`तक्रार नोंदवा`, `शेतकऱ्याच्या वतीने नोंदवा`) are wider than English and could clip or cause horizontal scroll on 375px phones. | Avoid fixed widths (`w-*` / `truncate`) on buttons/tabs; provide a responsive mobile nav menu below `lg:` plus compact `EN / हि / म` pill spacing on 375px; test all 3 languages at 375px, 768px, 1280px. |
| **Material Symbols icon font flicker / network overhead hurting Lighthouse** | Loading the full Google Material Symbols variable font (~300KB+) slows slow 3G mobile networks and causes icon text (`assignment_add`) flash before font loads. | Use crisp inline lightweight SVGs (like Stitch's custom SVG icons already present in Hero/Categories) instead of an external 300KB Material Symbols icon font! Zero layout shift, faster Lighthouse mobile performance (>90), works offline. |
| **FastAPI static serving path differences (`/assets/...`)** | `backend/app/main.py` mounts `/assets` to `admin-ui/dist/assets/` only (not `/` static root). | Store `tokens.css` and WebP images inside `admin-ui/public/assets/` so Vite build outputs them into `admin-ui/dist/assets/`, making `/assets/tokens.css` and `/assets/images/...` work across Vite, Nginx, and FastAPI without touching backend code. |
| **Accidental removal of functionality or assertions during merge** | Could break `call.html` pytest check (`"Call Kisan Saathi"`, `"MediaRecorder"`), `i18n.test.mjs`, `statusRules.test.mjs`, speech deduplication, file upload, or verified status guardrails. | Keep `speechUtils.js` & `statusRules.js` logic untouched; preserve every `call.html` DOM ID & API payload; preserve every existing `i18n.js` key; add comprehensive browser walkthrough + unit + backend pytest re-verification in Step 5. |
| **Unintentional "Official" claim via Stitch sample copy** | Stitch mockups contained sample official dossier numbers (`#AGR-MH-2026-9812`), "+91 98765 43210 (24x7 Dial-in)", or hardcoded "98.4% accuracy". | Strip all fabricated stats and mock farmer dossiers. Dynamically bind helpline/WhatsApp to `/api/public/config`, label `REGISTERED_INTERNAL` / `READY_FOR_SUBMISSION` clearly as **Internal**, and reserve **Verified Official** tags strictly for `SUBMITTED_OFFICIAL`+ verified complaints. |
| **Cloudflare/Tunnel dev vs local testing** | `admin-ui/dist/` must be rebuilt (`npm run build`) before testing via FastAPI on port `8001` (or Docker `admin-ui`). | Rebuild `admin-ui` (`npm run build`) after every UI change and verify live via the running backend & browser agent at 375px, 768px, 1280px across `en`, `hi`, `mr`. |

---

**Execution Order (Page-by-Page per User Request):**
1. Extract `tokens.css`, optimize WebP images + `assets/ATTRIBUTIONS.md`, and build shared `Layout` + `StatusBadge` + i18n keys.
2. Redesign **Home & Report Grievance (`/`)** -> build & verify with screenshots at 375/768/1280px in `en/hi/mr` -> **show user**.
3. Redesign **Track Status (`/track`)**, **Voice Call (`/call.html`)**, and **Staff Admin (`/admin`: Login, Queue, Detail)** -> build & verify every flow, run full tests & Lighthouse -> final report.
