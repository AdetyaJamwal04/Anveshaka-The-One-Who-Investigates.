"""
LangGraph-based research pipeline.

Defines the state graph that orchestrates all agents through the
full research lifecycle: synthesis -> decomposition -> iterative
search/extract/reflect loop -> report generation.
"""

import asyncio
import os
import sys
from datetime import datetime
from typing import List, TypedDict, cast

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from langgraph.graph import END, StateGraph

from agents.content_processor import extract_evidence
from agents.knowledge_store import KnowledgeStore
from agents.query_synthesizer import synthesize_query
from agents.reflection import reflect
from agents.report_synthesizer import synthesize_report
from agents.search_executor import execute_and_clean_searches
from agents.search_query_generator import generate_search_queries
from agents.subquestion_generator import generate_sub_questions
from schemas.schema import (
    QuerySynthesis,
    ResearchRecord,
    SearchQuery,
    SearchResult,
    SubQuestion,
    SubQuestionVerdict,
)
from storage import get_dossier_store
from utils import slugify_topic


def _get_max_rounds() -> int:
    raw = os.getenv("MAX_ROUNDS", "2")
    try:
        return max(1, int(raw))
    except ValueError:
        return 2


MAX_ROUNDS = _get_max_rounds()


class ResearchState(TypedDict, total=False):
    query: str
    synthesis: QuerySynthesis
    sub_questions: List[SubQuestion]
    search_queries: List[SearchQuery]
    search_results: List[SearchResult]
    store: KnowledgeStore
    verdicts: List[SubQuestionVerdict]
    round_num: int
    report_markdown: str
    dossier_id: str


async def synthesize_node(state: ResearchState) -> dict:
    print("\n[Node: Synthesize] Analyzing original query...")
    query = state.get("query", "")
    synthesis = await synthesize_query(query)
    if synthesis is None:
        print("  -> Warning: Query synthesis failed; using single-question fallback.")
        synthesis = QuerySynthesis(
            original_query=query,
            intent="research",
            objective=query,
            query_architecture="single_question",
            scope="moderate",
            entities=[],
            ambiguity=False,
            ambiguity_reason="",
        )
    print(f"  -> Intent: {synthesis.intent}, Architecture: {synthesis.query_architecture}")
    return {"synthesis": synthesis}


async def decompose_node(state: ResearchState) -> dict:
    print("\n[Node: Decompose] Breaking down query into sub-questions...")
    synthesis = state.get("synthesis")
    if synthesis is None:
        raise ValueError("Missing query synthesis in state.")
    sqs = await generate_sub_questions(synthesis)
    store = KnowledgeStore(sub_questions=sqs)
    print(f"  -> Generated {len(sqs)} sub-questions.")
    return {"sub_questions": sqs, "store": store, "round_num": 1}


async def generate_queries_node(state: ResearchState) -> dict:
    round_num = state.get("round_num", 1)
    max_rounds = _get_max_rounds()
    print("\n============================================================")
    print(f"  ROUND {round_num} of {max_rounds}")
    print("============================================================")
    print("[Node: Generate Queries] Pivoting and creating search strings...")

    verdicts = state.get("verdicts", [])
    sub_questions = state.get("sub_questions", [])
    store = state.get("store") or KnowledgeStore(sub_questions=sub_questions)

    if round_num == 1:
        search_queries = await generate_search_queries(sub_questions, round_num=1)
    else:
        weak_sqs = [
            sq
            for sq in sub_questions
            if any(v.sub_question_id == sq.id and v.verdict == "needs_more" for v in verdicts)
        ]
        suggested_angles = {v.sub_question_id: v.suggested_angles for v in verdicts if v.verdict == "needs_more"}
        excluded = store.previously_searched_strings()
        search_queries = await generate_search_queries(
            weak_sqs,
            round_num=round_num,
            suggested_angles=suggested_angles,
            exclude_queries=excluded,
        )

    store.add_queries(search_queries)
    print(f"  -> Generated {len(search_queries)} queries.")
    return {"search_queries": search_queries, "store": store}


async def execute_searches_node(state: ResearchState) -> dict:
    search_queries = state.get("search_queries", [])
    print(f"\n[Node: Search] Hitting web search API for {len(search_queries)} queries...")
    results = await execute_and_clean_searches(search_queries)
    executed = sum(1 for q in search_queries if getattr(q, "status", "failed") == "executed")
    print(f"  -> Returned {len(results)} clean pages ({executed} queries successfully executed).")
    return {"search_results": results}


async def extract_claims_node(state: ResearchState) -> dict:
    print("\n[Node: Extract] Parsing pages and extracting evidence claims...")
    sub_questions = state.get("sub_questions", [])
    search_results = state.get("search_results", [])
    store = state.get("store") or KnowledgeStore(sub_questions=sub_questions)
    seen_urls_by_sq = {sq.id: store.seen_urls_for(sq.id) for sq in sub_questions}
    evidence = await extract_evidence(
        sub_questions,
        search_results,
        seen_urls_by_sq=seen_urls_by_sq,
    )
    store.add_evidence(evidence)
    print(f"  -> Extracted {len(evidence)} new claims.")
    return {"store": store}


async def reflect_node(state: ResearchState) -> dict:
    print("\n[Node: Reflect] Evaluating Knowledge Store coverage...")
    store = state.get("store") or KnowledgeStore(sub_questions=state.get("sub_questions", []))
    verdicts = await reflect(store)
    weak = [v for v in verdicts if v.verdict == "needs_more"]
    if weak:
        print(f"  -> Identified {len(weak)} sub-questions lacking sufficient evidence.")
    else:
        print("  -> All sub-questions have sufficient evidence!")
    return {"verdicts": verdicts, "round_num": state.get("round_num", 1) + 1}


def should_continue(state: ResearchState) -> str:
    synthesis = state.get("synthesis")
    if (
        synthesis
        and getattr(synthesis, "query_architecture", "") == "single_question"
        and getattr(synthesis, "scope", "") == "narrow"
    ):
        return "report"

    max_rounds = _get_max_rounds()
    if state.get("round_num", 1) > max_rounds:
        return "report"

    if all(v.verdict == "sufficient" for v in state.get("verdicts", [])):
        return "report"

    return "generate_queries"


async def report_node(state: ResearchState) -> dict:
    print("\n============================================================")
    print("  Final Report Synthesis")
    print("============================================================")
    sub_questions = state.get("sub_questions", [])
    store = state.get("store") or KnowledgeStore(sub_questions=sub_questions)
    query = state.get("query", "")
    print(f"[Node: Report] Generating detailed markdown report from {len(store.evidence)} claims...")
    report = await synthesize_report(query, store)

    synthesis = state.get("synthesis")
    entities = synthesis.entities if synthesis else []
    sub_question_texts = [sq.text for sq in sub_questions]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    topic_slug = slugify_topic(query, entities)
    dossier_id = f"{topic_slug}_{timestamp}"
    words = len(report.split())

    record = ResearchRecord(
        id=dossier_id,
        query=query,
        report_markdown=report,
        intent=synthesis.intent if synthesis else "research",
        architecture=synthesis.query_architecture if synthesis else "multi_question",
        scope=synthesis.scope if synthesis else "moderate",
        entities=entities,
        sub_questions=sub_question_texts,
        sources_count=len(set(e.source_url for e in store.evidence)),
        claims_count=len(store.evidence),
        rounds_executed=max(1, state.get("round_num", 1) - 1),
        created_at=datetime.now().isoformat(),
        read_time_minutes=max(1, words // 200),
    )

    saved_id = ""
    try:
        dossier_store = get_dossier_store()
        saved_id = await dossier_store.save_dossier(record)
        print(f"  -> Dossier successfully persisted with ID: {saved_id}")
    except Exception as e:
        print(f"[Node: Report] Warning: Could not persist dossier to store: {e}")

    print("\n✓ Anveshaka complete!")
    return {
        "report_markdown": report,
        "dossier_id": saved_id,
    }


workflow = StateGraph(ResearchState)
workflow.add_node("synthesize", synthesize_node)
workflow.add_node("decompose", decompose_node)
workflow.add_node("generate_queries", generate_queries_node)
workflow.add_node("execute_searches", execute_searches_node)
workflow.add_node("extract_claims", extract_claims_node)
workflow.add_node("reflect", reflect_node)
workflow.add_node("report", report_node)

workflow.set_entry_point("synthesize")
workflow.add_edge("synthesize", "decompose")
workflow.add_edge("decompose", "generate_queries")
workflow.add_edge("generate_queries", "execute_searches")
workflow.add_edge("execute_searches", "extract_claims")
workflow.add_edge("extract_claims", "reflect")
workflow.add_conditional_edges(
    "reflect",
    should_continue,
    {
        "report": "report",
        "generate_queries": "generate_queries",
    },
)
workflow.add_edge("report", END)

app = workflow.compile()


async def run_research(query: str | None = None) -> str:
    test_query = query or (
        "Compare the coconut water made available by the two companies, namely Raw Pressery and Yu !, "
        "in terms of taste, nutritional value, chemicals used and packaging. Which one is better and a healthier option?"
    )
    print(f"Starting LangGraph run for query: '{test_query}'")

    inputs = cast(ResearchState, {"query": test_query})
    final_state = None
    async for state in app.astream(inputs, stream_mode="values"):
        final_state = state

    return final_state.get("report_markdown", "") if final_state else ""


if __name__ == "__main__":
    asyncio.run(run_research())
