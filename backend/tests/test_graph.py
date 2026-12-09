from unittest.mock import AsyncMock, MagicMock, patch
import pytest
import graph
from agents.knowledge_store import KnowledgeStore
from schemas.schema import Evidence, QuerySynthesis, SearchResult, SubQuestion


@pytest.mark.anyio
async def test_synthesize_node_falls_back_when_llm_returns_none():
    with patch("graph.synthesize_query", AsyncMock(return_value=None)):
        out = await graph.synthesize_node({"query": "Explain quantum annealing"})
    syn = out["synthesis"]
    assert isinstance(syn, QuerySynthesis)
    assert syn.original_query == "Explain quantum annealing"
    assert syn.query_architecture == "single_question"


@pytest.mark.anyio
async def test_extract_claims_node_passes_seen_urls():
    sq = SubQuestion(id="sq_1", text="Q1", priority=1, parent_intent="analysis")
    store = KnowledgeStore([sq])
    store.add_evidence([
        Evidence(sub_question_id="sq_1", claim="Old", source_url="https://seen.com", source_title="Old")
    ])
    sr = SearchResult(search_query_id="q1", sub_question_id="sq_1", url="https://new.com", title="New", content="Body", score=0.9)

    mock_extract = AsyncMock(return_value=[])
    with patch("graph.extract_evidence", mock_extract):
        await graph.extract_claims_node({"sub_questions": [sq], "search_results": [sr], "store": store})

    _, kwargs = mock_extract.call_args
    assert kwargs["seen_urls_by_sq"] == {"sq_1": {"https://seen.com"}}


@pytest.mark.anyio
async def test_report_node_fixes_rounds_executed_and_clears_dossier_id_on_save_error():
    sq = SubQuestion(id="sq_1", text="Q1", priority=1, parent_intent="analysis")
    store = KnowledgeStore([sq])
    store.add_evidence([
        Evidence(sub_question_id="sq_1", claim="Claim", source_url="https://a.com", source_title="A")
    ])
    failing_store = MagicMock()
    failing_store.save_dossier = AsyncMock(side_effect=RuntimeError("disk full"))

    captured_records = []

    class CapturingStore:
        async def save_dossier(self, record):
            captured_records.append(record)
            return record.id

    state: graph.ResearchState = {"query": "Test query", "store": store, "sub_questions": [sq], "round_num": 2}

    with patch("graph.synthesize_report", AsyncMock(return_value="# Report\nBody [1]")):
        with patch("graph.get_dossier_store", return_value=CapturingStore()):
            out = await graph.report_node(state)
    assert out["dossier_id"]
    assert captured_records[0].rounds_executed == 1

    with patch("graph.synthesize_report", AsyncMock(return_value="# Report\nBody [1]")):
        with patch("graph.get_dossier_store", return_value=failing_store):
            out_fail = await graph.report_node(state)
    assert out_fail["dossier_id"] == ""


@pytest.mark.anyio
async def test_run_research_does_not_double_write_files(tmp_path):
    async def fake_astream(_inputs, stream_mode="values"):
        yield {"report_markdown": "# Report", "dossier_id": "abc"}

    with patch.object(graph.app, "astream", side_effect=fake_astream):
        with patch("builtins.open", side_effect=AssertionError("run_research should not double-write markdown")):
            report = await graph.run_research("Test query")
    assert report == "# Report"
