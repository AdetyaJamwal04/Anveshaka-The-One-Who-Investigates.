from typing import List, cast
from pydantic import BaseModel
from models.model import get_chat, invoke_with_retry
from schemas.schema import QuerySynthesis, SubQuestion

MAX_SUB_QUESTIONS = 6


class _RawSubQuestion(BaseModel):
    text: str
    priority: int


class SubQuestionList(BaseModel):
    """Container schema so with_structured_output returns a list of sub-questions."""

    sub_questions: List[_RawSubQuestion]


SYSTEM_PROMPT = """You are a research strategist decomposing a complex question into distinct,
independently researchable sub-questions.

Your job is NOT to answer the question. Your job is to break it into the
smallest set of genuinely distinct facets that, together, would let a
researcher fully address the objective.

Rules:
- Each sub-question must investigate a different facet. Do not produce
  rephrasings or near-duplicates of another sub-question.
- Each sub-question should be answerable through its own independent search
  - avoid sub-questions that depend on the answer to another sub-question
  first, unless the dependency is unavoidable.
- Assign an integer priority where 1 is highest/foundational priority and larger
  numbers are narrower or derived facets.
- Produce as many sub-questions as the objective genuinely requires -
  typically 2 to 4 (at most 6). Do not pad the list to hit a target count, and
  do not force decomposition where a facet doesn't naturally exist.
- Do not answer, explain, or add information. Only generate questions.
- Do NOT generate a sub-question that asks how the other facets relate to,
  influence, shape, or impact one another. Synthesizing connections across
  facets is the job of the final report, not a research sub-question.
"""

USER_PROMPT_TEMPLATE = """Objective: {objective}
Primary intent: {intent}
Key entities: {entities}

Decompose this objective into distinct sub-questions following the rules above.

Decomposition pattern by intent (use the one matching the primary intent above,
or the closest match if intent doesn't appear here):
- comparison: per-entity characteristics first, then explicit comparison
  dimensions (performance, cost, limitations, use case fit)
- trend_analysis: historical baseline -> recent developments -> drivers of
  change -> outlook
- explanation: mechanism/definition -> causes -> evidence/examples ->
  implications
- evaluation: criteria for judgment -> evidence per criterion ->
  counterarguments/limitations
- causal: direct mechanism -> contributing factors -> conditions under which
  it doesn't hold
"""


async def _call_llm_for_decomposition(synthesis: QuerySynthesis) -> List[_RawSubQuestion]:
    user_prompt = USER_PROMPT_TEMPLATE.format(
        objective=synthesis.objective,
        intent=synthesis.intent,
        entities=", ".join(synthesis.entities) if synthesis.entities else "none provided",
    )
    try:
        result = cast(
            SubQuestionList,
            await invoke_with_retry(
                lambda: get_chat().with_structured_output(SubQuestionList).ainvoke(
                    [
                        ("system", SYSTEM_PROMPT),
                        ("user", user_prompt),
                    ]
                ),
                label="subquestion_generator",
            ),
        )
        return result.sub_questions
    except Exception:
        return []


async def generate_sub_questions(synthesis: QuerySynthesis) -> list[SubQuestion]:
    """Decompose a QuerySynthesis into bounded, deduplicated SubQuestion items."""
    raw_items: List[_RawSubQuestion] = []
    if synthesis.query_architecture != "single_question":
        raw_items = await _call_llm_for_decomposition(synthesis)

    cleaned: List[_RawSubQuestion] = []
    seen_texts: set[str] = set()
    for item in sorted(raw_items, key=lambda x: x.priority):
        text = " ".join((item.text or "").split())
        if not text:
            continue
        key = text.casefold()
        if key in seen_texts:
            continue
        seen_texts.add(key)
        cleaned.append(_RawSubQuestion(text=text, priority=item.priority))
        if len(cleaned) >= MAX_SUB_QUESTIONS:
            break

    if not cleaned:
        return [
            SubQuestion(
                id="sq_1",
                text=synthesis.objective,
                priority=1,
                parent_intent=synthesis.intent,
                parent_entities=synthesis.entities,
            )
        ]

    return [
        SubQuestion(
            id=f"sq_{i + 1}",
            text=item.text,
            priority=item.priority,
            parent_intent=synthesis.intent,
            parent_entities=synthesis.entities,
        )
        for i, item in enumerate(cleaned)
    ]
