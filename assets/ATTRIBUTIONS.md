# Image & Asset Attributions

All raster assets used by the Kisan Saathi web UI are sourced directly from the Stitch UI design export (`stitch_kisan_saathi_rustic_redesign/`) and optimized locally into WebP format for mobile performance on slow rural connections.

| Optimized Asset Path (`assets/images/` & `admin-ui/public/assets/images/`) | Source in Stitch Export | Dimensions & Size | Attribution / License Note | Usage |
|---|---|---|---|---|
| `hero-farmer.webp` | `stitch_kisan_saathi_rustic_redesign/editorial_documentary_photography_of_an_indian_farmer_wearing_traditional_white/screen.png` | 1280×714 px, 128.0 KB | AI-generated editorial artwork from project Google Stitch export (`stitch_kisan_saathi_rustic_redesign`) | Home page hero banner (desktop / tablet, `fetchpriority="high"`) |
| `hero-farmer-mobile.webp` | `stitch_kisan_saathi_rustic_redesign/editorial_documentary_photography_of_an_indian_farmer_wearing_traditional_white/screen.png` | 640×357 px, 42.2 KB | Same as above (mobile responsive crop/scale) | Home hero responsive mobile source (`<= 767px`) |
| `heritage-seal.webp` | `stitch_kisan_saathi_rustic_redesign/kisan_saathi_circular_heritage_seal/screen.png` | 192×192 px, 10.0 KB | AI-generated circular agrarian seal emblem from project Google Stitch export | Header & Footer emblem across all routes (`/`, `/track`, `/admin`, `/call.html`) |
| `voice-farmer.webp` | `stitch_kisan_saathi_rustic_redesign/web_voice_call_kisan_saathi/code.html` (embedded Stitch `aida-public` artwork) | 512×279 px, 34.8 KB | AI-generated agrarian phone-call scene from project Google Stitch export | Web Voice Call (`/call.html`) sidebar "Voice to Action" panel (`loading="lazy"`) |

No third-party watermarked stock images or proprietary brand assets are used.
