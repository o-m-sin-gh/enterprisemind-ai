"""Text normalisation and cleaning.

Normalisation vs. stemming/lemmatisation
- *Normalisation* makes equivalent characters identical (Unicode NFKC turns the ligature
  "ﬁ" into "fi" and a non-breaking space into a space) without changing meaning.
- *Stemming* chops suffixes ("reimbursements" -> "reimburs"); *lemmatisation* maps to the
  dictionary form ("was" -> "be"). Both lose information.

For semantic embeddings we only normalise: transformer models were pre-trained on natural
text and use punctuation, numbers and word forms as signal ("18 days", "P1", "VPN error
809"). Stemming/stop-word removal is reserved for the lexical (BM25) index in Phase 3,
where it can improve recall. That is why this module never removes stop words.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Sequence

# Zero-width characters and the soft hyphen (U+00AD, a discretionary break) are removed.
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"), None)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HYPHEN_BREAK_RE = re.compile(r"([a-z])-\n([a-z])")
_SPACES_RE = re.compile(r"[ \t\f\v]+")
_MANY_NEWLINES_RE = re.compile(r"\n{3,}")
_DIGITS_RE = re.compile(r"\d+")

# Abbreviations that end with "." but do not end a sentence.
_ABBREVIATIONS = {
    "e.g",
    "i.e",
    "etc",
    "mr",
    "mrs",
    "ms",
    "dr",
    "no",
    "vs",
    "approx",
    "dept",
    "inc",
    "ltd",
    "pvt",
    "fig",
    "sec",
    "max",
    "min",
    "st",
    "jr",
    "sr",
    "u.s",
}
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")


def normalize_unicode(text: str, form: str = "NFKC") -> str:
    text = unicodedata.normalize(form, text)
    text = text.translate(_ZERO_WIDTH)
    return _CONTROL_RE.sub("", text)


def clean_text(text: str, *, form: str = "NFKC", join_hyphenation: bool = True) -> str:
    """Normalise characters and whitespace while preserving line structure."""
    text = normalize_unicode(text, form)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if join_hyphenation:
        # A hyphen at a line end is ambiguous: "high-\ncost" is a real compound, while
        # "reim-\nbursement" is a word broken by layout. Without a dictionary we cannot tell,
        # so we re-join the line but KEEP the hyphen ("high-cost", "reim-bursement"). Losing a
        # real hyphen silently changes terms; keeping a spurious one is the smaller error.
        # True discretionary breaks use U+00AD, which is removed above.
        text = _HYPHEN_BREAK_RE.sub(r"\1-\2", text)
    lines = [_SPACES_RE.sub(" ", ln).strip() for ln in text.split("\n")]
    text = "\n".join(lines)
    return _MANY_NEWLINES_RE.sub("\n\n", text).strip()


def unwrap_lines(text: str) -> str:
    """Join visually wrapped lines (PDF layout) into one paragraph, keeping list items."""
    out: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        is_list_item = bool(re.match(r"^([-*•]|\d+[.)])\s+", line))
        if out and not is_list_item:
            out[-1] = f"{out[-1]} {line}"
        else:
            out.append(line)
    return "\n".join(out)


def edge_line_key(line: str) -> str:
    """Key used to recognise repeated headers/footers: digits ignored ("Page 3 of 9")."""
    return _DIGITS_RE.sub("#", " ".join(line.lower().split()))


def detect_repeated_edge_lines(
    pages: Sequence[Sequence[str]],
    *,
    min_pages: int = 2,
    min_page_fraction: float = 0.6,
    edge_lines: int = 2,
) -> set[str]:
    """Find lines that repeat at the top/bottom of many pages (running headers/footers).

    Returns the set of ``edge_line_key`` values to drop. Lines are only considered when they
    sit in the first or last ``edge_lines`` positions of a page, so a policy sentence that
    happens to repeat in the body is never removed.
    """
    if len(pages) < min_pages:
        return set()
    counts: Counter[str] = Counter()
    for lines in pages:
        non_empty = [ln for ln in lines if ln.strip()]
        edges = non_empty[:edge_lines] + non_empty[-edge_lines:]
        counts.update({edge_line_key(ln) for ln in edges})
    threshold = max(2, int(len(pages) * min_page_fraction + 0.999))
    return {key for key, n in counts.items() if n >= threshold and key}


def split_sentences(text: str) -> list[str]:
    """Rule-based sentence segmentation that respects common abbreviations and decimals."""
    text = " ".join(text.split())
    if not text:
        return []
    parts = _SENTENCE_BOUNDARY_RE.split(text)
    sentences: list[str] = []
    for part in parts:
        if sentences:
            last_word = sentences[-1].rsplit(" ", 1)[-1].rstrip(".").lower()
            if last_word in _ABBREVIATIONS:
                sentences[-1] = f"{sentences[-1]} {part}"
                continue
        sentences.append(part)
    return [s.strip() for s in sentences if s.strip()]
