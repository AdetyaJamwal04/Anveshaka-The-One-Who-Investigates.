"""
Unit tests for KnowledgeStore accessors, mutators, deduplication, and summaries.
"""

from typing import Literal
from agents.knowledge_store import KnowledgeStore
from schemas.schema import Evidence, SearchQuery, SubQuestion


def _make_sub_questions(count: int = 3) -> list[SubQuestion]:
    return [
        SubQuestion(
            id=f"sq_{i + 1}",
            text=f"Sub-question {i + 1}",
            priority=i + 1,
            parent_intent="analysis",
            parent_entities=["entity_a"],
        )
        for i in range(count)
    ]


def _make_evidence(
    sub_question_id: str,
    claim: str = "Test claim",
    url: str = "https://example.com",
    title: str = "Example Source",
) -> Evidence:
    return Evidence(
        sub_question_id=sub_question_id,
        claim=claim,
        source_url=url,
        source_title=title,
    )


def _make_query(
    sub_question_id: str,
    query_string: str = "test query",
    status: Literal["pending", "executed", "failed"] = "executed",
) -> SearchQuery:
    return SearchQuery(
        id=f"{sub_question_id}_q1",
        sub_question_id=sub_question_id,
        query_string=query_string,
        angle="test",
        status=status,
    )


class TestKnowledgeStoreAccessors:
    def test_evidence_for_and_count(self):
        store = KnowledgeStore(_make_sub_questions(2))
        store.add_evidence([
            _make_evidence("sq_1", "Claim A", "https://a.com"),
            _make_evidence("sq_2", "Claim B", "https://b.com"),
            _make_evidence("sq_1", "Claim C", "https://c.com"),
        ])
        assert len(store.evidence_for("sq_1")) == 2
        assert len(store.evidence_for("sq_2")) == 1
        assert store.evidence_count("sq_1") == 2
        assert store.evidence_count("sq_2") == 1

    def test_seen_urls_and_unique_sources_count(self):
        store = KnowledgeStore(_make_sub_questions(1))
        store.add_evidence([
            _make_evidence("sq_1", "Claim 1", "https://a.com"),
            _make_evidence("sq_1", "Claim 2", "https://a.com"),
            _make_evidence("sq_1", "Claim 3", "https://b.com"),
        ])
        assert store.seen_urls_for("sq_1") == {"https://a.com", "https://b.com"}
        assert store.unique_sources_count("sq_1") == 2

    def test_queries_for_and_previously_searched_strings(self):
        store = KnowledgeStore(_make_sub_questions(2))
        store.add_queries([
            _make_query("sq_1", "alpha query"),
            _make_query("sq_1", "beta query"),
            _make_query("sq_2", "gamma query"),
        ])
        assert len(store.queries_for("sq_1")) == 2
        assert len(store.queries_for("sq_2")) == 1
        assert store.previously_searched_strings() == {"alpha query", "beta query", "gamma query"}


class TestKnowledgeStoreMutators:
    def test_add_queries_appends(self):
        store = KnowledgeStore(_make_sub_questions(1))
        store.add_queries([_make_query("sq_1")])
        store.add_queries([_make_query("sq_1"), _make_query("sq_1")])
        assert len(store.search_queries) == 3

    def test_add_evidence_deduplicates_and_ignores_unknown_sq_id(self):
        store = KnowledgeStore(_make_sub_questions(1))
        store.add_evidence([
            _make_evidence("sq_1", "Claim A", "https://a.com"),
            _make_evidence("sq_1", "claim a ", "https://a.com"),
            _make_evidence("sq_99", "Orphan Claim", "https://orphan.com"),
        ])
        assert len(store.evidence) == 1
        assert store.evidence[0].claim == "Claim A"


class TestKnowledgeStoreSummaries:
    def test_evidence_summary_for_empty(self):
        store = KnowledgeStore(_make_sub_questions(1))
        assert store.evidence_summary_for("sq_1") == "No evidence collected."

    def test_evidence_summary_for_includes_url(self):
        store = KnowledgeStore(_make_sub_questions(1))
        store.add_evidence([_make_evidence("sq_1", "Important finding", "https://arxiv.org/abs/1", "Paper")])
        summary = store.evidence_summary_for("sq_1")
        assert "Important finding" in summary
        assert "Paper" in summary
        assert "https://arxiv.org/abs/1" in summary
