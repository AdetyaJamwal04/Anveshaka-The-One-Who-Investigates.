"""
Utility helper functions for Anveshaka.
"""

import re
from typing import List, Optional

STOP_WORDS = {
    "what", "is", "are", "the", "a", "an", "how", "does", "do", "in", "of", 
    "and", "for", "to", "on", "with", "by", "tell", "me", "about", "which",
    "one", "between", "versus", "vs", "compare", "analyze", "explain", "describe"
}


def slugify_topic(query: str, entities: Optional[List[str]] = None, max_words: int = 5) -> str:
    """
    Creates a clean, human-readable topic slug for report filenames.
    
    Examples:
      - entities=['Raw Pressery', 'Yu!'] -> 'raw_pressery_yu'
      - query='Impact of mephentermine on digestion' -> 'mephentermine_digestion'
    """
    def _tokenize(text: str) -> list[str]:
        cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", text).strip()
        return [w.lower() for w in cleaned.split() if w]

    used_query_fallback = not entities
    words = _tokenize(" ".join(entities[:3])) if entities else []
    if not words:
        words = _tokenize(query)
        used_query_fallback = True

    # If derived from raw query and not explicit entities, filter common stop words
    if used_query_fallback:
        filtered_words = [w for w in words if w not in STOP_WORDS]
        if filtered_words:
            words = filtered_words

    slug = "_".join(words[:max_words])[:50].rstrip("_")
    return slug if slug else "research_report"
