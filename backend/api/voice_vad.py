"""Lightweight G.711 mu-law / PCM16 RMS Voice Activity Detection and spoken-code formatting."""

import re

# Precomputed ITU G.711 mu-law -> linear PCM16 lookup table (256 entries)
def _build_mulaw_table() -> list[int]:
    table: list[int] = []
    for byte_val in range(256):
        mu = (~byte_val) & 0xFF
        sign = mu & 0x80
        exponent = (mu >> 4) & 0x07
        mantissa = mu & 0x0F
        sample = ((mantissa << 3) + 0x84) << exponent
        sample -= 0x84
        table.append(-sample if sign else sample)
    return table


_MULAW_TO_PCM = _build_mulaw_table()


def mulaw_rms(frame: bytes) -> float:
    """Compute root-mean-square amplitude (0..32768) for 8-bit mu-law audio bytes."""
    if not frame:
        return 0.0
    total = 0
    for b in frame:
        s = _MULAW_TO_PCM[b]
        total += s * s
    return (total / len(frame)) ** 0.5


class VoiceActivityDetector:
    """Energy-based VAD for 8 kHz mu-law frames with ~500 ms end-of-speech hangover."""

    def __init__(
        self,
        *,
        sample_rate: int = 8000,
        energy_threshold: float = 350.0,
        silence_ms: int = 500,
        min_speech_ms: int = 120,
    ) -> None:
        self.sample_rate = sample_rate
        self.energy_threshold = energy_threshold
        self.silence_ms = silence_ms
        self.min_speech_ms = min_speech_ms
        self._buffer = bytearray()
        self._in_speech = False
        self._speech_ms = 0.0
        self._silence_ms = 0.0

    @property
    def is_speaking(self) -> bool:
        return self._in_speech

    def process_frame(self, frame: bytes) -> tuple[bool, bytes | None]:
        """Feed one mu-law audio frame.

        Returns (speech_started_now, completed_utterance_bytes_or_None).
        """
        if not frame:
            return False, None

        frame_ms = (len(frame) / self.sample_rate) * 1000.0
        rms = mulaw_rms(frame)
        started_now = False

        if rms >= self.energy_threshold:
            if not self._in_speech:
                self._in_speech = True
                started_now = True
            self._buffer.extend(frame)
            self._speech_ms += frame_ms
            self._silence_ms = 0.0
            return started_now, None

        if self._in_speech:
            self._buffer.extend(frame)
            self._silence_ms += frame_ms
            if self._silence_ms >= self.silence_ms:
                utterance = bytes(self._buffer)
                had_enough_speech = self._speech_ms >= self.min_speech_ms
                self.reset()
                if had_enough_speech:
                    return False, utterance
        return False, None

    def flush(self) -> bytes | None:
        """Flush any buffered speech on stream end/hang-up."""
        if self._in_speech and self._speech_ms >= self.min_speech_ms and self._buffer:
            data = bytes(self._buffer)
            self.reset()
            return data
        self.reset()
        return None

    def reset(self) -> None:
        self._buffer.clear()
        self._in_speech = False
        self._speech_ms = 0.0
        self._silence_ms = 0.0


def format_spoken_code_reply(reply_text: str, actions: list[dict], lang: str) -> str:
    """When a complaint is registered, speak the code slowly in digit groups and offer SMS/WhatsApp."""
    reg_action = next(
        (a for a in actions if a.get("tool") == "confirm_and_register" and a.get("registered")),
        None,
    )
    if not reg_action:
        return reply_text

    code = str(reg_action.get("complaint_code", ""))
    match = re.match(r"^([A-Z]+)-(\d{4})-(\d{6})$", code)
    if match:
        prefix, year, seq = match.groups()
        spoken_code = f"{' '.join(prefix)}, {' '.join(year)}, {' '.join(seq[:3])}, {' '.join(seq[3:])}"
    else:
        spoken_code = " ".join(code)

    if lang == "mr":
        return (
            f"{reply_text} तुमचा तक्रार क्रमांक पुन्हा ऐका: {spoken_code}. "
            "मी हा क्रमांक तुमच्या मोबाईलवर व्हाट्सअप किंवा एसएमएस ने पाठवू का?"
        )
    if lang == "hi":
        return (
            f"{reply_text} आपका शिकायत नंबर फिर से सुनें: {spoken_code}। "
            "क्या मैं यह नंबर आपके मोबाइल पर व्हाट्सअप या एसएमएस से भेज दूँ?"
        )
    return (
        f"{reply_text} Your complaint code is {spoken_code}. "
        "Shall I also send this code to your phone by SMS or WhatsApp?"
    )
