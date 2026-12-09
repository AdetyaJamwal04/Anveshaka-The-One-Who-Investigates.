from graph import ResearchState, should_continue
from schemas.schema import QuerySynthesis, SubQuestionVerdict

def test_fast_track_bypasses_extra_rounds():
    # Narrow single-question queries should immediately exit to report after round 1
    synthesis = QuerySynthesis(
        original_query="What is Amdahl's Law?",
        intent="explanation",
        objective="Define Amdahl's Law",
        query_architecture="single_question",
        scope="narrow",
        entities=["Amdahl's Law"],
        ambiguity=False,
        ambiguity_reason="",
    )
    
    state: ResearchState = {
        "synthesis": synthesis,
        "round_num": 1,
        "verdicts": [SubQuestionVerdict(sub_question_id="sq_1", verdict="needs_more", gap="more examples", suggested_angles=[])],
    }
    
    # Even if verdict was needs_more, fast-track narrow single-questions route to report
    assert should_continue(state) == "report"

def test_deep_track_iterates_when_gaps_exist():
    # Multi-question broad queries should loop when coverage is incomplete
    synthesis = QuerySynthesis(
        original_query="Compare PostgreSQL and SQLite in depth",
        intent="comparison",
        objective="Compare relational engines",
        query_architecture="multi_question",
        scope="broad",
        entities=["PostgreSQL", "SQLite"],
        ambiguity=False,
        ambiguity_reason="",
    )
    
    state: ResearchState = {
        "synthesis": synthesis,
        "round_num": 1,
        "verdicts": [SubQuestionVerdict(sub_question_id="sq_1", verdict="needs_more", gap="concurrency metrics", suggested_angles=[])],
    }
    
    assert should_continue(state) == "generate_queries"


def test_stops_when_round_exceeds_max_rounds(monkeypatch):
    monkeypatch.setenv("MAX_ROUNDS", "2")
    state: ResearchState = {
        "round_num": 3,
        "verdicts": [SubQuestionVerdict(sub_question_id="sq_1", verdict="needs_more", gap="x", suggested_angles=[])],
    }
    assert should_continue(state) == "report"


def test_stops_when_all_sufficient(monkeypatch):
    monkeypatch.setenv("MAX_ROUNDS", "3")
    state: ResearchState = {
        "round_num": 1,
        "verdicts": [SubQuestionVerdict(sub_question_id="sq_1", verdict="sufficient", gap="", suggested_angles=[])],
    }
    assert should_continue(state) == "report"


def test_single_question_moderate_scope_continues_when_needs_more(monkeypatch):
    monkeypatch.setenv("MAX_ROUNDS", "2")
    synthesis = QuerySynthesis(
        original_query="How does CRISPR work?",
        intent="explanation",
        objective="Explain CRISPR mechanism",
        query_architecture="single_question",
        scope="moderate",
        entities=["CRISPR"],
        ambiguity=False,
        ambiguity_reason="",
    )
    state: ResearchState = {
        "synthesis": synthesis,
        "round_num": 1,
        "verdicts": [SubQuestionVerdict(sub_question_id="sq_1", verdict="needs_more", gap="clinical trials", suggested_angles=[])],
    }
    assert should_continue(state) == "generate_queries"


def test_invalid_max_rounds_env_uses_safe_default(monkeypatch):
    monkeypatch.setenv("MAX_ROUNDS", "invalid_int")
    state: ResearchState = {
        "round_num": 2,
        "verdicts": [SubQuestionVerdict(sub_question_id="sq_1", verdict="needs_more", gap="x", suggested_angles=[])],
    }
    assert should_continue(state) == "generate_queries"
