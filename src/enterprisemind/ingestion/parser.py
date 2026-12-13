"""Format-specific text extraction into a common list of structural ``Block`` objects.

Each parser keeps the information later stages need for citations: page numbers (PDF) and
heading levels (all formats). Parsers never execute anything inside a document: PyMuPDF is
used only for text extraction, so embedded JavaScript, links or form actions are ignored.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pymupdf as fitz  # PyMuPDF (imported under its classic alias)
import yaml

from enterprisemind.ingestion.cleaner import (
    clean_text,
    detect_repeated_edge_lines,
    edge_line_key,
    unwrap_lines,
)
from enterprisemind.ingestion.errors import ParseError


@dataclass
class Block:
    text: str
    kind: str = "paragraph"  # "heading" | "paragraph"
    level: int | None = None  # heading level (1 = top)
    page_number: int | None = None


@dataclass
class ParsedDocument:
    blocks: list[Block]
    page_count: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    removed_edge_lines: int = 0


@dataclass
class ParserOptions:
    unicode_form: str = "NFKC"
    join_hyphenation: bool = True
    header_footer_enabled: bool = True
    hf_min_pages: int = 2
    hf_min_page_fraction: float = 0.6
    hf_edge_lines: int = 2
    pdf_heading_size_ratio: float = 1.15
    max_heading_chars: int = 120

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> ParserOptions:
        cleaning = cfg.get("cleaning", {})
        hf = cleaning.get("header_footer", {})
        structure = cfg.get("structure", {})
        return cls(
            unicode_form=cleaning.get("unicode_form", "NFKC"),
            join_hyphenation=cleaning.get("join_hyphenated_linebreaks", True),
            header_footer_enabled=hf.get("enabled", True),
            hf_min_pages=hf.get("min_pages", 2),
            hf_min_page_fraction=hf.get("min_page_fraction", 0.6),
            hf_edge_lines=hf.get("edge_lines", 2),
            pdf_heading_size_ratio=structure.get("pdf_heading_size_ratio", 1.15),
            max_heading_chars=structure.get("max_heading_chars", 120),
        )


def parse_document(
    data: bytes, file_type: str, options: ParserOptions | None = None
) -> ParsedDocument:
    options = options or ParserOptions()
    if file_type == ".pdf":
        return parse_pdf(data, options)
    text = data.decode("utf-8-sig")
    if file_type == ".md":
        return parse_markdown(text, options)
    if file_type == ".txt":
        return parse_txt(text, options)
    raise ParseError(f"No parser for {file_type}", code="unsupported_type")


# --------------------------------------------------------------------------- PDF


def _pdf_date(raw: str | None) -> str | None:
    # PDF dates look like "D:20250114093000+05'30'"
    if not raw:
        return None
    m = re.match(r"D?:?(\d{4})(\d{2})(\d{2})", raw)
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    except ValueError:
        return None


def parse_pdf(data: bytes, options: ParserOptions) -> ParsedDocument:
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:  # PyMuPDF raises several types for corrupt input
        raise ParseError(
            "The PDF could not be opened (corrupted or invalid).", code="corrupted_file"
        ) from exc
    with doc:
        if doc.needs_pass:
            raise ParseError("Encrypted PDFs are not supported.", code="encrypted_pdf")
        meta = doc.metadata or {}
        # Pass 1: collect lines with font sizes per page.
        pages: list[list[tuple[str, float, float, float, bool]]] = []  # text,size,y0,y1,bold
        size_chars: Counter[float] = Counter()
        try:
            for page in doc:
                lines: list[tuple[str, float, float, float, bool]] = []
                pdict = page.get_text("dict", sort=True)
                for block in pdict.get("blocks", []):
                    if block.get("type") != 0:  # 0 = text, 1 = image
                        continue
                    for line in block.get("lines", []):
                        spans = line.get("spans", [])
                        text = "".join(s.get("text", "") for s in spans).strip()
                        if not text:
                            continue
                        size = round(max(s.get("size", 0.0) for s in spans), 1)
                        y0, y1 = line["bbox"][1], line["bbox"][3]
                        # PyMuPDF span flag bit 4 (value 16) marks a bold font.
                        bold = all(
                            s.get("flags", 0) & 16 for s in spans if s.get("text", "").strip()
                        )
                        lines.append((text, size, y0, y1, bold))
                pages.append(lines)
        except Exception as exc:
            raise ParseError("Text extraction failed for this PDF.", code="corrupted_file") from exc

    page_count = len(pages)
    drop: set[str] = set()
    if options.header_footer_enabled:
        drop = detect_repeated_edge_lines(
            [[t for t, *_ in p] for p in pages],
            min_pages=options.hf_min_pages,
            min_page_fraction=options.hf_min_page_fraction,
            edge_lines=options.hf_edge_lines,
        )
    # The body font size is the size carrying the most characters, measured *after* removing
    # running headers/footers (small repeated text would otherwise skew it on short docs).
    for page_lines in pages:
        for text, size, _, _, _ in page_lines:
            if edge_line_key(text) not in drop:
                size_chars[size] += len(text)
    if not size_chars:
        raise ParseError(
            "No extractable text found (the PDF may be scanned images; OCR is not enabled).",
            code="no_text_extracted",
        )
    body_size = size_chars.most_common(1)[0][0]

    heading_sizes = sorted(
        {s for s in size_chars if s >= body_size * options.pdf_heading_size_ratio}, reverse=True
    )
    level_of = {s: i + 1 for i, s in enumerate(heading_sizes)}
    # Bold, short, body-sized lines that do not end like a sentence are treated as the
    # lowest heading level (e.g. "5.1 Payroll" rendered in bold at roughly body size).
    bold_level = len(heading_sizes) + 1

    blocks: list[Block] = []
    removed = 0
    for page_no, lines in enumerate(pages, start=1):
        # Group consecutive lines into paragraphs: a new block starts when the role changes
        # (heading level vs body) or the vertical gap exceeds ~half a line (paragraph break).
        current: list[str] = []
        current_key: tuple[int, int | None] | None = None
        prev_y1: float | None = None
        para_no = 0

        def flush(page_no: int = page_no) -> None:
            nonlocal current, current_key
            if current and current_key is not None:
                level = current_key[1]
                raw = "\n".join(current)
                text = clean_text(
                    raw, form=options.unicode_form, join_hyphenation=options.join_hyphenation
                )
                if level is not None:
                    blocks.append(Block(" ".join(text.split()), "heading", level, page_no))
                else:
                    blocks.append(Block(unwrap_lines(text), "paragraph", None, page_no))
            current, current_key = [], None

        for text, size, y0, y1, bold in lines:
            if edge_line_key(text) in drop:
                removed += 1
                continue
            short = len(text) <= options.max_heading_chars
            level = level_of.get(size) if short else None
            if (
                level is None
                and bold
                and short
                and size >= body_size
                and not text.rstrip().endswith((".", ",", ";", ":"))
            ):
                level = bold_level
            if prev_y1 is not None and (y0 - prev_y1) > 0.45 * size:
                para_no += 1
            prev_y1 = y1
            key = (para_no, level)
            if key != current_key:
                flush()
                current_key = key
            current.append(text)
        flush()

    blocks = [b for b in blocks if b.text]
    metadata = {
        "pdf_title": (meta.get("title") or "").strip() or None,
        "pdf_author": (meta.get("author") or "").strip() or None,
        "pdf_created": _pdf_date(meta.get("creationDate")),
        "pdf_modified": _pdf_date(meta.get("modDate")),
        "body_font_size": body_size,
    }
    return ParsedDocument(blocks, page_count, {k: v for k, v in metadata.items() if v}, removed)


# --------------------------------------------------------------------------- Markdown

_FRONT_MATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_ATX_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def parse_markdown(text: str, options: ParserOptions) -> ParsedDocument:
    text = clean_text(text, form=options.unicode_form, join_hyphenation=False)
    metadata: dict[str, Any] = {}
    padded = text + "\n"
    m = _FRONT_MATTER_RE.match(padded)
    if m:
        try:
            fm = yaml.safe_load(m.group(1))
            if isinstance(fm, dict):
                metadata["front_matter"] = {str(k): str(v) for k, v in fm.items()}
        except yaml.YAMLError:
            pass
        text = padded[m.end() :]

    blocks: list[Block] = []
    para: list[str] = []
    in_code = False

    def flush() -> None:
        if para:
            blocks.append(Block("\n".join(para).strip(), "paragraph"))
            para.clear()

    for line in text.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
            para.append(line)
            continue
        if in_code:
            para.append(line)
            continue
        h = _ATX_RE.match(line)
        if h:
            flush()
            blocks.append(Block(h.group(2).strip(), "heading", len(h.group(1))))
        elif not line.strip():
            flush()
        else:
            para.append(line)
    flush()
    return ParsedDocument([b for b in blocks if b.text], None, metadata)


# --------------------------------------------------------------------------- Plain text

_UNDERLINE_RE = re.compile(r"^(=+|-+)$")


def _is_caps_heading(line: str, max_chars: int) -> bool:
    letters = [c for c in line if c.isalpha()]
    return (
        0 < len(line) <= max_chars
        and len(letters) >= 3
        and all(c.isupper() for c in letters)
        and not line.endswith((".", ","))
    )


def parse_txt(text: str, options: ParserOptions) -> ParsedDocument:
    """Plain text has no markup, so headings are inferred: an ALL-CAPS line on its own, or a
    line underlined with ``====`` (level 1) / ``----`` (level 2)."""
    text = clean_text(text, form=options.unicode_form, join_hyphenation=options.join_hyphenation)
    blocks: list[Block] = []
    for chunk in re.split(r"\n\s*\n", text):
        lines = [ln for ln in chunk.split("\n") if ln.strip()]
        if not lines:
            continue
        if len(lines) >= 2 and _UNDERLINE_RE.match(lines[1]):
            level = 1 if lines[1].startswith("=") else 2
            blocks.append(Block(lines[0], "heading", level))
            lines = lines[2:]
        elif _is_caps_heading(lines[0], options.max_heading_chars):
            blocks.append(Block(lines[0], "heading", 1))
            lines = lines[1:]
        if lines:
            blocks.append(Block(unwrap_lines("\n".join(lines)), "paragraph"))
    return ParsedDocument(blocks, None, {})
