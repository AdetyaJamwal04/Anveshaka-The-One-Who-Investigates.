from typing import Literal
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from agents.subquestion_generator import (
    SYSTEM_PROMPT,
    _RawSubQuestion,
    SubQuestionList,
    generate_sub_questions,
)
from schemas.schema import QuerySynthesis


def _make_synthesis(arch: Literal["single_question", "multi_question"] = "multi_question") -> QuerySynthesis:
    return QuerySynthesis(
        original_query="Compare quantum and classical computing",
        intent="comparison",
        objective="Compare quantum vs classical computing across key domains",
        query_architecture=arch,
        scope="moderate",
        entities=["quantum computing", "classical computing"],
        ambiguity=False,
        ambiguity_reason="",
    )


def test_system_prompt_defines_priority_direction():
    assert "1 is highest" in SYSTEM_PROMPT.lower() or "1 = highest" in SYSTEM_PROMPT.lower()


@pytest.mark.anyio
async def test_single_question_skips_llm_and_returns_one_sq():
    mock_chat = MagicMock()
    with patch("agents.subquestion_generator.get_chat", return_value=mock_chat):
        sqs = await generate_sub_questions(_make_synthesis("single_question"))
    mock_chat.with_structured_output.assert_not_called()
    assert len(sqs) == 1
    assert sqs[0].id == "sq_1"


@pytest.mark.anyio
async def test_multi_question_filters_blank_duplicates_and_caps_at_6():
    raw_items = [
        _RawSubQuestion(text="   ", priority=1),
        _RawSubQuestion(text="What is qubit coherence?", priority=2),
        _RawSubQuestion(text="what is qubit coherence?", priority=3),
    ] + [_RawSubQuestion(text=f"Facet {i}", priority=i + 3) for i in range(1, 9)]

    mock_structured = MagicMock()
    mock_structured.ainvoke = AsyncMock(return_value=SubQuestionList(sub_questions=raw_items))

    mock_chat = MagicMock()
    mock_chat.with_structured_output.return_value = mock_structured

    with patch("agents.subquestion_generator.get_chat", return_value=mock_chat):
        sqs = await generate_sub_questions(_make_synthesis("multi_question"))

    assert len(sqs) == 6
    assert all(sq.text.strip() for sq in sqs)
    assert [sq.id for sq in sqs] == [f"sq_{i}" for i in range(1, 7)]
    assert sqs[0].text == "What is qubit coherence?"
