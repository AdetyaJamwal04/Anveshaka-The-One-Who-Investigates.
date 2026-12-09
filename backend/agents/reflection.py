from typing import Dict, List, cast
from pydantic import BaseModel
from agents.knowledge_store import KnowledgeStore
from models.model import get_chat, invoke_with_retry
from schemas.schema import SubQuestionVerdict


class VerdictBatch(BaseModel):
    """Container schema so with_structured_output returns a verdict per sub-question."""

    verdicts: List[SubQuestionVerdict]


SYSTEM_PROMPT = """You are a research quality auditor. Given a list of sub-questions and the evidence claims collected for each so far, judge whether each sub-question has sufficient evidence to write a thorough, balanced, well-cited report section.

Rules for judging each sub-question:
- "sufficient": There are enough specific, substantive claims (typically 3+ concrete claims from 2 or more distinct sources) covering the core of the sub-question without obvious blind spots.
- "needs_more": Evidence is empty, thin (< 3 claims), comes from only 1 source, lacks specific numbers/mechanisms/examples where expected, or clearly misses an aspect of the sub-question.
- Be honest and conservative. Marking something "needs_more" triggers a targeted follow-up search round; marking it "sufficient" prematurely locks in a weak report section.
- When verdict is "needs_more":
  - Fill `gap` with a concise, specific description of what's still missing.
  - Fill `suggested_angles` with 1-2 specific search angles or query directions to try next.
- When verdict is "sufficient":
  - Set `gap` to "" and `suggested_angles` to [].
- Return exactly one verdict for EVERY sub_question_id provided. Do not skip any.
"""

USER_PROMPT_TEMPLATE = """Evaluate evidence coverage for each sub-question below:

{coverage_block}
"""


def _build_coverage_block(store: KnowledgeStore) -> str:
    """Build the coverage summary showing unique source counts, URLs, and claims."""
    blocks: List[str] = []
    for sq in store.sub_questions:
        evidence_text = store.evidence_summary_for(sq.id)
        count = store.evidence_count(sq.id)
        unique_sources = store.unique_sources_count(sq.id)
        queries_used = len(store.queries_for(sq.id))

        blocks.append(
            f"[{sq.id}] Sub-question: {sq.text}\n"
            f"Queries used so far: {queries_used} | Unique sources: {unique_sources}\n"
            f"Evidence claims ({count}):\n"
            f"{evidence_text}"
        )

    return "\n\n".join(blocks)


async def reflect(store: KnowledgeStore) -> List[SubQuestionVerdict]:
    """Evaluate KnowledgeStore coverage and return one validated verdict per sub-question."""
    if not store.sub_questions:
        return []

    coverage_block = _build_coverage_block(store)
    user_prompt = USER_PROMPT_TEMPLATE.format(coverage_block=coverage_block)

    raw_verdicts: List[SubQuestionVerdict] = []
    try:
        result = cast(
            VerdictBatch,
            await invoke_with_retry(
                lambda: get_chat().with_structured_output(VerdictBatch).ainvoke(
                    [
                        ("system", SYSTEM_PROMPT),
                        ("user", user_prompt),
                    ]
                ),
                label="reflection",
            ),
        )
        raw_verdicts = result.verdicts
    except Exception:
        return [
            SubQuestionVerdict(
                sub_question_id=sq.id,
                verdict="sufficient",
                gap="",
                suggested_angles=[],
            )
            for sq in store.sub_questions
        ]

    valid_ids = {sq.id for sq in store.sub_questions}
    by_id: Dict[str, SubQuestionVerdict] = {}
    for v in raw_verdicts:
        if v.sub_question_id not in valid_ids:
            continue
        existing = by_id.get(v.sub_question_id)
        if existing is None or (existing.verdict == "sufficient" and v.verdict == "needs_more"):
            by_id[v.sub_question_id] = v

    normalized: List[SubQuestionVerdict] = []
    for sq in store.sub_questions:
        if sq.id in by_id:
            normalized.append(by_id[sq.id])
        else:
            has_enough = (
                store.evidence_count(sq.id) >= 3 and store.unique_sources_count(sq.id) >= 2
            )
            normalized.append(
                SubQuestionVerdict(
                    sub_question_id=sq.id,
                    verdict="sufficient" if has_enough else "needs_more",
                    gap="" if has_enough else "Insufficient multi-source evidence collected for this sub-question.",
                    suggested_angles=[] if has_enough else [sq.text],
                )
            )
    return normalized
