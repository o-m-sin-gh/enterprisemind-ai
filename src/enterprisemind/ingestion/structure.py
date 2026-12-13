"""Turn a flat list of blocks into structure-preserving sections.

A section is the body text under one heading on one page. Keeping the heading path
("Leave Policy > Annual Leave > Carry Forward") and page number on every section is what
later makes precise citations possible ("leave_policy.md, section Carry Forward").
"""

from __future__ import annotations

from dataclasses import dataclass

from enterprisemind.ingestion.parser import Block

HEADING_PATH_SEP = " > "


@dataclass
class Section:
    text: str
    heading: str | None
    heading_path: str | None
    level: int | None
    page_number: int | None


def build_sections(blocks: list[Block]) -> list[Section]:
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []  # (level, heading)
    body: list[str] = []
    page: int | None = None

    def flush() -> None:
        if body:
            heading = stack[-1][1] if stack else None
            level = stack[-1][0] if stack else None
            path = HEADING_PATH_SEP.join(h for _, h in stack) if stack else None
            sections.append(Section("\n\n".join(body), heading, path, level, page))
            body.clear()

    for block in blocks:
        if block.page_number != page and body:
            flush()  # never let one section span two pages: citations need one page number
        page = block.page_number if block.page_number is not None else page
        if block.kind == "heading":
            flush()
            level = block.level or 1
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, block.text))
        else:
            body.append(block.text)
    flush()
    return sections
