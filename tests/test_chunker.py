import pytest

from enterprisemind.ingestion.chunker import (
    ChunkingConfig,
    SectionInput,
    chunk_document,
    make_context,
)
from enterprisemind.ingestion.tokens import RegexTokenCounter

TOK = RegexTokenCounter()


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


SECTIONS = [
    SectionInput(0, "Intro text about the policy.", "Policy", "Policy", 1),
    SectionInput(1, words(60, "a") + ". " + words(60, "b") + ".", "Long", "Policy > Long", 1),
    SectionInput(2, "Short final section.", "End", "Policy > End", 2),
]


@pytest.mark.parametrize("strategy", ["fixed", "recursive", "structure"])
def test_chunks_respect_size_and_cover_all_sections(strategy):
    cfg = ChunkingConfig(strategy, chunk_size=40, chunk_overlap=8)
    chunks = chunk_document("Policy", SECTIONS, cfg, TOK)
    assert chunks
    assert all(c.content_tokens <= 40 for c in chunks)
    assert {o for c in chunks for o in c.section_ordinals} == {0, 1, 2}
    assert [c.index for c in chunks] == list(range(len(chunks)))
    text = " ".join(c.text for c in chunks)
    for token in ("a0", "a59", "b0", "b59", "Short"):
        assert token in text  # nothing lost


def test_fixed_windows_overlap_exactly():
    sec = [SectionInput(0, words(100), "S", "S", 1)]
    chunks = chunk_document("T", sec, ChunkingConfig("fixed", 30, 10, prepend_context=False), TOK)
    first, second = chunks[0].text.split(), chunks[1].text.split()
    assert first[-10:] == second[:10]
    assert len(chunks) == 5  # windows start at 0, 20, 40, 60, 80


def test_structure_chunks_never_mix_sections_and_carry_context():
    chunks = chunk_document("Leave Policy v3.0", SECTIONS, ChunkingConfig("structure", 40, 8), TOK)
    assert all(len(c.section_ordinals) == 1 for c in chunks)
    long_chunks = [c for c in chunks if c.section_ordinals == [1]]
    assert len(long_chunks) >= 3  # the long section was split
    # "Policy" (the document H1) matches the title, so it is not repeated in the context
    assert all(c.context == "Leave Policy v3.0 > Long" for c in long_chunks)
    assert all(c.embed_tokens <= 40 for c in chunks)  # context counted in the budget
    assert chunks[0].embed_text.startswith("Leave Policy v3.0")


def test_recursive_prefers_sentence_boundaries():
    sec = [SectionInput(0, "First sentence here. Second sentence here. Third one.", "S", "S")]
    chunks = chunk_document("T", sec, ChunkingConfig("recursive", 16, 0, False), TOK)
    assert all(c.text.endswith(".") for c in chunks)


def test_page_ranges_follow_sections():
    chunks = chunk_document("T", SECTIONS, ChunkingConfig("fixed", 400, 0), TOK)
    assert len(chunks) == 1
    assert (chunks[0].page_start, chunks[0].page_end) == (1, 2)


def test_no_context_option():
    chunks = chunk_document("T", SECTIONS, ChunkingConfig("structure", 200, 0, False), TOK)
    assert all(c.context == "" and c.embed_text == c.text for c in chunks)


def test_empty_input():
    assert chunk_document("T", [SectionInput(0, "   ")], ChunkingConfig(), TOK) == []


@pytest.mark.parametrize("size,overlap", [(8, 0), (100, 100), (100, -1)])
def test_invalid_config(size, overlap):
    with pytest.raises(ValueError):
        ChunkingConfig("fixed", size, overlap)


def test_make_context_does_not_repeat_title():
    assert make_context("Leave Policy v3.0", "Leave Policy (Version 3.0) > 2.1 Carry Forward") == (
        "Leave Policy v3.0 > 2.1 Carry Forward"
    )
    assert make_context("HR FAQ", "WHEN IS SALARY PAID?") == "HR FAQ > WHEN IS SALARY PAID?"
    assert make_context(None, None) == ""
