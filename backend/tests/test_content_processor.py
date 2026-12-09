"""
Unit tests for content_processor URL deduplication logic.
Tests _dedupe_by_url() without requiring API calls.
"""

from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from agents.content_processor import EvidenceBatch, _RawEvidence, _build_sources_block, _dedupe_by_url, extract_evidence
from schemas.schema import SearchResult, SubQuestion


def _make_result(url: str, title: str = "Title", query_id: str = "q1", sq_id: str = "sq_1") -> SearchResult:
    """Helper to create a SearchResult with minimal boilerplate."""
    return SearchResult(
        search_query_id=query_id,
        sub_question_id=sq_id,
        url=url,
        title=title,
        content="Some content here.",
        score=0.9,
    )


class TestDedupeByUrl:
    """Tests for URL-based deduplication of search results."""

    def test_no_duplicates_returns_all(self):
        results = [
            _make_result("https://a.com"),
            _make_result("https://b.com"),
            _make_result("https://c.com"),
        ]
        deduped = _dedupe_by_url(results)
        assert len(deduped) == 3

    def test_duplicate_urls_kept_only_once(self):
        results = [
            _make_result("https://a.com", title="First"),
            _make_result("https://b.com"),
            _make_result("https://a.com", title="Second"),
        ]
        deduped = _dedupe_by_url(results)
        assert len(deduped) == 2
        # First occurrence should be kept
        assert deduped[0].title == "First"
        assert deduped[1].url == "https://b.com"

    def test_all_same_url_returns_one(self):
        results = [_make_result("https://same.com") for _ in range(5)]
        deduped = _dedupe_by_url(results)
        assert len(deduped) == 1

    def test_empty_list_returns_empty(self):
        assert _dedupe_by_url([]) == []

    def test_single_result_returns_same(self):
        results = [_make_result("https://only.com")]
        deduped = _dedupe_by_url(results)
        assert len(deduped) == 1
        assert deduped[0].url == "https://only.com"

    def test_preserves_order(self):
        results = [
            _make_result("https://c.com"),
            _make_result("https://a.com"),
            _make_result("https://b.com"),
            _make_result("https://a.com"),  # duplicate
        ]
        deduped = _dedupe_by_url(results)
        assert [r.url for r in deduped] == [
            "https://c.com",
            "https://a.com",
            "https://b.com",
        ]


class TestExtractEvidence:
    @pytest.mark.anyio
    async def test_sorts_by_score_skips_seen_urls_truncates_and_filters_claims(self):
        sq = SubQuestion(id="sq_1", text="Compare latency", priority=1, parent_intent="comparison")
        results = [
            SearchResult(search_query_id="q1", sub_question_id="sq_1", url="https://seen.com", title="Seen", content="old", score=0.99),
        ] + [
            SearchResult(
                search_query_id="q1",
                sub_question_id="sq_1",
                url=f"https://site{i}.com",
                title=f"Site {i}",
                content="X" * 10000 if i == 7 else f"Body {i}",
                score=0.1 * i,
            )
            for i in range(1, 8)
        ]

        captured_prompts = []

        async def fake_ainvoke(messages):
            captured_prompts.append(messages[1][1])
            return EvidenceBatch(
                evidence=[
                    _RawEvidence(source_id="src_1", claim="  "),
                    _RawEvidence(source_id="src_1", claim="Top claim"),
                    _RawEvidence(source_id="src_1", claim="top claim"),
                    _RawEvidence(source_id="src_999", claim="Hallucinated source"),
                ]
            )

        mock_structured = MagicMock()
        mock_structured.ainvoke = AsyncMock(side_effect=fake_ainvoke)
        mock_chat = MagicMock()
        mock_chat.with_structured_output.return_value = mock_structured

        with patch("agents.content_processor.get_chat", return_value=mock_chat):
            evidence = await extract_evidence([sq], results, seen_urls_by_sq={"sq_1": {"https://seen.com"}})

        assert len(evidence) == 1
        assert evidence[0].source_url == "https://site7.com"
        assert evidence[0].claim == "Top claim"
        prompt = captured_prompts[0]
        assert "https://seen.com" not in prompt
        assert "https://site1.com" not in prompt  # lowest score dropped beyond top 6
        assert len(prompt) < 10000
        _, source_map = _build_sources_block([results[-1]])
        assert len(source_map) == 1

    @pytest.mark.anyio
    async def test_extract_evidence_prefers_higher_score_before_url_dedupe(self):
        sq = SubQuestion(id="sq_1", text="Rank check", priority=1, parent_intent="analysis")
        results = [
            SearchResult(search_query_id="q1", sub_question_id="sq_1", url="https://dup.com", title="Low", content="low body", score=0.2),
            SearchResult(search_query_id="q2", sub_question_id="sq_1", url="https://dup.com", title="High", content="high body", score=0.95),
        ]

        captured_prompts = []

        async def fake_ainvoke(messages):
            captured_prompts.append(messages[1][1])
            return EvidenceBatch(evidence=[_RawEvidence(source_id="src_1", claim="Chosen high")])

        mock_structured = MagicMock()
        mock_structured.ainvoke = AsyncMock(side_effect=fake_ainvoke)
        mock_chat = MagicMock()
        mock_chat.with_structured_output.return_value = mock_structured

        with patch("agents.content_processor.get_chat", return_value=mock_chat):
            evidence = await extract_evidence([sq], results)

        assert "High" in captured_prompts[0]
        assert evidence[0].source_title == "High"
