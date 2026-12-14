"""Parse the model's JSON action. Small models wrap JSON in prose or code fences, use single
quotes, or emit two objects; we take the first well-formed object and reject the rest."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


@dataclass
class Action:
    kind: str  # "tool" | "final" | "invalid"
    tool: str = ""
    args: dict = field(default_factory=dict)
    text: str = ""
    error: str = ""


def _first_object(text: str) -> str | None:
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start : i + 1]
        start = text.find("{", start + 1)
    return None


def parse_action(text: str) -> Action:
    m = _FENCE.search(text)
    candidate = _first_object(m.group(1) if m else text)
    if candidate is None:
        # No JSON at all: treat plain prose as the final answer (common with small models).
        stripped = text.strip()
        if stripped:
            return Action("final", text=stripped)
        return Action("invalid", error="empty response")
    try:
        obj = json.loads(candidate)
    except json.JSONDecodeError:
        try:
            obj = json.loads(candidate.replace("'", '"'))
        except json.JSONDecodeError as exc:
            return Action("invalid", error=f"invalid JSON: {exc.msg}")
    if not isinstance(obj, dict):
        return Action("invalid", error="expected a JSON object")
    if isinstance(obj.get("tool"), str):
        args = obj.get("args", obj.get("arguments", {}))
        return Action("tool", tool=obj["tool"].strip(), args=args if isinstance(args, dict) else {})
    if "final" in obj:
        return Action("final", text=str(obj["final"]).strip())
    return Action("invalid", error='expected {"tool": ...} or {"final": ...}')
