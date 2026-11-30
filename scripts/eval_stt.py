"""STT accuracy (WER) and latency evaluation script across data/stt_samples/."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re
import sys
import time

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from providers.factory import get_stt_provider

_AUDIO_EXTS = {".wav", ".ogg", ".opus", ".mp3", ".m4a", ".webm", ".ulaw"}
_EXT_TO_MIME = {
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".webm": "audio/webm",
    ".ulaw": "audio/mulaw",
}


@dataclass(slots=True)
class EvalSampleResult:
    file: str
    lang: str
    wer: float
    latency_ms: float
    reference: str
    hypothesis: str


def _normalize_words(text: str) -> list[str]:
    cleaned = re.sub(r"[^\w\u0900-\u097F\s]", " ", text.lower())
    return [w for w in cleaned.split() if w]


def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate (Levenshtein edit distance / ref word count)."""
    ref_words = _normalize_words(reference)
    hyp_words = _normalize_words(hypothesis)
    if not ref_words:
        return 0.0 if not hyp_words else 1.0

    prev = list(range(len(hyp_words) + 1))
    for i, r_w in enumerate(ref_words, start=1):
        curr = [i]
        for j, h_w in enumerate(hyp_words, start=1):
            cost = 0 if r_w == h_w else 1
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1] / len(ref_words)


def _infer_lang(audio_path: Path) -> str:
    for part in audio_path.parts:
        if part in {"mr", "hi", "en"}:
            return part
    stem_parts = audio_path.stem.split(".")
    if len(stem_parts) > 1 and stem_parts[-1] in {"mr", "hi", "en"}:
        return stem_parts[-1]
    return "mr"


def evaluate_directory(samples_dir: Path, provider_name: str | None = None) -> list[EvalSampleResult]:
    """Evaluate all audio+reference pairs in samples_dir using the configured STTProvider."""
    if not samples_dir.exists():
        return []

    stt = get_stt_provider(provider_name)
    results: list[EvalSampleResult] = []

    for audio_path in sorted(samples_dir.rglob("*")):
        if not audio_path.is_file() or audio_path.suffix.lower() not in _AUDIO_EXTS:
            continue
        ref_path = audio_path.with_suffix(".txt")
        if not ref_path.exists():
            continue

        lang = _infer_lang(audio_path)
        mime = _EXT_TO_MIME.get(audio_path.suffix.lower(), "audio/wav")
        reference = ref_path.read_text(encoding="utf-8").strip()
        audio_bytes = audio_path.read_bytes()

        t0 = time.perf_counter()
        out = stt.transcribe(audio_bytes, mime=mime, lang_hint=lang)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        hypothesis = str(out.get("text", "")).strip()
        results.append(
            EvalSampleResult(
                file=str(audio_path.relative_to(samples_dir)),
                lang=lang,
                wer=compute_wer(reference, hypothesis),
                latency_ms=latency_ms,
                reference=reference,
                hypothesis=hypothesis,
            )
        )
    return results


def print_report(results: list[EvalSampleResult]) -> None:
    """Print per-language WER, average latency, and the 10 worst transcripts."""
    if not results:
        print("No STT sample pairs (audio + .txt) found in samples directory.")
        return

    by_lang: dict[str, list[EvalSampleResult]] = defaultdict(list)
    for r in results:
        by_lang[r.lang].append(r)

    print("=== STT Evaluation Summary ===")
    for lang, items in sorted(by_lang.items()):
        avg_wer = sum(x.wer for x in items) / len(items)
        avg_lat = sum(x.latency_ms for x in items) / len(items)
        print(f"Language={lang} | samples={len(items)} | avg_WER={avg_wer:.3f} | avg_latency={avg_lat:.1f} ms")

    overall_lat = sum(x.latency_ms for x in results) / len(results)
    print(f"Overall samples={len(results)} | avg_latency={overall_lat:.1f} ms")

    print("\n=== Top 10 Worst Transcripts ===")
    worst = sorted(results, key=lambda x: x.wer, reverse=True)[:10]
    for idx, item in enumerate(worst, start=1):
        print(
            f"{idx}. [{item.lang}] {item.file} | WER={item.wer:.3f} | {item.latency_ms:.1f} ms\n"
            f"   REF: {item.reference}\n"
            f"   HYP: {item.hypothesis}"
        )


def main() -> None:
    default_dir = Path(__file__).resolve().parents[1] / "data" / "stt_samples"
    parser = argparse.ArgumentParser(description="Evaluate STT WER and latency across sample audio files")
    parser.add_argument("--samples-dir", type=Path, default=default_dir, help="Directory with audio + .txt files")
    parser.add_argument("--provider", default=None, help="Override STT_PROVIDER (mock|openai|groq)")
    args = parser.parse_args()

    results = evaluate_directory(args.samples_dir, provider_name=args.provider)
    print_report(results)


if __name__ == "__main__":
    main()
