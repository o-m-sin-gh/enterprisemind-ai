"""Text analysis for keyword retrieval: tokenisation, stop words and light stemming.

Kept deliberately small and transparent (no NLTK download): the point of the keyword
retriever is exact-term matching, which dense embeddings are weak at, e.g. "P1",
"VPN-809", "Form HR-12", "ISO 27001".

Identifier handling: "vpn-809" is indexed as the compound token AND its parts ("vpn",
"809"), so a query for either form matches.
"""

from __future__ import annotations

import re

# Small English stop-word list (articles, pronouns, auxiliaries, prepositions). Question
# words are removed too: "how many days" should match on "days", not on "how".
STOPWORDS = frozenset(
    """
    a an the and or but if then else of to in on at by for with from into onto about as is
    are was were be been being am do does did done have has had having i me my we our you
    your he she it its they them their this that these those there here what which who whom
    whose when where why how can could should would will shall may might must not no nor so
    than too very just also any all each both few more most other some such only own same
    s t up down out over under again further once per via get got
    """.split()  # noqa: SIM905  (readable as a block)
)

_TOKEN = re.compile(r"[a-z0-9]+(?:[-_/.][a-z0-9]+)*")


def stem(word: str) -> str:
    """Conservative suffix stripping (a tiny subset of Porter). Identifiers (anything with a
    digit) and words of 3 letters or fewer are never changed; 4-letter words only lose a
    plural "s" ("days" -> "day")."""
    if len(word) <= 3 or not word.isalpha():
        return word
    if len(word) == 4:
        return word[:-1] if word.endswith("s") and not word.endswith(("ss", "us", "is")) else word
    for suffix, repl in (
        ("ational", "ate"),
        ("ization", "ize"),
        ("iveness", "ive"),
        ("fulness", "ful"),
        ("ments", "ment"),
        ("ies", "y"),
        ("sses", "ss"),
        ("ing", ""),
        ("ed", ""),
        ("es", "e"),
        ("s", ""),
    ):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "s" and word.endswith(("ss", "us", "is")):
                return word
            return word[: len(word) - len(suffix)] + repl
    return word


def analyze(text: str) -> list[str]:
    """Lowercase, tokenise, expand compound identifiers, drop stop words, stem."""
    out: list[str] = []
    for m in _TOKEN.finditer(text.lower()):
        tok = m.group(0).strip(".")
        if not tok:
            continue
        parts = re.split(r"[-_/.]", tok)
        if len(parts) > 1:
            out.append(tok)
            out.extend(stem(p) for p in parts if p and p not in STOPWORDS)
        elif tok not in STOPWORDS:
            out.append(stem(tok))
    return out
