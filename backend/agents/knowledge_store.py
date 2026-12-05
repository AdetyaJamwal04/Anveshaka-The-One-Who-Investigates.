from typing import List, Set
from schemas.schema import Evidence, SearchQuery, SubQuestion


class KnowledgeStore:
    """
    Per-query in-memory store that accumulates evidence, search queries,
    and sub-questions across multiple search rounds.
    """

    def __init__(self, sub_questions: List[SubQuestion]):
        self.sub_questions: List[SubQuestion] = list(sub_questions)
        self.search_queries: List[SearchQuery] = []
        self.evidence: List[Evidence] = []

    def evidence_for(self, sub_question_id: str) -> List[Evidence]:
        return [e for e in self.evidence if e.sub_question_id == sub_question_id]

    def evidence_count(self, sub_question_id: str) -> int:
        return sum(1 for e in self.evidence if e.sub_question_id == sub_question_id)

    def seen_urls_for(self, sub_question_id: str) -> Set[str]:
        return {e.source_url for e in self.evidence if e.sub_question_id == sub_question_id and e.source_url}

    def unique_sources_count(self, sub_question_id: str) -> int:
        return len(self.seen_urls_for(sub_question_id))

    def queries_for(self, sub_question_id: str) -> List[SearchQuery]:
        return [q for q in self.search_queries if q.sub_question_id == sub_question_id]

    def previously_searched_strings(self) -> Set[str]:
        return {q.query_string for q in self.search_queries}

    def add_queries(self, queries: List[SearchQuery]) -> None:
        self.search_queries.extend(queries)

    def add_evidence(self, evidence: List[Evidence]) -> None:
        valid_ids = {sq.id for sq in self.sub_questions}
        existing_keys = {
            (e.sub_question_id, e.source_url, " ".join(e.claim.split()).casefold())
            for e in self.evidence
        }
        for item in evidence:
            if valid_ids and item.sub_question_id not in valid_ids:
                continue
            norm_claim = " ".join((item.claim or "").split()).casefold()
            if not norm_claim:
                continue
            key = (item.sub_question_id, item.source_url, norm_claim)
            if key in existing_keys:
                continue
            existing_keys.add(key)
            self.evidence.append(item)

    def evidence_summary_for(self, sub_question_id: str) -> str:
        claims = self.evidence_for(sub_question_id)
        if not claims:
            return "No evidence collected."

        return "\n".join(
            f"  {i}. {e.claim} [source: {e.source_title} ({e.source_url})]"
            for i, e in enumerate(claims, start=1)
        )
