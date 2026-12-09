"""
Unit tests for search_executor quality filtering logic.
Tests _is_low_quality_content() without requiring API calls.
"""

import pytest
from agents.search_executor import _is_low_quality_content


class TestIsLowQualityContent:
    """Tests for the content quality filter."""

    def test_empty_content_is_low_quality(self):
        assert _is_low_quality_content("") is True
        assert _is_low_quality_content(None) is True

    def test_short_content_is_low_quality(self):
        assert _is_low_quality_content("Too short.") is True
        assert _is_low_quality_content("a" * 199) is True

    def test_sufficient_length_passes(self):
        content = "This is a well-written article about machine learning. " * 20
        assert _is_low_quality_content(content) is False

    def test_pdf_artifact_markers_detected(self):
        """Content with PDF internal structure tokens should be flagged."""
        content = "a" * 300 + " endobj stream xref trailer"
        assert _is_low_quality_content(content) is True

    def test_pdf_xmp_metadata_detected(self):
        content = "a" * 300 + " <rdf:rdf> some metadata content here"
        assert _is_low_quality_content(content) is True

    def test_link_heavy_content_is_low_quality(self):
        """Content dominated by markdown links should be flagged."""
        links = " ".join([f"[link{i}](https://example.com/{i})" for i in range(50)])
        # Pad slightly so it meets minimum length
        content = links + " " * 100
        assert _is_low_quality_content(content) is True

    def test_normal_content_with_some_links_passes(self):
        """Content with a few links mixed into prose should pass."""
        prose = "This article discusses the impact of AI on healthcare. " * 15
        links = "[source](https://example.com) and [reference](https://example.com/ref)"
        content = prose + " " + links
        assert _is_low_quality_content(content) is False

    def test_low_alpha_ratio_is_low_quality(self):
        """Content that is mostly non-alphabetic characters should be flagged."""
        content = "12345 67890 !@#$% ^&*() " * 50
        assert _is_low_quality_content(content) is True

    def test_normal_prose_passes(self):
        """Regular article prose should pass all checks."""
        content = (
            "Quantum computing leverages quantum mechanical phenomena such as "
            "superposition and entanglement to perform computations that would be "
            "infeasible for classical computers. Research institutions worldwide "
            "are investing heavily in this technology, with significant breakthroughs "
            "expected in the coming decade. "
        ) * 5
        assert _is_low_quality_content(content) is False

    def test_custom_min_length_threshold(self):
        content = "a" * 150
        assert _is_low_quality_content(content, min_length=200) is True
        assert _is_low_quality_content(content, min_length=100) is False


from agents.search_executor import (
    _canonicalize_url,
    _compute_authority_score,
    _parse_ddg_lite_html,
    execute_and_clean_searches,
)
from schemas.schema import SearchQuery
from unittest.mock import patch


class TestSearchEnhancements:
    def test_canonicalize_url_strips_tracking(self):
        url = "https://example.com/article?utm_source=twitter&utm_medium=social&id=123"
        clean = _canonicalize_url(url)
        assert "utm_source" not in clean
        assert "utm_medium" not in clean
        assert "id=123" in clean

    def test_canonicalize_url_normalizes_scheme_host_fragments_and_utm(self):
        url = "HTTPS://Example.COM/Path/?utm_custom=1#section-2"
        clean = _canonicalize_url(url)
        assert clean == "https://example.com/Path/"

    def test_compute_authority_score(self):
        edu_score = _compute_authority_score("https://cs.stanford.edu/research")
        assert edu_score >= 0.8

        gov_score = _compute_authority_score("https://cdc.gov/stats")
        assert gov_score >= 0.8

        standard_score = _compute_authority_score("https://myrandomblog123.com/post")
        assert standard_score == 0.5

    def test_compute_authority_score_checks_host_only(self):
        assert _compute_authority_score("https://spam.example/?ref=arxiv.org") == 0.5
        assert _compute_authority_score("https://evil.com/nature.com.html") == 0.5
        assert _compute_authority_score("https://arxiv.org/abs/2401.0001") >= 0.8

    def test_is_low_quality_content_allows_numeric_benchmarks(self):
        table = (
            "Model Latency Throughput Memory Score 2026 "
            "ModelA 12.4 ms 850 req/s 4.2 GB 91.5 "
            "ModelB 18.7 ms 620 req/s 3.8 GB 88.2 "
        ) * 3
        assert _is_low_quality_content(table) is False

    def test_parse_ddg_lite_html_unwraps_uddg_and_handles_missing_snippets(self):
        html_page = """
        <table>
          <tr><td><a class="result-link" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fad.example.com%2Fpromo">Ad</a></td></tr>
          <tr><td><a class="result-link" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Farxiv.org%2Fabs%2F1234&amp;rut=abc">Quantum Paper</a></td></tr>
          <tr><td class="result-snippet">Short DDG snippet about quantum error correction benchmarks.</td></tr>
          <tr><td><a class="result-link" href="//duckduckgo.com/l/?uddg=https%253A%252F%252Fnature.com%252Farticles%252Fs41586">Double Encoded</a></td></tr>
          <tr><td class="result-snippet">Double encoded redirect target from DDG Lite HTML wrapper.</td></tr>
          <tr><td><a href="javascript:alert(1)" class="result-link">Bad Link</a></td></tr>
          <tr><td class="result-snippet">Should be ignored because scheme is unsafe.</td></tr>
        </table>
        """
        parsed = _parse_ddg_lite_html(html_page, max_results=5)
        assert len(parsed) == 2
        assert parsed[0]["url"] == "https://arxiv.org/abs/1234"
        assert parsed[0]["title"] == "Quantum Paper"
        assert "quantum error correction" in parsed[0]["content"]
        assert parsed[1]["url"] == "https://nature.com/articles/s41586"

    @pytest.mark.anyio
    async def test_search_fallback_triggers_when_primary_fails(self):
        sq = SearchQuery(id="sq_1_q1", sub_question_id="sq_1", query_string="test query", angle="overview")
        failing_client = type("C", (), {"search": staticmethod(lambda **_kw: (_ for _ in ()).throw(Exception("Unauthorized: missing key")))})()
        with patch("agents.search_executor._get_tavily_client", return_value=failing_client):
            with patch("agents.search_executor._execute_ddg_fallback", return_value=[
                {"url": "https://example.org/valid", "title": "Fallback Result", "content": "Valid DDG snippet about machine learning architectures and benchmarks (120 chars total).", "provider": "duckduckgo", "score": 0.6}
            ]):
                results = await execute_and_clean_searches([sq])
                assert len(results) == 1
                assert results[0].provider == "duckduckgo"
                assert results[0].title == "Fallback Result"
                assert sq.status == "executed"

    @pytest.mark.anyio
    async def test_execute_and_clean_searches_handles_none_fields_and_unsafe_urls(self):
        sq1 = SearchQuery(id="sq_1_q1", sub_question_id="sq_1", query_string="query one", angle="overview")
        sq2 = SearchQuery(id="sq_1_q2", sub_question_id="sq_1", query_string="query two", angle="details")
        valid_body = "Quantum computing utilizes superposition and entanglement for algorithmic speedups. " * 4

        async def fake_search(query, **_kwargs):
            if query == "query one":
                return {
                    "results": [
                        {"url": "javascript:alert(1)", "title": "XSS", "content": valid_body, "score": 0.9},
                        {"url": "https://example.com/ok", "title": None, "content": valid_body, "score": None},
                    ]
                }
            return {"results": None}

        fake_client = type("C", (), {"search": staticmethod(fake_search)})()
        with patch("agents.search_executor._get_tavily_client", return_value=fake_client):
            with patch("agents.search_executor._execute_ddg_fallback", return_value=[]):
                results = await execute_and_clean_searches([sq1, sq2])

        assert len(results) == 1
        assert results[0].url == "https://example.com/ok"
        assert results[0].title == ""
        assert results[0].score == 0.5
        assert sq1.status == "executed"
        assert sq2.status == "failed"

    def test_search_executor_uses_lazy_loop_scoped_tavily_client_and_multiloop_over_10(self):
        import asyncio
        import agents.search_executor as se

        assert not hasattr(se, "tavily_client")

        valid_body = "Quantum computing utilizes superposition and entanglement for algorithmic speedups. " * 4

        class FakeClient:
            async def search(self, **_kwargs):
                await asyncio.sleep(0.002)
                return {"results": [{"url": "https://arxiv.org/abs/1", "title": "Paper", "content": valid_body, "score": 0.8}]}

        fake_client = FakeClient()

        async def run_12():
            sqs = [
                SearchQuery(id=f"sq_1_q{i}", sub_question_id="sq_1", query_string=f"q{i}", angle="a")
                for i in range(12)
            ]
            with patch("agents.search_executor._get_tavily_client", return_value=fake_client):
                res = await execute_and_clean_searches(sqs)
            assert len(res) == 12

        asyncio.run(run_12())
        asyncio.run(run_12())
