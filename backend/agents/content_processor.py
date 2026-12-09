import asyncio
from typing import Dict, List, Optional, Set, Tuple, cast
from pydantic import BaseModel
from models.model import get_chat, invoke_with_retry
from schemas.schema import Evidence, SearchResult, SubQuestion

_MAX_SOURCE_CHARS = 8000


class _RawEvidence(BaseModel):
    source_id: str
    claim: str


class EvidenceBatch(BaseModel):
    """Container schema so with_structured_output returns multiple claims."""

    evidence: List[_RawEvidence]


SYSTEM_PROMPT = """You are an objective research evidence extractor. Given a sub-question and a batch of web search results, extract specific, factual, traceable claims that help answer the sub-question.

Rules:
- Each claim MUST be directly supported by one of the provided sources. Do not extrapolate, invent, or blend facts across sources into a single unattributable claim.
- Cite the exact source_id (e.g., "src_1") that supports each claim.
- Make each claim self-contained and concrete: include specific numbers, dates, entity names, mechanisms, or findings when present.
- Avoid vague or meta claims like "this article discusses X" or "there are several factors".
- Do not include markdown formatting inside the claim text.
- If a source contains nothing relevant to the sub-question, simply extract no claims from it.
"""

USER_PROMPT_TEMPLATE = """Sub-question: {sub_question_text}

Sources:
{sources_block}

Extract all factual claims from these sources that help answer the sub-question.
"""


def _dedupe_by_url(results: List[SearchResult]) -> List[SearchResult]:
    seen_urls: Set[str] = set()
    deduped: List[SearchResult] = []
    for sr in results:
        if sr.url not in seen_urls:
            seen_urls.add(sr.url)
            deduped.append(sr)
    return deduped


def _build_sources_block(search_results: List[SearchResult]) -> Tuple[str, Dict[str, SearchResult]]:
    blocks: List[str] = []
    source_map: Dict[str, SearchResult] = {}

    for i, sr in enumerate(search_results, start=1):
        src_id = f"src_{i}"
        source_map[src_id] = sr
        body = sr.content[:_MAX_SOURCE_CHARS] if len(sr.content) > _MAX_SOURCE_CHARS else sr.content
        blocks.append(
            f"[{src_id}] Title: {sr.title}\n"
            f"URL: {sr.url}\n"
            f"Content:\n{body}"
        )

    return "\n\n---\n\n".join(blocks), source_map


async def _call_llm_for_evidence_extraction(
    sub_question_text: str,
    search_results: List[SearchResult],
) -> Tuple[List[_RawEvidence], Dict[str, SearchResult]]:
    sources_block, source_map = _build_sources_block(search_results)
    user_prompt = USER_PROMPT_TEMPLATE.format(
        sub_question_text=sub_question_text,
        sources_block=sources_block,
    )

    try:
        result = cast(
            EvidenceBatch,
            await invoke_with_retry(
                lambda: get_chat().with_structured_output(EvidenceBatch).ainvoke(
                    [
                        ("system", SYSTEM_PROMPT),
                        ("user", user_prompt),
                    ]
                ),
                label="content_processor",
            ),
        )
        return result.evidence, source_map
    except Exception:
        return [], source_map


async def extract_evidence(
    sub_questions: List[SubQuestion],
    search_results: List[SearchResult],
    seen_urls_by_sq: Optional[Dict[str, Set[str]]] = None,
) -> List[Evidence]:
    """Extract deduplicated, ranked evidence claims per sub-question."""
    grouped: Dict[str, List[SearchResult]] = {sq.id: [] for sq in sub_questions}
    for sr in search_results:
        grouped.setdefault(sr.sub_question_id, []).append(sr)

    async def _extract_for_sq(sq: SubQuestion) -> List[Evidence]:
        already_seen = (seen_urls_by_sq or {}).get(sq.id, set())
        sq_results = sorted(
            (sr for sr in grouped.get(sq.id, []) if sr.url not in already_seen),
            key=lambda r: r.score,
            reverse=True,
        )
        sq_results = _dedupe_by_url(sq_results)[:6]
        if not sq_results:
            return []

        raw_evidence, source_map = await _call_llm_for_evidence_extraction(sq.text, sq_results)

        evidence_items: List[Evidence] = []
        seen_claims: Set[Tuple[str, str]] = set()
        for item in raw_evidence:
            source = source_map.get(item.source_id)
            if source is None:
                continue
            claim_text = " ".join((item.claim or "").split())
            if not claim_text:
                continue
            dedupe_key = (source.url, claim_text.casefold())
            if dedupe_key in seen_claims:
                continue
            seen_claims.add(dedupe_key)

            evidence_items.append(
                Evidence(
                    sub_question_id=sq.id,
                    claim=claim_text,
                    source_url=source.url,
                    source_title=source.title,
                )
            )
        return evidence_items

    results = await asyncio.gather(*(_extract_for_sq(sq) for sq in sub_questions))
    all_evidence: List[Evidence] = []
    for batch in results:
        all_evidence.extend(batch)
    return all_evidence
