"""Shared Unicode-safe preprocessing for English, Hindi (Devanagari), and Hinglish tasks.

Imported by BOTH training (`train.py`) and inference (`classifier.py` / `recommender.py`)
to guarantee zero train/serve skew.
"""

import re
import unicodedata

ALLOWED_CATEGORIES: tuple[str, ...] = (
    "Education",
    "Career",
    "Work",
    "Personal",
    "Health",
    "Finance",
)

_URL_RE = re.compile(r"https?://\S+|www\.\S+")
# Keep Unicode word characters, Devanagari block (U+0900-U+097F including matras), and digits.
_NON_TEXT_RE = re.compile(r"[^\w\u0900-\u097F\s]+", flags=re.UNICODE)
# Devanagari danda (।) and double danda (॥) live inside U+0900-U+097F and must be stripped explicitly.
_DEVANAGARI_PUNCT_RE = re.compile(r"[\u0964\u0965]+")
_WHITESPACE_RE = re.compile(r"\s+")

# Used in TfidfVectorizer so Devanagari vowel signs (matras) are never split off.
MULTILINGUAL_TOKEN_PATTERN = r"(?u)[\w\u0900-\u0963\u0966-\u097F]{2,}"


def normalize_task_text(text: str) -> str:
    """Normalize multilingual task text while preserving Hindi Devanagari matras."""
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = cleaned.lower()
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _DEVANAGARI_PUNCT_RE.sub(" ", cleaned)
    cleaned = _NON_TEXT_RE.sub(" ", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned


def build_feature_text(
    title: str,
    description: str | None = None,
    tags: list[str] | None = None,
) -> str:
    """Combine task fields into one feature string (title weighted 2x for stronger signal)."""
    parts: list[str] = []
    norm_title = normalize_task_text(title)
    if norm_title:
        parts.extend([norm_title, norm_title])

    if description:
        norm_desc = normalize_task_text(description)
        if norm_desc:
            parts.append(norm_desc)

    if tags:
        joined_tags = " ".join(tags)
        norm_tags = normalize_task_text(joined_tags)
        if norm_tags:
            parts.append(norm_tags)

    return " ".join(parts).strip()
