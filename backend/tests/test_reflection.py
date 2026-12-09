from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from agents.knowledge_store import KnowledgeStore
from agents.reflection import VerdictBatch, _build_coverage_block, reflect
from schemas.schema import Evidence, SubQuestion, SubQuestionVerdict


def _make_sq(sq_id: str) -> SubQuestion:
    return SubQuestion(id=sq_id, text=f"Question {sq_id}", priority=1, parent_intent="analysis")


def test_build_coverage_block_shows_unique_sources_and_urls():
    store = KnowledgeStore([_make_sq("sq_1")])
    store.add_evidence([
        Evidence(sub_question_id="sq_1", claim="C1", source_url="https://a.com", source_title="Docs"),
        Evidence(sub_question_id="sq_1", claim="C2", source_url="https://b.com", source_title="Docs"),
    ])
    block = _build_coverage_block(store)
    assert "Unique sources: 2" in block
    assert "https://a.com" in block
    assert "https://b.com" in block


@pytest.mark.anyio
async def test_reflect_empty_sub_questions_skips_llm():
    store = KnowledgeStore([])
    mock_chat = MagicMock()
    with patch("agents.reflection.get_chat", return_value=mock_chat):
        verdicts = await reflect(store)
    mock_chat.with_structured_output.assert_not_called()
    assert verdicts == []


@pytest.mark.anyio
async def test_reflect_normalizes_omitted_and_hallucinated_verdicts():
    store = KnowledgeStore([_make_sq("sq_1"), _make_sq("sq_2")])
    store.add_evidence([
        Evidence(sub_question_id="sq_1", claim="C1", source_url="https://a.com", source_title="A"),
    ])

    batch = VerdictBatch(
        verdicts=[
            SubQuestionVerdict(sub_question_id="sq_1", verdict="sufficient", gap="", suggested_angles=[]),
            SubQuestionVerdict(sub_question_id="sq_99", verdict="needs_more", gap="hallucinated", suggested_angles=["x"]),
        ]
    )
    mock_structured = MagicMock()
    mock_structured.ainvoke = AsyncMock(return_value=batch)
    mock_chat = MagicMock()
    mock_chat.with_structured_output.return_value = mock_structured

    with patch("agents.reflection.get_chat", return_value=mock_chat):
        verdicts = await reflect(store)

    by_id = {v.sub_question_id: v for v in verdicts}
    assert set(by_id.keys()) == {"sq_1", "sq_2"}
    assert by_id["sq_1"].verdict == "sufficient"
    assert by_id["sq_2"].verdict == "needs_more"


@pytest.mark.anyio
async def test_reflect_omitted_fallback_requires_three_claims_and_two_sources():
    store = KnowledgeStore([_make_sq("sq_low"), _make_sq("sq_high")])
    store.add_evidence([
        Evidence(sub_question_id="sq_low", claim="Single claim", source_url="https://only.com", source_title="Only"),
        Evidence(sub_question_id="sq_high", claim="Claim A", source_url="https://a.com", source_title="A"),
        Evidence(sub_question_id="sq_high", claim="Claim B", source_url="https://a.com", source_title="A"),
        Evidence(sub_question_id="sq_high", claim="Claim C", source_url="https://b.com", source_title="B"),
    ])

    mock_structured = MagicMock()
    mock_structured.ainvoke = AsyncMock(return_value=VerdictBatch(verdicts=[]))
    mock_chat = MagicMock()
    mock_chat.with_structured_output.return_value = mock_structured

    with patch("agents.reflection.get_chat", return_value=mock_chat):
        verdicts = await reflect(store)

    by_id = {v.sub_question_id: v for v in verdicts}
    assert by_id["sq_low"].verdict == "needs_more"
    assert by_id["sq_high"].verdict == "sufficient"
