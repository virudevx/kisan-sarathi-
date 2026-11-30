# Telephony Integration Guide (Exotel & Twilio + Browser Fallback)

Kisan Saathi exposes a single WebSocket media-stream endpoint (`WS /ws/voice`) backed by `TelephonyProvider`, plus a browser fallback widget (`/call` -> `POST /api/webcall/turn`) sharing the exact same conversation engine and database.

## 1. Environment Variables
```env
TELEPHONY_PROVIDER=twilio   # or exotel | mock
TTS_PROVIDER=sarvam         # or mock
STT_PROVIDER=openai         # or groq | mock
SARVAM_API_KEY=...
TWILIO_ACCOUNT_SID=...
TWILIO_AUTH_TOKEN=...
VOICE_FILLER_THRESHOLD_SECONDS=2.5
```

## 2. Twilio Media Streams Setup (Fastest Trial Demo)
1. Provision a Twilio trial number and verify your test farmer phone number in the Twilio Console.
2. Expose your FastAPI service over HTTPS (e.g. Render/Railway/Fly or `ngrok http 8000`).
3. Configure a TwiML Bin or webhook returning:
   ```xml
   <Response>
     <Connect>
       <Stream url="wss://<your-domain>/ws/voice?caller_id={{From}}&amp;lang=mr" />
     </Connect>
   </Response>
   ```
4. Set `TELEPHONY_PROVIDER=twilio`. Inbound `8 kHz` mu-law frames are segmented by `VoiceActivityDetector` (~500 ms end-of-speech silence), converted to `16 kHz` mono WAV, transcribed, processed by `engine/conversation.py`, and streamed back via TTS.

## 3. Exotel Voicebot Setup (India Virtual Number)
1. Complete Exotel business KYC and assign an Indian virtual number.
2. In the Exotel App Bazaar flow, add a **Voicebot** applet pointing to:
   `wss://<your-domain>/ws/voice?lang=mr`
3. Set `TELEPHONY_PROVIDER=exotel`. Exotel's `start`, `media`, and `stop` JSON frames map onto the same `TelephonyProvider` interface.

## 4. Browser Call Fallback (`/call`)
- Open `https://<your-domain>/call` (served by FastAPI) or `/call.html` in `admin-ui`.
- Uses `MediaRecorder` in the browser to send audio turns to `POST /api/webcall/turn`, returning `reply_text`, `stage`, `latency_ms`, and playable `audio_base64` TTS output.

## 5. Pre-Demo Test Checklist
- [ ] Connect to `WS /ws/voice`: verify Marathi/Hindi/English greeting plays immediately.
- [ ] Speak over the greeting (barge-in): verify TTS stops and a `clear` frame is emitted.
- [ ] Complete a full Crop Insurance complaint: verify the `KS-YYYY-NNNNNN` code is spoken in digit groups with an SMS/WhatsApp offer.
- [ ] Verify `POST /api/webcall/turn` from mobile browser completes a complaint with turn latency logged under 2.5 s.
