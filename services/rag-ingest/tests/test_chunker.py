"""Fixture word counter validates section-level assembly, not the deployed tokenizer."""

import re
from itertools import pairwise

from rag_ingest.chunker import (
    ChunkLimitExceeded,
    MarkdownSection,
    TokenCounter,
    chunk_markdown,
    chunk_sections,
)
from rag_ingest.schemas import CHUNK_OVERLAP_TOKENS, CHUNK_TOKENS


class WordCounter(TokenCounter):
    def count(self, text: str) -> int:
        return len(text.split())


def test_more_than_budget_repeats_64_token_overlap_inside_the_section():
    source = " ".join(f"w{i}" for i in range(1600))
    chunks = chunk_sections(
        [MarkdownSection("Lesson", ("Lesson",), source, 4)], token_counter=WordCounter()
    )
    assert CHUNK_TOKENS == 512 and CHUNK_OVERLAP_TOKENS == 64
    assert len(chunks) > 1
    assert all(0 < chunk.tokens <= CHUNK_TOKENS for chunk in chunks)
    assert all(chunk.heading == "Lesson" and chunk.page_number == 4 for chunk in chunks)
    assert [chunk.ordinal for chunk in chunks] == list(range(len(chunks)))
    for old, new in pairwise(chunks):
        assert new.content.split()[:64] == old.content.split()[-64:]


def test_tiny_sentences_assemble_without_reordering_or_losing_the_overlap():
    prose = " ".join(f"Synthetic sentence {i}." for i in range(500))
    chunks = chunk_sections(
        [MarkdownSection("Lesson", ("Lesson",), prose, 2)], token_counter=WordCounter()
    )
    assert len(chunks) > 1 and all(chunk.tokens <= 512 for chunk in chunks)
    assert any(chunk.tokens >= 448 for chunk in chunks)
    for old, new in pairwise(chunks):
        assert 0 < new.tokens <= 512
        assert new.content.split()[0] in old.content.split()
        old_ids = re.findall(r"\d+\.", old.content)
        new_ids = re.findall(r"\d+\.", new.content)
        assert new_ids[0] in old_ids


def test_markdown_has_heading_and_page_metadata_not_other_sections():
    text = (
        "# Reading\n\n"
        "<!-- page: 1 -->\n"
        "alpha beta gamma.\n\n"
        "## Vocabulary\n\n"
        "delta epsilon zeta.\n\n"
        "<!-- page: 3 -->\n"
        "eta theta iota.\n"
    )
    chunks = chunk_markdown(text, filename="synthetic-notes.md", token_counter=WordCounter())
    assert [chunk.page_number for chunk in chunks] == [None, 1, 1, 3]
    assert [chunk.heading for chunk in chunks] == ["Reading", "Reading", "Vocabulary", "Vocabulary"]
    assert chunks[1].heading_path == ("Reading",)
    assert chunks[2].heading_path == ("Reading", "Vocabulary")
    assert "delta epsilon zeta" in chunks[2].content
    assert "eta theta iota" in chunks[3].content
    assert "<!-- page" not in "".join(chunk.content for chunk in chunks)
    assert chunks[0].content.startswith("# Reading")
    assert "<script" not in "".join(chunk.content for chunk in chunks)


def test_markdown_skips_blank_and_respects_fences_and_page_markers():
    chunks = chunk_markdown("# Reading\n", filename="empty.md", token_counter=WordCounter())
    assert len(chunks) == 1 and chunks[0].content.startswith("# Reading")
    fenced = chunk_markdown(
        "# Notes\n\n```text\n## Not a heading\n<!-- page: 9 -->\nSynthetic code.\n```\n",
        filename="lesson.md",
        token_counter=WordCounter(),
    )
    assert fenced[0].heading == "Notes" and fenced[0].page_number is None
    assert "## Not a heading" in fenced[0].content
    paged = chunk_markdown(
        "<!-- page: 7 -->\nSynthetic text.", filename="page.md", token_counter=WordCounter()
    )
    assert paged[0].page_number == 7


def test_multiple_sections_never_borrow_previous_overlap():
    sections = [
        MarkdownSection("One", ("One",), " ".join(f"a{i}" for i in range(1200)), 1),
        MarkdownSection("Two", ("Two",), " ".join(f"b{i}" for i in range(100)), 2),
    ]
    chunks = chunk_sections(sections, token_counter=WordCounter())
    assert chunks[-1].content == sections[1].text
    assert "a" not in chunks[-1].content


def test_chunk_policy_is_fixed_and_malformed_blocks_fail_without_truncation():
    for kwargs in ({"max_tokens": 513}, {"overlap_tokens": 63}):
        try:
            chunk_sections([], token_counter=WordCounter(), **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError("Policy must not be overridden by a request")
    try:
        chunk_markdown("```\nSynthetic code\n", filename="lesson.md", token_counter=WordCounter())
    except ChunkLimitExceeded:
        pass
    else:
        raise AssertionError("Unclosed fence must be an error, not silently stored")


def test_over_budget_indivisible_block_fails_closed():
    class OverBudget(TokenCounter):
        def count(self, text: str) -> int:
            return 513

    try:
        chunk_sections([MarkdownSection("One", ("One",), "x", None)], token_counter=OverBudget())
    except ChunkLimitExceeded:
        pass
    else:
        raise AssertionError("No chunk may exceed 512 counted tokens")
