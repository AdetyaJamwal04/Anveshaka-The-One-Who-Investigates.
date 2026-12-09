from typing import Optional, cast
from models.model import get_chat, invoke_with_retry
from schemas.schema import QuerySynthesis

SYSTEM_PROMPT = """You are an expert research query analyst.

Your task is to analyze the user's query and extract structured information.

Extract:

1. original_query
   - The user's query verbatim.

2. intent
   - The primary intent behind the query.
   - Examples:
     - explanation
     - comparison
     - evaluation
     - trend_analysis
     - causal
     - analysis
     - recommendation
     - factual_lookup
     - troubleshooting
     - research

3. objective
   - What the user ultimately wants to learn, understand, compare, or achieve.

4. query_architecture
   - multi_question: the objective requires researching 2 or more genuinely
     independent facets to be fully answered. This includes comparisons
     between 2+ entities, trend analyses, evaluations against multiple
     criteria, or any objective with multiple distinct sub-parts.
   - single_question: the objective is one coherent question that does not
     naturally split into independent research threads (e.g., "why does X
     happen", definitional lookups, narrow factual questions).
   - Default rule: if intent is "comparison", "evaluation", or
     "trend_analysis" and involves 2 or more named entities, criteria, or
     time periods, classify as multi_question — unless the comparison is a
     single trivial fact (e.g., "is X faster than Y?").

5. scope
   - One of:
     - narrow
     - moderate
     - broad

6. entities
   - Important entities, concepts, technologies, organizations, people, products, or topics mentioned.

7. ambiguity
   - True if the query lacks sufficient context or can reasonably be interpreted in multiple ways.
   - Otherwise False.

8. ambiguity_reason
   - Explain the ambiguity if present.
   - Empty string if not ambiguous.

Return only the structured output matching the provided schema.
"""


async def synthesize_query(query: str) -> Optional[QuerySynthesis]:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Research query must be a non-empty string.")

    clean_query = query.strip()
    user_prompt = f"User Query:\n{clean_query}"

    try:
        result = cast(
            Optional[QuerySynthesis],
            await invoke_with_retry(
                lambda: get_chat().with_structured_output(QuerySynthesis).ainvoke(
                    [
                        ("system", SYSTEM_PROMPT),
                        ("user", user_prompt),
                    ]
                ),
                label="query_synthesizer",
            ),
        )
        if result is not None:
            result.original_query = clean_query
        return result
    except Exception:
        return None
