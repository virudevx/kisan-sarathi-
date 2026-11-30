"""Audio transcoding utilities using ffmpeg (OGG/Opus, mulaw 8k -> 16kHz mono WAV)."""

from pathlib import Path
import subprocess
import tempfile


class AudioConversionError(RuntimeError):
    """Raised when ffmpeg audio conversion fails."""


def _mime_to_input_args(mime: str) -> tuple[list[str], str]:
    normalized = (mime or "").lower().split(";")[0].strip()
    if normalized in {"audio/basic", "audio/mulaw", "audio/pcmu", "mulaw"}:
        return ["-f", "mulaw", "-ar", "8000", "-ac", "1"], ".ulaw"
    if normalized in {"audio/ogg", "audio/opus", "application/ogg"}:
        return [], ".ogg"
    if normalized in {"audio/webm"}:
        return [], ".webm"
    if normalized in {"audio/mpeg", "audio/mp3"}:
        return [], ".mp3"
    if normalized in {"audio/mp4", "audio/m4a"}:
        return [], ".m4a"
    return [], ".wav"


def convert_to_16k_mono_wav(audio_bytes: bytes, mime: str = "audio/wav") -> bytes:
    """Convert inbound audio bytes (ogg/opus, mulaw 8k, wav, etc.) to 16kHz mono PCM WAV."""
    if not audio_bytes:
        raise ValueError("Cannot convert empty audio bytes")

    input_args, suffix = _mime_to_input_args(mime)

    with tempfile.TemporaryDirectory(prefix="ks_audio_") as tmp_dir:
        in_path = Path(tmp_dir) / f"input{suffix}"
        out_path = Path(tmp_dir) / "output.wav"
        in_path.write_bytes(audio_bytes)

        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            *input_args,
            "-i",
            str(in_path),
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(out_path),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                timeout=15,
                check=False,
            )
        except FileNotFoundError as exc:
            raise AudioConversionError("ffmpeg binary not found on PATH") from exc
        except subprocess.TimeoutExpired as exc:
            raise AudioConversionError("ffmpeg timed out converting audio") from exc

        if proc.returncode != 0 or not out_path.exists():
            stderr = proc.stderr.decode("utf-8", errors="replace").strip()
            raise AudioConversionError(f"ffmpeg conversion failed ({proc.returncode}): {stderr}")

        return out_path.read_bytes()


def convert_to_mulaw_8k_raw(audio_bytes: bytes, mime: str | None = None) -> bytes:
    """Convert WAV/MP3/OGG TTS audio bytes into raw headerless 8 kHz mono mu-law (PCMU) bytes."""
    if not audio_bytes:
        return b""

    is_wav = len(audio_bytes) >= 16 and audio_bytes[:4] == b"RIFF" and b"WAVEfmt " in audio_bytes[:64]
    is_mp3 = audio_bytes[:3] == b"ID3" or audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
    is_ogg = audio_bytes[:4] == b"OggS"

    if mime:
        low_mime = mime.lower().split(";")[0].strip()
        if low_mime in {"audio/mulaw", "audio/pcmu", "audio/basic"}:
            return audio_bytes
        if low_mime in {"audio/wav", "audio/x-wav"}:
            suffix = ".wav"
        elif low_mime in {"audio/mpeg", "audio/mp3"}:
            suffix = ".mp3"
        elif low_mime in {"audio/ogg", "audio/opus", "application/ogg"}:
            suffix = ".ogg"
        else:
            suffix = ".wav"
    elif is_wav:
        suffix = ".wav"
    elif is_mp3:
        suffix = ".mp3"
    elif is_ogg:
        suffix = ".ogg"
    else:
        # Already raw PCMU bytes
        return audio_bytes

    with tempfile.TemporaryDirectory(prefix="ks_mulaw_") as tmp_dir:
        in_path = Path(tmp_dir) / f"tts_in{suffix}"
        out_path = Path(tmp_dir) / "tts_out.ulaw"
        in_path.write_bytes(audio_bytes)

        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(in_path),
            "-ar",
            "8000",
            "-ac",
            "1",
            "-f",
            "mulaw",
            str(out_path),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=15, check=False)
        except FileNotFoundError as exc:
            raise AudioConversionError("ffmpeg binary not found on PATH") from exc
        except subprocess.TimeoutExpired as exc:
            raise AudioConversionError("ffmpeg timed out converting TTS to mulaw") from exc

        if proc.returncode != 0 or not out_path.exists():
            stderr = proc.stderr.decode("utf-8", errors="replace").strip()
            raise AudioConversionError(f"ffmpeg mulaw conversion failed ({proc.returncode}): {stderr}")

        return out_path.read_bytes()
