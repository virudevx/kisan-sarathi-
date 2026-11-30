"""Domain glossary loader, prompt builder, and fuzzy post-correction for STT."""

from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
import re

from app.config import settings


def _resolve_glossary_path() -> Path:
    raw = Path(settings.CONFIG_DIR) / "stt_glossary.txt"
    candidates = [
        raw,
        Path(__file__).resolve().parents[2] / "config" / "stt_glossary.txt",
        Path(__file__).resolve().parents[1] / "config" / "stt_glossary.txt",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    return candidates[1]


@lru_cache
def load_glossary() -> list[str]:
    """Load agricultural glossary terms from config/stt_glossary.txt."""
    path = _resolve_glossary_path()
    if not path.exists():
        return []
    terms: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cleaned = line.strip()
        if cleaned and not cleaned.startswith("#"):
            terms.append(cleaned)
    return terms


def format_glossary_prompt(terms: list[str] | None = None, max_terms: int = 40) -> str:
    """Format glossary terms into a concise Whisper conditioning prompt."""
    items = terms if terms is not None else load_glossary()
    if not items:
        return ""
    return "Agricultural terms: " + ", ".join(items[:max_terms])


def post_correct_with_glossary(
    text: str,
    terms: list[str] | None = None,
    threshold: float = 0.84,
) -> str:
    """Apply light fuzzy post-correction against domain glossary terms.

    Preserves punctuation and only corrects single-word tokens of length >= 4
    when similarity meets or exceeds `threshold`.
    """
    if not text or not text.strip():
        return text

    glossary = terms if terms is not None else load_glossary()
    single_terms = [t for t in glossary if " " not in t and len(t) >= 3]
    if not single_terms:
        return text

    # Pre-index lowercase lookup for exact-case normalization
    exact_map = {t.lower(): t for t in single_terms}

    def _replace_token(match: re.Match[str]) -> str:
        token = match.group(0)
        low = token.lower()
        if low in exact_map:
            return exact_map[low]
        if len(token) < 4:
            return token

        best_term = None
        best_ratio = 0.0
        for term in single_terms:
            if abs(len(term) - len(token)) > 2:
                continue
            ratio = SequenceMatcher(None, low, term.lower()).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_term = term
        if best_term is not None and best_ratio >= threshold:
            return best_term
        return token

    return re.sub(r"[\w\u0900-\u097F-]+", _replace_token, text)
