from typing import Dict, List, Optional, Set, cast
from pydantic import BaseModel
from models.model import get_chat, invoke_with_retry
from schemas.schema import SearchQuery, SubQuestion


class _RawSearchQuery(BaseModel):
    sub_question_id: str
    query_string: str
    angle: str


class SearchQueryBatch(BaseModel):
    """Container schema so with_structured_output returns multiple queries across a batch."""

    queries: List[_RawSearchQuery]


SYSTEM_PROMPT = """You are an elite research information retrieval specialist. You will be given a batch of sub-questions, each belonging to a research objective with a known intent.

Your task is to generate diverse, high-precision search engine queries for EACH sub-question to surface academic papers, technical documentation, clinical studies, industry benchmarks, and authoritative analyses.

For every sub-question, generate at least 2 high-precision, complementary search query strings. Each query MUST explore a distinctly different angle.

Angle Selection by Intent:
- explanation: mechanistic/underlying science, practical real-world implementation, official clinical/technical guidelines
- comparison: quantitative benchmark/matrix, architectural/mechanistic divergence, trade-offs and edge-case performance
- trend_analysis: historical baseline data, current industry adoption/metrics, expert consensus and forecasted outlook
- evaluation: criteria-based empirical audit, documented failures/limitations/risks, real-world case studies
- causal: direct causal pathway/mechanism, compounding or mitigating factors, boundary conditions

Query Construction Rules:
1. Keyword Precision: Formulate concise, high-signal search queries that real domain experts, researchers, and technical investigators use.
2. Specificity: Include relevant technical terms, scientific designations, or industry standards rather than vague phrasing.
3. Every sub_question_id provided MUST receive at least 2 queries. Do not skip any.
4. Avoid verbatim repetition of the sub-question text.
5. Do not answer the questions. Output only the queries.
"""

USER_PROMPT_TEMPLATE = """Generate search queries for the following sub-questions:

{sub_questions_block}
"""


def _build_sub_questions_block(sub_questions: List[SubQuestion]) -> str:
    return "\n\n".join(
        f"[{sq.id}] intent: {sq.parent_intent}\nText: {sq.text}"
        for sq in sub_questions
    )


async def _call_llm_for_search_queries(
    sub_questions: List[SubQuestion],
    suggested_angles: Optional[Dict[str, List[str]]] = None,
    exclude_queries: Optional[Set[str]] = None,
) -> List[_RawSearchQuery]:
    sub_questions_block = _build_sub_questions_block(sub_questions)
    user_prompt = USER_PROMPT_TEMPLATE.format(sub_questions_block=sub_questions_block)

    angles_lines = [
        f"  [{sq_id}] {', '.join(angles)}"
        for sq_id, angles in (suggested_angles or {}).items()
        if angles
    ]
    excluded_lines = [f"  - {q}" for q in sorted(exclude_queries or set()) if q]

    extra_sections: List[str] = []
    if excluded_lines:
        extra_sections.append(
            "The following search strings have ALREADY been used in previous rounds.\n"
            "Do NOT generate any query that is identical or near-identical to these:\n"
            + "\n".join(excluded_lines)
        )
    if angles_lines:
        extra_sections.append(
            "The reflection agent identified these gaps and suggested these search angles.\n"
            "Prioritize generating queries that target these specific angles:\n"
            + "\n".join(angles_lines)
        )
    if extra_sections:
        user_prompt += "\nAdditional context for this round of searching:\n\n" + "\n\n".join(extra_sections) + "\n"

    try:
        result = cast(
            SearchQueryBatch,
            await invoke_with_retry(
                lambda: get_chat().with_structured_output(SearchQueryBatch).ainvoke(
                    [
                        ("system", SYSTEM_PROMPT),
                        ("user", user_prompt),
                    ]
                ),
                label="search_query_generator",
            ),
        )
        return result.queries
    except Exception:
        return []


def _coverage_check_and_fill(
    sub_questions: List[SubQuestion],
    raw_queries: List[_RawSearchQuery],
    suggested_angles: Optional[Dict[str, List[str]]] = None,
    exclude_queries: Optional[Set[str]] = None,
) -> List[_RawSearchQuery]:
    """Ensure every sub_question_id has at least one non-excluded query."""
    excluded_norm = {" ".join(q.split()).casefold() for q in (exclude_queries or set()) if q}
    covered_ids = {q.sub_question_id for q in raw_queries}
    filled = list(raw_queries)

    for sq in sub_questions:
        if sq.id in covered_ids:
            continue
        angles = (suggested_angles or {}).get(sq.id) or []
        candidate = sq.text
        if " ".join(candidate.split()).casefold() in excluded_norm:
            angle_hint = angles[0] if angles else "empirical evidence analysis"
            candidate = f"{sq.text} {angle_hint}"
        filled.append(
            _RawSearchQuery(
                sub_question_id=sq.id,
                query_string=candidate,
                angle="fallback",
            )
        )

    return filled


async def generate_search_queries(
    sub_questions: List[SubQuestion],
    round_num: int = 1,
    suggested_angles: Optional[Dict[str, List[str]]] = None,
    exclude_queries: Optional[Set[str]] = None,
) -> List[SearchQuery]:
    """Generate deduplicated, non-excluded SearchQuery items per SubQuestion."""
    if not sub_questions:
        return []

    valid_ids = {sq.id for sq in sub_questions}
    excluded_norm = {" ".join(q.split()).casefold() for q in (exclude_queries or set()) if q}

    raw_queries = await _call_llm_for_search_queries(
        sub_questions,
        suggested_angles=suggested_angles,
        exclude_queries=exclude_queries,
    )

    filtered_raw: List[_RawSearchQuery] = []
    seen_batch: Set[str] = set()
    for item in raw_queries:
        if item.sub_question_id not in valid_ids:
            continue
        q_str = " ".join((item.query_string or "").split())
        if not q_str:
            continue
        norm = q_str.casefold()
        if norm in excluded_norm or norm in seen_batch:
            continue
        seen_batch.add(norm)
        filtered_raw.append(
            _RawSearchQuery(
                sub_question_id=item.sub_question_id,
                query_string=q_str,
                angle=(item.angle or "overview").strip(),
            )
        )

    filtered_raw = _coverage_check_and_fill(
        sub_questions,
        filtered_raw,
        suggested_angles=suggested_angles,
        exclude_queries=exclude_queries,
    )

    grouped: Dict[str, List[_RawSearchQuery]] = {sq.id: [] for sq in sub_questions}
    for item in filtered_raw:
        grouped.setdefault(item.sub_question_id, []).append(item)

    search_queries: List[SearchQuery] = []
    for sq in sub_questions:
        for idx, item in enumerate(grouped.get(sq.id, []), start=1):
            search_queries.append(
                SearchQuery(
                    id=f"{sq.id}_r{round_num}_q{idx}",
                    sub_question_id=item.sub_question_id,
                    query_string=item.query_string,
                    angle=item.angle,
                    round=round_num,
                )
            )

    return search_queries
