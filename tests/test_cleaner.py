from enterprisemind.ingestion.cleaner import (
    clean_text,
    detect_repeated_edge_lines,
    edge_line_key,
    split_sentences,
    unwrap_lines,
)
from enterprisemind.ingestion.tokens import RegexTokenCounter


def test_unicode_normalisation():
    raw = "Re\ufb01ned po\u00adlicy\u00a0text\u200b with full\uff37idth"
    assert clean_text(raw) == "Refined policy text with fullWidth"


def test_whitespace_and_blank_lines():
    assert clean_text("a   b\t c\r\n\r\n\r\n\r\nd  ") == "a b c\n\nd"


def test_line_end_hyphen_kept_when_rejoining():
    assert clean_text("high-\ncost cities") == "high-cost cities"


def test_preserves_numbers_and_punctuation():
    text = "Annual leave: 18 days (1.5/month). VPN-809 uses UDP 500/4500."
    assert clean_text(text) == text


def test_unwrap_lines_keeps_list_items():
    assert unwrap_lines("This is a\nwrapped line.\n- item one\n- item\ntwo") == (
        "This is a wrapped line.\n- item one\n- item two"
    )


def test_header_footer_detection_ignores_page_numbers():
    pages = [["ACME | Policy | INTERNAL", "Body A", "more", f"Page {i} of 3"] for i in (1, 2, 3)]
    pages[1][1] = "Different body"
    drop = detect_repeated_edge_lines(pages, min_pages=2, min_page_fraction=0.6, edge_lines=1)
    assert edge_line_key("Page 2 of 3") in drop
    assert edge_line_key("ACME | Policy | INTERNAL") in drop
    assert edge_line_key("more") not in drop  # not at an edge position


def test_header_footer_detection_needs_enough_pages():
    assert detect_repeated_edge_lines([["Header", "x"]], min_pages=2) == set()


def test_sentence_split_handles_abbreviations_and_decimals():
    text = "Employees get 1.5 days per month, e.g. in OrbitHR. Contact Dr. Rao for help! Is it 18? Yes."
    assert split_sentences(text) == [
        "Employees get 1.5 days per month, e.g. in OrbitHR.",
        "Contact Dr. Rao for help!",
        "Is it 18?",
        "Yes.",
    ]


def test_regex_token_counter():
    c = RegexTokenCounter()
    assert c.tokenize("VPN-809 failed.") == ["VPN", "-", "809", "failed", "."]
    assert c.count("") == 0
