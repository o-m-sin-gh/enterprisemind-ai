"""Turn retrieved chunks into a numbered, token-budgeted source list for the prompt."""

from __future__ import annotations

import re
from dataclasses import dataclass

from enterprisemind.retrieval.base import SearchHit

# A source must not be able to close its own <source> tag and inject text that looks like
# it came from outside the sources block (indirect prompt injection).
_TAGS = re.compile(r"</?\s*(sources?|system|instructions?)\b[^>]*>", re.IGNORECASE)


def sanitize(text: str) -> str:
    return _TAGS.sub("[removed tag]", text)


@dataclass
class Source:
    sid: str  # "S1", "S2", ... stable within one answer
    hit: SearchHit
    tokens: int


@dataclass
class BuiltContext:
    sources: list[Source]
    tokens: int
    dropped: int  # hits left out because the budget was full

    def by_id(self) -> dict[str, Source]:
        return {s.sid: s for s in self.sources}


def build_context(hits: list[SearchHit], budget_tokens: int) -> BuiltContext:
    """Keep hits in rank order until the token budget is spent. Token counts are the
    embedding tokenizer's (stored per chunk), a close-enough proxy for the LLM's own."""
    sources: list[Source] = []
    used = dropped = 0
    seen: set[str] = set()
    for h in hits:
        if h.chunk_id in seen:
            continue
        seen.add(h.chunk_id)
        cost = h.content_tokens + 12  # + header line and tags
        if used + cost > budget_tokens:
            dropped += 1
            continue
        sources.append(Source(f"S{len(sources) + 1}", h, cost))
        used += cost
    return BuiltContext(sources, used, dropped)


def render_sources(ctx: BuiltContext) -> str:
    """Each source starts with its id in the exact form the model must cite ("[S1]"):
    small models copy a visible pattern far more reliably than they follow an attribute."""
    parts = []
    for s in ctx.sources:
        h = s.hit
        pages = f", pages {h.page_start}-{h.page_end or h.page_start}" if h.page_start else ""
        section = sanitize(h.heading_path or h.title)
        parts.append(
            f"[{s.sid}] ({h.external_id or h.document_id}: {section}{pages})\n{sanitize(h.content)}"
        )
    return "<sources>\n" + "\n\n".join(parts) + "\n</sources>"
