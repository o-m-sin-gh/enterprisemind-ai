"""Render the PDF documents of the synthetic corpus from their Markdown sources.

Why generate PDFs instead of committing them? The Markdown source is reviewable in git, and
the generated PDFs deliberately include real-world PDF artefacts that the ingestion pipeline
must handle: multiple pages, a running header and a "Page N of M" footer on every page, and
headings that are only recognisable by font size.

Output is deterministic (fixed metadata dates, no random document ID), so checksums are
stable across runs and machines with the same PyMuPDF version.

Usage (PowerShell):  python scripts/build_corpus.py
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

import pymupdf as fitz  # PyMuPDF (imported under its classic alias)
import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "data" / "documents" / "pdf_sources"
OUT_DIR = ROOT / "data" / "documents" / "corpus"
MANIFEST = ROOT / "data" / "documents" / "manifest.yaml"

CSS = """
body { font-family: sans-serif; font-size: 11.5pt; line-height: 1.5; }
h1 { font-size: 20pt; margin-bottom: 8pt; }
h2 { font-size: 14pt; margin-top: 12pt; margin-bottom: 4pt; }
h3 { font-size: 12pt; margin-top: 8pt; margin-bottom: 3pt; }
p, li { margin-bottom: 4pt; }
"""
PAGE = fitz.paper_rect("a4")
CONTENT = PAGE + (72, 80, -72, -80)


def _inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)


def markdown_to_html(md: str) -> str:
    """Tiny Markdown subset converter (headings, paragraphs, ordered/unordered lists)."""
    out: list[str] = []
    list_tag: str | None = None
    para: list[str] = []

    def close_para() -> None:
        if para:
            out.append(f"<p>{_inline(' '.join(para))}</p>")
            para.clear()

    def close_list() -> None:
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    for line in md.splitlines():
        stripped = line.strip()
        heading = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        ul = re.match(r"^[-*]\s+(.*)$", stripped)
        ol = re.match(r"^\d+\.\s+(.*)$", stripped)
        if heading:
            close_para()
            close_list()
            level = len(heading.group(1))
            out.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
        elif ul or ol:
            close_para()
            tag = "ul" if ul else "ol"
            if list_tag != tag:
                close_list()
                out.append(f"<{tag}>")
                list_tag = tag
            out.append(f"<li>{_inline((ul or ol).group(1))}</li>")
        elif not stripped:
            close_para()
            close_list()
        else:
            close_list()
            para.append(stripped)
    close_para()
    close_list()
    return "\n".join(out)


def render_pdf(
    md_text: str, out_path: Path, title: str, classification: str, updated_on: str
) -> int:
    story = fitz.Story(html=markdown_to_html(md_text), user_css=CSS)
    writer_path = out_path.with_suffix(".tmp.pdf")
    writer = fitz.DocumentWriter(str(writer_path))
    more = True
    while more:
        device = writer.begin_page(PAGE)
        more, _ = story.place(CONTENT)
        story.draw(device)
        writer.end_page()
    writer.close()

    doc = fitz.open(writer_path)
    total = doc.page_count
    header = f"Orbitra Solutions | {title} | {classification.upper()}"
    for i, page in enumerate(doc, start=1):
        page.insert_text((60, 40), header, fontsize=8, fontname="helv", color=(0.4, 0.4, 0.4))
        footer = f"Synthetic demo document - not real company data. Page {i} of {total}"
        page.insert_text(
            (60, PAGE.height - 35), footer, fontsize=8, fontname="helv", color=(0.4, 0.4, 0.4)
        )
    ymd = updated_on.replace("-", "")
    doc.set_metadata(
        {
            "title": title,
            "author": "Orbitra Solutions (fictional)",
            "subject": "EnterpriseMind AI synthetic corpus",
            "creator": "EnterpriseMind build_corpus.py",
            "producer": "PyMuPDF",
            "creationDate": f"D:{ymd}000000",
            "modDate": f"D:{ymd}000000",
        }
    )
    doc.save(out_path, garbage=4, deflate=True, no_new_id=True)
    doc.close()
    writer_path.unlink(missing_ok=True)
    return total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    manifest = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    built = 0
    for entry in manifest["documents"]:
        if not entry["filename"].endswith(".pdf"):
            continue
        src = SRC_DIR / (Path(entry["filename"]).stem + ".md")
        if not src.exists():
            print(f"missing source for {entry['filename']}: {src}", file=sys.stderr)
            return 1
        pages = render_pdf(
            src.read_text(encoding="utf-8"),
            args.out_dir / entry["filename"],
            entry["title"],
            entry["access_level"],
            str(entry["updated_on"]),
        )
        built += 1
        print(f"built {entry['filename']}: {pages} pages")
    print(f"{built} PDF(s) written to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
