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

    def token_spans(self, text: str) -> list[tuple[int, int]]:
        return [m.span() for m in _TOKEN_RE.finditer(text)]


class HFTokenCounter:
    """Counts tokens with a Hugging Face *fast* tokenizer (e.g. the embedding model's own
    WordPiece tokenizer). Special tokens ([CLS], [SEP]) are excluded from counts; callers
    add them when checking the model's maximum sequence length."""

    def __init__(self, tokenizer, name: str) -> None:
        self._tok = tokenizer
        self.name = name

    def count(self, text: str) -> int:
        return len(self._tok(text, add_special_tokens=False)["input_ids"])

    def token_spans(self, text: str) -> list[tuple[int, int]]:
        enc = self._tok(text, add_special_tokens=False, return_offsets_mapping=True)
        return [tuple(span) for span in enc["offset_mapping"]]


def get_token_counter(kind: str = "regex") -> TokenCounter:
    if kind == "regex":
        return RegexTokenCounter()
    raise ValueError(f"Unknown tokenizer kind: {kind}")
