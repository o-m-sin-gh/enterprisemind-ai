"""Token counting.

A *token* is the unit a model actually sees. Different models tokenise differently
(WordPiece for BERT/MiniLM, SentencePiece/BPE for Llama/Gemini), so a token count is only
exact for one specific tokenizer.

Phase 1 only needs counts for statistics, so we use a deterministic regex approximation
(words + individual punctuation marks) that runs offline. Phase 2 plugs in the embedding
model's own tokenizer through the same ``TokenCounter`` protocol, because chunk sizes must
be measured in the tokens of the model that will embed them.
"""

from __future__ import annotations

import re
from typing import Protocol

_TOKEN_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


class TokenCounter(Protocol):
    name: str

    def count(self, text: str) -> int: ...


class RegexTokenCounter:
    name = "regex-word-punct-v1"

    def count(self, text: str) -> int:
        return len(_TOKEN_RE.findall(text))

    def tokenize(self, text: str) -> list[str]:
        return _TOKEN_RE.findall(text)


def get_token_counter(kind: str = "regex") -> TokenCounter:
    if kind == "regex":
        return RegexTokenCounter()
    raise ValueError(f"Unknown tokenizer kind: {kind}")
