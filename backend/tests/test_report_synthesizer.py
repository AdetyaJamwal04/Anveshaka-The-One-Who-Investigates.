"""
Unit tests for report_synthesizer.
"""

from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from agents.knowledge_store import KnowledgeStore
from agents.report_synthesizer import _extract_text_content, synthesize_report
from schemas.schema import Evidence, SubQuestion


def test_extract_text_content_string():
    assert _extract_text_content("Hello World") == "Hello World"


def test_extract_text_content_list_of_strings():
    assert _extract_text_content(["Hello ", "World"]) == "Hello World"


def test_extract_text_content_list_of_dicts():
    content = [{"text": "Hello "}, {"text": "World"}]
    assert _extract_text_content(content) == "Hello World"


def test_extract_text_content_mixed_and_ignores_thinking_or_none():
    class Part:
        def __init__(self, text):
            self.text = text

    content = [
        "Hello ",
        {"type": "thinking", "thinking": "secret chain"},
        {"type": "thinking", "text": "hidden reasoning"},
        {"text": None},
        {"text": "brave "},
        Part("new "),
        Part(None),
        "world",
    ]
    assert _extract_text_content(content) == "Hello brave new world"


@pytest.mark.anyio
async def test_synthesize_report_short_circuits_on_empty_evidence():
    store = KnowledgeStore([SubQuestion(id="sq_1", text="Q1", priority=1, parent_intent="analysis")])
    mock_chat = MagicMock()
    with patch("agents.report_synthesizer.get_chat", return_value=mock_chat):
        report = await synthesize_report("Quantum query", store)

    mock_chat.ainvoke.assert_not_called()
    assert "insufficient" in report.lower()


@pytest.mark.anyio
async def test_synthesize_report_appends_references_if_missing():
    store = KnowledgeStore([SubQuestion(id="sq_1", text="Q1", priority=1, parent_intent="analysis")])
    store.add_evidence([
        Evidence(sub_question_id="sq_1", claim="Fact 1", source_url="https://arxiv.org/1", source_title="Paper 1")
    ])

    mock_response = MagicMock()
    mock_response.content = "# Title\n\nFact 1 is observed [1]."
    mock_chat = MagicMock()
    mock_chat.ainvoke = AsyncMock(return_value=mock_response)

    with patch("agents.report_synthesizer.get_chat", return_value=mock_chat):
        report = await synthesize_report("Quantum query", store)

    assert "## References" in report
    assert "https://arxiv.org/1" in report


@pytest.mark.anyio
async def test_synthesize_report_raises_on_exhausted_retries():
    store = KnowledgeStore([SubQuestion(id="sq_1", text="Q1", priority=1, parent_intent="analysis")])
    store.add_evidence([
        Evidence(sub_question_id="sq_1", claim="Fact 1", source_url="https://arxiv.org/1", source_title="Paper 1")
    ])

    mock_chat = MagicMock()
    mock_chat.ainvoke = AsyncMock(side_effect=RuntimeError("503 Unavailable"))

    with patch("agents.report_synthesizer.get_chat", return_value=mock_chat):
        with patch("agents.report_synthesizer.asyncio.sleep", AsyncMock()):
            with pytest.raises(RuntimeError):
                await synthesize_report("Quantum query", store)


@pytest.mark.anyio
async def test_synthesize_report_strips_out_of_range_inline_citations():
    store = KnowledgeStore([SubQuestion(id="sq_1", text="Q1", priority=1, parent_intent="analysis")])
    store.add_evidence([
        Evidence(sub_question_id="sq_1", claim="Fact 1", source_url="https://arxiv.org/1", source_title="Paper 1")
    ])

    mock_response = MagicMock()
    mock_response.content = "# Title\n\nValid claim [1], hallucinated [9] and [0] and [2][3], link [1](https://x.com)."
    mock_chat = MagicMock()
    mock_chat.ainvoke = AsyncMock(return_value=mock_response)

    with patch("agents.report_synthesizer.get_chat", return_value=mock_chat):
        report = await synthesize_report("Quantum query", store)

    assert "[1]" in report
    assert "[9]" not in report
    assert "[0]" not in report
    assert "[2]" not in report
    assert "[3]" not in report
    assert "[1](https://x.com)" in report
