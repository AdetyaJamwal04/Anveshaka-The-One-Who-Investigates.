from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from agents.query_synthesizer import synthesize_query
from schemas.schema import QuerySynthesis


@pytest.mark.anyio
async def test_synthesize_query_places_query_in_user_message_and_pins_original_query():
    captured_messages = []

    async def fake_ainvoke(messages):
        captured_messages.append(messages)
        return QuerySynthesis(
            original_query="LLM modified query",
            intent="comparison",
            objective="Compare A and B",
            query_architecture="multi_question",
            scope="moderate",
            entities=["A", "B"],
            ambiguity=False,
            ambiguity_reason="",
        )

    mock_structured = MagicMock()
    mock_structured.ainvoke = AsyncMock(side_effect=fake_ainvoke)

    mock_chat = MagicMock()
    mock_chat.with_structured_output.return_value = mock_structured

    with patch("agents.query_synthesizer.get_chat", return_value=mock_chat):
        result = await synthesize_query("Compare A vs B")

    assert result is not None
    assert result.original_query == "Compare A vs B"
    assert len(captured_messages) == 1
    sys_msg = captured_messages[0][0][1]
    usr_msg = captured_messages[0][1][1]
    assert "Compare A vs B" not in sys_msg
    assert "Compare A vs B" in usr_msg


@pytest.mark.anyio
async def test_synthesize_query_rejects_blank_query():
    with pytest.raises(ValueError):
        await synthesize_query("   ")


@pytest.mark.anyio
async def test_synthesize_query_returns_none_when_retries_exhausted():
    mock_structured = MagicMock()
    mock_structured.ainvoke = AsyncMock(side_effect=RuntimeError("503 Unavailable"))
    mock_chat = MagicMock()
    mock_chat.with_structured_output.return_value = mock_structured

    with patch("agents.query_synthesizer.get_chat", return_value=mock_chat):
        with patch("models.model.asyncio.sleep", AsyncMock()):
            result = await synthesize_query("Valid query")
    assert result is None
