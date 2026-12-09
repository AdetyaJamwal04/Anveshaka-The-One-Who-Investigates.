"""
Report Synthesizer Agent.

Transforms raw, multi-round evidence claims into a comprehensive,
authoritative, and beautifully formatted research report with inline citations.
"""

from typing import Dict, List, Tuple
import asyncio  # kept for monkeypatch compatibility in tests if needed
import re
from agents.knowledge_store import KnowledgeStore
from models.model import get_chat, invoke_with_retry

SYSTEM_PROMPT = """You are a Principal Research Analyst and Domain Synthesis Specialist. Your job is to transform raw, extracted evidence claims into a comprehensive, authoritative, and deeply analytical research report.

Report Structure & Quality Requirements:

1. Title: Create an informative, authoritative title reflecting the core research inquiry.

2. Executive Summary:
   - High-level analytical overview synthesizing the primary findings.
   - "Key Takeaways" bullet points highlighting the most impactful conclusions.

3. Detailed Thematic Sections:
   - Structure the body of the report around logical themes derived from the research facets.
   - Use clear descriptive subheadings (###) to organize multi-dimensional topics.
   - Write in rich, flowing, multi-paragraph prose. Thoroughly unpack the evidence: explain mechanisms, causal chains, empirical statistics, and real-world implications.
   - Incorporate Markdown comparison or summary tables whenever data involves comparative attributes, numerical benchmarks, chemical/nutritional breakdowns, timelines, or trade-offs.
   - Contextualize Nuances & Limitations: If evidence on a specific sub-facet is sparse in public literature, analyze why rather than simply stating data is absent.

4. Strategic Conclusion & Outlook:
   - Synthesize the overarching findings, trade-offs, and future trajectory of the topic.

5. Rigorous Inline Citations:
   - You MUST use inline citations (e.g., [1], [2]) whenever stating facts, metrics, or claims derived from the evidence.
   - Every substantive assertion must be directly grounded in its citation source.

6. References Section:
   - Provide a clean, numbered list of references at the end matching the provided Source Mapping.

Formatting & Tone:
- Maintain an authoritative, strictly objective, and analytically rigorous tone.
- Avoid promotional language and loaded rhetoric.
- Represent all major viewpoints with proportionate empirical weight.
"""


def _build_evidence_block(store: KnowledgeStore) -> Tuple[str, Dict[str, Tuple[str, int]]]:
    url_to_info: Dict[str, Tuple[str, int]] = {}
    next_id = 1

    blocks: List[str] = []
    for sq in store.sub_questions:
        claims = store.evidence_for(sq.id)
        if not claims:
            continue

        blocks.append(f"### Research Facet: {sq.text}")
        for claim in claims:
            url = claim.source_url
            title = claim.source_title or "Web Source"
            if url not in url_to_info:
                url_to_info[url] = (title, next_id)
                next_id += 1

            _, citation_id = url_to_info[url]
            blocks.append(f"- {claim.claim} [{citation_id}]")
        blocks.append("")

    return "\n".join(blocks), url_to_info


def _extract_text_content(content) -> str:
    """Extract clean markdown text, skipping non-text metadata/thinking blocks and None values."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for p in content:
            if isinstance(p, str):
                parts.append(p)
            elif isinstance(p, dict):
                if p.get("type") == "thinking":
                    continue
                text = p.get("text")
                if isinstance(text, str):
                    parts.append(text)
            else:
                if getattr(p, "type", None) == "thinking":
                    continue
                text = getattr(p, "text", None)
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return str(content)


def _strip_out_of_range_citations(report_text: str, max_source_id: int) -> str:
    """Remove hallucinated inline [N] markers outside 1..max_source_id while preserving links."""
    return re.sub(
        r"[ \t]*\[(\d+)\](?!\()",
        lambda m: m.group(0) if 1 <= int(m.group(1)) <= max_source_id else "",
        report_text,
    )


async def synthesize_report(query: str, store: KnowledgeStore) -> str:
    """Transform accumulated KnowledgeStore evidence into a cited markdown report."""
    if not store.evidence:
        return (
            f"# {query}\n\n"
            "## Insufficient Evidence\n\n"
            "No verifiable search evidence could be retrieved to answer this inquiry reliably."
        )

    evidence_block, url_to_info = _build_evidence_block(store)
    sorted_sources = sorted(url_to_info.items(), key=lambda x: x[1][1])
    mapping_block = "\n".join(f"[{info[1]}] {info[0]} - {url}" for url, info in sorted_sources)

    user_prompt = (
        f"Original Research Inquiry: {query}\n\n"
        f"Accumulated Evidence by Theme:\n{evidence_block}\n\n"
        f"Source Mapping:\n{mapping_block}\n\n"
        "Please generate the exhaustive, highly structured, and fully cited research report now.\n"
    )

    response = await invoke_with_retry(
        lambda: get_chat().ainvoke(
            [
                ("system", SYSTEM_PROMPT),
                ("user", user_prompt),
            ]
        ),
        label="report_synthesizer",
        retry_sleep=asyncio.sleep,
    )
    report_text = _extract_text_content(response.content).strip()
    if not report_text:
        raise RuntimeError("LLM returned an empty report.")

    if sorted_sources:
        max_source_id = max(info[1] for _, info in sorted_sources)
        report_text = _strip_out_of_range_citations(report_text, max_source_id)

    lowered = report_text.lower()
    if sorted_sources and "## references" not in lowered and "# references" not in lowered:
        refs = "\n".join(f"[{info[1]}] {info[0]} — {url}" for url, info in sorted_sources)
        report_text = f"{report_text}\n\n## References\n\n{refs}"

    return report_text
