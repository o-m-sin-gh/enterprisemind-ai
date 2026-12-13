import pytest

from enterprisemind.ingestion.errors import ParseError
from enterprisemind.ingestion.parser import parse_document
from enterprisemind.ingestion.structure import build_sections

MD = """---
owner: HR
---
# Leave Policy

Intro paragraph.

## Annual Leave

Employees get 18 days.

### Carry Forward

Up to 10 days.

```python
# not a heading
x = 1
```

## Sick Leave

12 days.
"""


def test_markdown_sections_and_heading_paths():
    parsed = parse_document(MD.encode(), ".md")
    assert parsed.metadata["front_matter"] == {"owner": "HR"}
    sections = build_sections(parsed.blocks)
    paths = [s.heading_path for s in sections]
    assert paths == [
        "Leave Policy",
        "Leave Policy > Annual Leave",
        "Leave Policy > Annual Leave > Carry Forward",
        "Leave Policy > Sick Leave",
    ]
    carry = sections[2]
    assert "Up to 10 days." in carry.text and "# not a heading" in carry.text
    assert carry.level == 3


def test_txt_heading_inference():
    text = "LEAVE POLICY\n\nIntro text here.\n\nAnnual Leave\n============\nEighteen days.\n\nNOTE: lowercase here."
    sections = build_sections(parse_document(text.encode(), ".txt").blocks)
    assert [(s.heading, s.text) for s in sections] == [
        ("LEAVE POLICY", "Intro text here."),
        ("Annual Leave", "Eighteen days.\n\nNOTE: lowercase here."),
    ]


def test_utf8_bom_is_accepted():
    sections = build_sections(parse_document("\ufeff# T\n\nBody".encode(), ".md").blocks)
    assert sections[0].heading == "T"


def test_pdf_headings_pages_and_header_footer_removed(pdf_factory):
    pdf = pdf_factory(
        [
            [("Travel Policy", 20), ("", 0), ("Scope", 14), ("This policy covers travel.", 11)],
            [("Hotels", 14), ("Metro cities up to INR 7,000.", 11), ("", 0), ("Second para.", 11)],
            [("Per Diem", 14), ("INR 2,500 per day.", 11)],
        ],
        header="Orbitra | Travel | INTERNAL",
        footer=True,
    )
    parsed = parse_document(pdf, ".pdf")
    assert parsed.page_count == 3
    assert parsed.removed_edge_lines == 6  # 3 headers + 3 footers
    sections = build_sections(parsed.blocks)
    by_heading = {s.heading: s for s in sections}
    assert by_heading["Scope"].heading_path == "Travel Policy > Scope"
    assert by_heading["Hotels"].page_number == 2
    assert by_heading["Hotels"].text == "Metro cities up to INR 7,000.\n\nSecond para."
    assert by_heading["Per Diem"].page_number == 3
    all_text = " ".join(s.text for s in sections)
    assert "Page" not in all_text and "INTERNAL" not in all_text


def test_section_never_spans_pages(pdf_factory):
    pdf = pdf_factory(
        [[("Title", 18), ("Body on page one.", 11)], [("Continues on page two.", 11)]]
    )
    sections = build_sections(parse_document(pdf, ".pdf").blocks)
    assert [(s.heading, s.page_number) for s in sections] == [("Title", 1), ("Title", 2)]


def test_corrupted_pdf_raises_parse_error():
    with pytest.raises(ParseError) as exc:
        parse_document(b"%PDF-1.7\n garbage garbage", ".pdf")
    assert exc.value.code in {"corrupted_file", "no_text_extracted"}


def test_pdf_without_text_reports_no_text(pdf_factory):
    with pytest.raises(ParseError) as exc:
        parse_document(pdf_factory([[]]), ".pdf")
    assert exc.value.code == "no_text_extracted"


def test_pdf_bold_body_size_line_becomes_subheading():
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 80), "Benefits", fontsize=16)
    page.insert_text((50, 110), "5.2 Health Insurance", fontsize=11, fontname="hebo")  # bold
    page.insert_text((50, 130), "A family floater of INR 5 lakh covers employees.", fontsize=11)
    page.insert_text(
        (50, 160), "Bold sentence that ends with a period.", fontsize=11, fontname="hebo"
    )
    data = doc.tobytes()
    sections = build_sections(parse_document(data, ".pdf").blocks)
    assert sections[0].heading_path == "Benefits > 5.2 Health Insurance"
    assert "Bold sentence that ends with a period." in sections[0].text  # not a heading
