"""Token-aware chunking.

Why chunk at all? An embedding model turns a passage into ONE vector. If the passage covers
many topics the vector becomes an average of them and matches none well; if it is longer
than the model's input limit the tail is silently truncated. all-MiniLM-L6-v2 reads at most
256 WordPiece tokens (including [CLS] and [SEP]), so chunk size is measured in *that
model's* tokens, not words or characters.

Three strategies (compared in the Phase 2 evaluation):

- ``fixed``: slide a window of ``chunk_size`` tokens with ``chunk_overlap`` tokens of overlap
  over the whole document. Simple and structure-blind: can cut mid-sentence and mix sections.
- ``recursive``: split on the "largest" separator that works (blank line, newline, sentence
  end, space) until pieces fit, then greedily pack pieces up to ``chunk_size`` with overlap.
  Respects paragraphs and sentences, but not headings.
- ``structure``: one chunk per extracted section (heading + page), recursively split only if
  the section is too long. Each chunk is prefixed with "Title > heading path" context so the
  embedding knows *where* the text came from ("10 days" alone is meaningless; "Leave Policy >
  Carry Forward: 10 days" is not).

Every chunk keeps the ordinals of the sections it covers and its page range, which is what
makes citations and section-level evaluation possible.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field
from typing import Literal, Protocol

Strategy = Literal["fixed", "recursive", "structure"]
_SEPARATORS = ("\n\n", "\n", ". ", "; ", ", ", " ")


class SpanTokenizer(Protocol):
    """Anything that can report the character span of each token in a text."""

    name: str

    def token_spans(self, text: str) -> list[tuple[int, int]]: ...

    def count(self, text: str) -> int: ...


@dataclass(frozen=True)
class ChunkingConfig:
    strategy: Strategy = "structure"
    chunk_size: int = 200
    chunk_overlap: int = 40
    prepend_context: bool = True

    def __post_init__(self) -> None:
        if self.chunk_size < 16:
            raise ValueError("chunk_size must be >= 16 tokens")
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and < chunk_size")

    @property
    def label(self) -> str:
        ctx = "ctx" if self.prepend_context else "noctx"
        return f"{self.strategy}-{self.chunk_size}-{self.chunk_overlap}-{ctx}"


@dataclass
class SectionInput:
    ordinal: int
    text: str
    heading: str | None = None
    heading_path: str | None = None
    page_number: int | None = None


@dataclass
class Chunk:
    index: int
    text: str
    context: str
    section_ordinals: list[int]
    page_start: int | None
    page_end: int | None
    heading_path: str | None
    content_tokens: int
    embed_tokens: int = 0
    metadata: dict = field(default_factory=dict)

    @property
    def embed_text(self) -> str:
        return f"{self.context}\n{self.text}" if self.context else self.text


# --------------------------------------------------------------------------- helpers


@dataclass
class _Doc:
    """Sections concatenated into one string with a char-offset -> section index."""

    text: str
    starts: list[int]
    sections: list[SectionInput]

    @classmethod
    def build(cls, sections: list[SectionInput]) -> _Doc:
        parts, starts, pos = [], [], 0
        for s in sections:
            starts.append(pos)
            parts.append(s.text)
            pos += len(s.text) + 2  # "\n\n" joiner
        return cls("\n\n".join(parts), starts, sections)

    def covered(self, start: int, end: int) -> list[SectionInput]:
        first = max(bisect.bisect_right(self.starts, start) - 1, 0)
        last = max(bisect.bisect_right(self.starts, max(end - 1, start)) - 1, 0)
        return self.sections[first : last + 1]


def _pages(secs: list[SectionInput]) -> tuple[int | None, int | None]:
    pages = [s.page_number for s in secs if s.page_number is not None]
    return (min(pages), max(pages)) if pages else (None, None)


def _window_spans(
    tok: SpanTokenizer, text: str, size: int, overlap: int, offset: int = 0
) -> list[tuple[int, int]]:
    spans = tok.token_spans(text)
    if not spans:
        return []
    out, step, i = [], size - overlap, 0
    while i < len(spans):
        j = min(i + size, len(spans))
        out.append((offset + spans[i][0], offset + spans[j - 1][1]))
        if j == len(spans):
            break
        i += step
    return out


def _split_recursive(
    tok: SpanTokenizer, text: str, start: int, size: int, seps: tuple[str, ...]
) -> list[tuple[int, int]]:
    """Return char spans (absolute) of pieces that each fit within ``size`` tokens."""
    piece = text[start:]
    if tok.count(piece) <= size:
        return [(start, start + len(piece))] if piece.strip() else []
    for i, sep in enumerate(seps):
        if sep not in piece:
            continue
        out: list[tuple[int, int]] = []
        pos = 0
        for part in piece.split(sep):
            # keep the separator attached to the left piece (sentence keeps its period)
            seg_len = len(part) + (len(sep) if pos + len(part) < len(piece) else 0)
            seg_start, seg_end = start + pos, start + pos + seg_len
            pos += seg_len
            if not text[seg_start:seg_end].strip():
                continue
            if tok.count(text[seg_start:seg_end]) <= size:
                out.append((seg_start, seg_end))
            else:
                out.extend(
                    _split_recursive_range(tok, text, seg_start, seg_end, size, seps[i + 1 :])
                )
        return out
    # No separator left: fall back to hard token windows.
    return _window_spans(tok, piece, size, 0, offset=start)


def _split_recursive_range(
    tok: SpanTokenizer, text: str, start: int, end: int, size: int, seps: tuple[str, ...]
) -> list[tuple[int, int]]:
    sub = text[start:end]
    return [(start + a, start + b) for a, b in _split_recursive(tok, sub, 0, size, seps)]


def _pack(
    tok: SpanTokenizer, text: str, pieces: list[tuple[int, int]], size: int, overlap: int
) -> list[tuple[int, int]]:
    """Greedily merge adjacent pieces up to ``size`` tokens, carrying ~``overlap`` tokens."""
    if not pieces:
        return []
    counts = [tok.count(text[a:b]) for a, b in pieces]
    out: list[tuple[int, int]] = []
    i = 0
    while i < len(pieces):
        total, j = 0, i
        while j < len(pieces) and (total + counts[j] <= size or j == i):
            total += counts[j]
            j += 1
        out.append((pieces[i][0], pieces[j - 1][1]))
        if j >= len(pieces):
            break
        # step back over trailing pieces that fit in the overlap budget
        back, k = 0, j
        while k - 1 > i and back + counts[k - 1] <= overlap:
            back += counts[k - 1]
            k -= 1
        i = k
    return out


def _clean_span(text: str, a: int, b: int) -> tuple[int, int]:
    while a < b and text[a].isspace():
        a += 1
    while b > a and text[b - 1].isspace():
        b -= 1
    return a, b


# --------------------------------------------------------------------------- public API


def make_context(title: str | None, heading_path: str | None) -> str:
    """'Leave Policy v3.0 > 2. Annual Leave > 2.1 Carry Forward' (title not repeated)."""
    title = (title or "").strip()
    path = (heading_path or "").strip()
    if title and path:
        first = path.split(" > ")[0]
        if _same_title(first, title):
            path = " > ".join(path.split(" > ")[1:])
        return f"{title} > {path}" if path else title
    return title or path


def _same_title(a: str, b: str) -> bool:
    """True when two titles share >= 60% of the words of the shorter one
    ("Leave Policy (Version 3.0)" vs "Leave Policy v3.0")."""
    wa = set(re.findall(r"[a-z0-9]+", a.lower()))
    wb = set(re.findall(r"[a-z0-9]+", b.lower()))
    if not wa or not wb:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= 0.6


def chunk_document(
    title: str | None,
    sections: list[SectionInput],
    config: ChunkingConfig,
    tokenizer: SpanTokenizer,
) -> list[Chunk]:
    sections = [s for s in sections if s.text.strip()]
    if not sections:
        return []
    chunks: list[Chunk] = []

    def emit(text: str, a: int, b: int, secs: list[SectionInput], context: str) -> None:
        a, b = _clean_span(text, a, b)
        if a >= b:
            return
        body = text[a:b]
        p0, p1 = _pages(secs)
        chunk = Chunk(
            index=len(chunks),
            text=body,
            context=context if config.prepend_context else "",
            section_ordinals=[s.ordinal for s in secs],
            page_start=p0,
            page_end=p1,
            heading_path=secs[0].heading_path if len(secs) == 1 else None,
            content_tokens=tokenizer.count(body),
        )
        chunk.embed_tokens = tokenizer.count(chunk.embed_text)
        chunks.append(chunk)

    if config.strategy in ("fixed", "recursive"):
        doc = _Doc.build(sections)
        if config.strategy == "fixed":
            spans = _window_spans(tokenizer, doc.text, config.chunk_size, config.chunk_overlap)
        else:
            pieces = _split_recursive(tokenizer, doc.text, 0, config.chunk_size, _SEPARATORS)
            spans = _pack(tokenizer, doc.text, pieces, config.chunk_size, config.chunk_overlap)
        for a, b in spans:
            emit(doc.text, a, b, doc.covered(a, b), make_context(title, None))
        return chunks

    # structure-aware
    for sec in sections:
        context = make_context(title, sec.heading_path)
        budget = config.chunk_size
        if config.prepend_context:
            budget = max(16, config.chunk_size - tokenizer.count(context) - 1)
        if tokenizer.count(sec.text) <= budget:
            emit(sec.text, 0, len(sec.text), [sec], context)
            continue
        pieces = _split_recursive(tokenizer, sec.text, 0, budget, _SEPARATORS)
        overlap = min(config.chunk_overlap, budget // 2)
        for a, b in _pack(tokenizer, sec.text, pieces, budget, overlap):
            emit(sec.text, a, b, [sec], context)
    return chunks
