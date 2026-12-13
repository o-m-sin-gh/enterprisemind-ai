"""Parse and validate [S#] citations in a model answer."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from enterprisemind.rag.prompts import ABSTAIN_TEXT

# The prompt asks for "[S1]", but small models also write "[S1, S2]", "(S1)", "[Source S1]"
# or "according to S1". Any standalone upper-case S + number counts as a citation; it is
# validated against the ids that were actually in the prompt, so leniency cannot invent one.
CITE = re.compile(r"(?<![A-Za-z0-9])S(\d{1,3})(?![A-Za-z0-9])")
_LIST_TAIL = re.compile(r"\[\s*S\d+((?:\s*[,;]\s*\d+)+)\s*\]")  # "[S1, 2]"
_ABSTAIN = re.compile(
    r"^\W*(i\s+(do\s+not|don['’]t)\s+know|the\s+(provided\s+)?(sources|documents)\s+do\s+not"
    r"\s+(contain|mention|say|include|specify))",
    re.IGNORECASE,
)


@dataclass
class CitationCheck:
    cited: list[str] = field(default_factory=list)  # valid ids in order of first use
    invalid: list[str] = field(default_factory=list)  # ids not in the provided sources
    abstained: bool = False
    clarification: bool = False


def check(answer: str, valid_ids: set[str]) -> CitationCheck:
    res = CitationCheck()
    nums = [m.group(1) for m in CITE.finditer(answer)]
    for tail in _LIST_TAIL.findall(answer):
        nums += re.findall(r"\d+", tail)
    for num in nums:
        sid = f"S{int(num)}"
        target = res.cited if sid in valid_ids else res.invalid
        if sid not in target:
            target.append(sid)
    text = answer.strip()
    res.abstained = ABSTAIN_TEXT.lower().rstrip(".") in text.lower() or bool(_ABSTAIN.match(text))
    res.clarification = not res.abstained and not res.cited and text.endswith("?")
    return res


def strip_invalid(answer: str, invalid: list[str]) -> str:
    out = answer
    for sid in invalid:
        out = re.sub(rf"\[\s*{sid}\s*\]|(?<![A-Za-z0-9]){sid}(?![A-Za-z0-9])", "", out)
    return re.sub(r"\s{2,}", " ", out).strip()
