import asyncio
import html
import os
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any, Dict, List, Literal, Optional, cast
from weakref import WeakKeyDictionary

from tavily import AsyncTavilyClient

import config
from models.model import get_loop_semaphore
from schemas.schema import SearchQuery, SearchResult

_TAVILY_CLIENTS: WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncTavilyClient] = WeakKeyDictionary()
_TAVILY_SEMAPHORES: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = WeakKeyDictionary()


def _get_tavily_client() -> AsyncTavilyClient:
    """Return a loop-scoped AsyncTavilyClient so httpx pools never cross closed event loops."""
    loop = asyncio.get_running_loop()
    client = _TAVILY_CLIENTS.get(loop)
    if client is None:
        api_key = os.getenv("TAVILY_API_KEY") or config.TAVILY_API_KEY
        client = AsyncTavilyClient(api_key=api_key) if api_key else AsyncTavilyClient()
        _TAVILY_CLIENTS[loop] = client
    return client
DEFAULT_SEARCH_DEPTH = os.getenv("TAVILY_SEARCH_DEPTH", "basic")

_MARKDOWN_LINK_PATTERN = re.compile(r"!?\[[^\]]*\]\([^)]*\)")

_PDF_ARTIFACT_MARKERS = (
    "endobj", "endstream", "<rdf:rdf>", "xmpmeta",
    "<pdf:producer>", "extensisfontsense", "<xmp:createdate>",
)

_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "gclid", "fbclid", "msclkid", "ref", "mc_cid", "mc_eid",
}

_AUTHORITY_TLDS = (".edu", ".gov", ".org")
_AUTHORITY_DOMAINS = (
    "arxiv.org", "nature.com", "science.org",
    "ieee.org", "acm.org", "github.com", "wikipedia.org", "nih.gov", "cdc.gov",
)


def _is_valid_http_url(url: str) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    try:
        parsed = urllib.parse.urlparse(url.strip())
        return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _canonicalize_url(url: str) -> str:
    """Normalize scheme/host, drop fragments, and strip marketing/tracking params."""
    try:
        parsed = urllib.parse.urlparse(url.strip())
        query_dict = urllib.parse.parse_qs(parsed.query, keep_blank_values=True) if parsed.query else {}
        clean_query = {
            k: v
            for k, v in query_dict.items()
            if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")
        }
        new_query = urllib.parse.urlencode(clean_query, doseq=True)
        return urllib.parse.urlunparse(
            parsed._replace(
                scheme=parsed.scheme.lower(),
                netloc=parsed.netloc.lower(),
                query=new_query,
                fragment="",
            )
        )
    except Exception:
        return url


def _compute_authority_score(url: str, base_score: float = 0.5) -> float:
    """Compute an authority score heuristic using the URL host only."""
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
    except Exception:
        host = ""

    score = float(base_score)
    is_auth = any(host.endswith(tld) for tld in _AUTHORITY_TLDS) or any(
        host == dom or host.endswith("." + dom) for dom in _AUTHORITY_DOMAINS
    )
    if is_auth:
        score += 0.3
    return min(1.0, round(score, 2))


def _is_low_quality_content(
    content: Optional[str],
    min_length: int = 200,
    max_link_coverage: float = 0.3,
    min_alpha_ratio: float = 0.6,
) -> bool:
    """Flags content that's unusable for downstream synthesis."""
    if not content or len(content) < min_length:
        return True

    lowered = content.lower()
    if any(marker in lowered for marker in _PDF_ARTIFACT_MARKERS):
        return True

    link_matches = _MARKDOWN_LINK_PATTERN.findall(content)
    link_chars = sum(len(m) for m in link_matches)
    if link_chars / len(content) > max_link_coverage:
        return True

    non_ws = sum(1 for c in content if not c.isspace())
    alnum_chars = sum(1 for c in content if c.isalnum())
    if non_ws == 0 or (alnum_chars / non_ws) < min_alpha_ratio:
        return True

    return False


def _unwrap_ddg_url(raw_url: str) -> str:
    """Decode DuckDuckGo Lite redirect URLs (//duckduckgo.com/l/?uddg=...) if present."""
    candidate = html.unescape(raw_url.strip())
    if candidate.startswith("//"):
        candidate = "https:" + candidate
    parsed = urllib.parse.urlparse(candidate)
    if (parsed.netloc.endswith("duckduckgo.com") or not parsed.netloc) and parsed.path.startswith("/l/"):
        uddg = urllib.parse.parse_qs(parsed.query).get("uddg", [])
        if uddg:
            return urllib.parse.unquote(uddg[0])
        return ""
    if "duckduckgo.com" in parsed.netloc:
        return ""
    return candidate


class _DDGLiteParser(HTMLParser):
    """Pairs each DuckDuckGo Lite result-link with its immediately following result-snippet."""

    def __init__(self) -> None:
        super().__init__()
        self.items: List[Dict[str, str]] = []
        self._pending_link: Optional[Dict[str, str]] = None
        self._capture_kind: Optional[str] = None
        self._buffer: List[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        classes = set(attr_map.get("class", "").split())
        if tag.lower() == "a" and "result-link" in classes:
            self._capture_kind = "link"
            self._buffer = []
            self._pending_link = {"href": attr_map.get("href", ""), "title": ""}
        elif tag.lower() == "td" and "result-snippet" in classes and self._pending_link is not None:
            self._capture_kind = "snippet"
            self._buffer = []

    def handle_data(self, data: str) -> None:
        if self._capture_kind:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._capture_kind == "link" and tag.lower() == "a":
            if self._pending_link is not None:
                self._pending_link["title"] = " ".join("".join(self._buffer).split())
            self._capture_kind = None
            self._buffer = []
        elif self._capture_kind == "snippet" and tag.lower() == "td":
            snippet = " ".join("".join(self._buffer).split())
            if self._pending_link is not None:
                self.items.append({
                    "url": self._pending_link["href"],
                    "title": self._pending_link["title"],
                    "content": snippet,
                })
                self._pending_link = None
            self._capture_kind = None
            self._buffer = []


def _parse_ddg_lite_html(page: str, max_results: int = 5) -> List[Dict[str, Any]]:
    parser = _DDGLiteParser()
    parser.feed(page)
    parser.close()

    results: List[Dict[str, Any]] = []
    for raw in parser.items:
        resolved = _unwrap_ddg_url(raw["url"])
        if not _is_valid_http_url(resolved):
            continue
        results.append({
            "url": _canonicalize_url(resolved),
            "title": html.unescape(raw["title"]),
            "content": html.unescape(raw["content"]),
            "score": 0.6,
            "provider": "duckduckgo",
        })
        if len(results) >= max_results:
            break
    return results


async def _execute_ddg_fallback(query: str, max_results: int = 5) -> List[Dict[str, Any]]:
    """Zero-key resilient web search fallback using DuckDuckGo Lite."""
    def _fetch_sync() -> List[Dict[str, Any]]:
        data = urllib.parse.urlencode({"q": query}).encode()
        req = urllib.request.Request(
            "https://lite.duckduckgo.com/lite/",
            data=data,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                page = resp.read().decode("utf-8", errors="ignore")
            return _parse_ddg_lite_html(page, max_results=max_results)
        except Exception as e:
            print(f"[search_executor] DuckDuckGo fallback error for '{query}': {e}")
            return []

    return await asyncio.to_thread(_fetch_sync)


_SearchDepth = Literal["basic", "advanced", "fast", "ultra-fast"]
_VALID_SEARCH_DEPTHS = ("basic", "advanced", "fast", "ultra-fast")


async def _execute_single_query(
    query_string: str,
    max_results: int = 5,
    search_depth: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Execute search with primary Tavily provider and automated DuckDuckGo fallback."""
    raw_depth = search_depth or DEFAULT_SEARCH_DEPTH
    depth: _SearchDepth = cast(
        _SearchDepth,
        raw_depth if raw_depth in _VALID_SEARCH_DEPTHS else "basic",
    )
    raw_results: List[Dict[str, Any]] = []

    def _normalize_tavily(resp: Any) -> List[Dict[str, Any]]:
        if not isinstance(resp, dict):
            return []
        items = resp.get("results") or []
        out: List[Dict[str, Any]] = []
        for r in items:
            if isinstance(r, dict):
                copy = dict(r)
                copy["provider"] = "tavily"
                out.append(copy)
        return out

    async with get_loop_semaphore(_TAVILY_SEMAPHORES, limit=10):
        client = _get_tavily_client()
        try:
            resp = await client.search(
                query=query_string,
                search_depth=depth,
                max_results=max_results,
            )
            raw_results = _normalize_tavily(resp)
        except Exception as e:
            print(f"[search_executor] Tavily primary search error for '{query_string}' ({e})")
            if depth != "basic":
                try:
                    resp = await client.search(
                        query=query_string,
                        search_depth="basic",
                        max_results=max_results,
                    )
                    raw_results = _normalize_tavily(resp)
                except Exception as e2:
                    print(f"[search_executor] Tavily basic retry failed for '{query_string}': {e2}")

    if not raw_results:
        print(f"[search_executor] Activating DuckDuckGo fallback for '{query_string}'...")
        raw_results = await _execute_ddg_fallback(query_string, max_results=max_results)

    return raw_results


async def execute_and_clean_searches(
    search_queries: List[SearchQuery],
    max_results: int = 5,
) -> List[SearchResult]:
    """Execute searches, validate/canonicalize URLs, filter low-quality content, and score authority."""
    results: List[SearchResult] = []

    async def fetch_and_process(sq: SearchQuery) -> List[SearchResult]:
        try:
            raw_results = await _execute_single_query(sq.query_string, max_results=max_results)
        except Exception as e:
            print(f"[search_executor] All search providers failed for '{sq.query_string}': {e}")
            sq.status = "failed"
            return []

        if not raw_results:
            sq.status = "failed"
            return []

        survived_count = 0
        local_results: List[SearchResult] = []
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            raw_url = item.get("url") or ""
            if not _is_valid_http_url(raw_url):
                continue

            provider = str(item.get("provider") or "tavily")
            content = str(item.get("content") or "")
            min_len = 60 if provider == "duckduckgo" else 200
            if _is_low_quality_content(content, min_length=min_len):
                continue

            clean_url = _canonicalize_url(raw_url)
            raw_score = item.get("score")
            base_score = float(raw_score) if isinstance(raw_score, (int, float)) else 0.5
            authority_score = _compute_authority_score(clean_url, base_score=base_score)

            survived_count += 1
            local_results.append(
                SearchResult(
                    search_query_id=sq.id,
                    sub_question_id=sq.sub_question_id,
                    url=clean_url,
                    title=str(item.get("title") or ""),
                    content=content,
                    score=authority_score,
                    provider=provider,
                )
            )

        sq.status = "executed" if survived_count > 0 else "failed"
        return local_results

    batch_results = await asyncio.gather(*(fetch_and_process(sq) for sq in search_queries))
    for sublist in batch_results:
        results.extend(sublist)

    return results
