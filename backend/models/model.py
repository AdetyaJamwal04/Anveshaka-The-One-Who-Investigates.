import asyncio
import os
import re
from typing import Awaitable, Callable, Optional, Tuple, TypeVar
from weakref import WeakKeyDictionary
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import SecretStr
import config

T = TypeVar("T")

_LLM_SEMAPHORES: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = WeakKeyDictionary()
_NON_RETRYABLE_STATUS_RE = re.compile(r"\b(400|401|403|404)\b")
_NON_RETRYABLE_PHRASES = ("invalid_argument", "permission_denied", "unauthenticated")

_CHAT_INSTANCE: Optional["ThrottledChat"] = None
_CHAT_CONFIG: Optional[Tuple[str, str]] = None


def get_loop_semaphore(
    registry: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore],
    limit: int = 10,
) -> asyncio.Semaphore:
    """Return a semaphore bound to the currently running event loop."""
    loop = asyncio.get_running_loop()
    sem = registry.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(limit)
        registry[loop] = sem
    return sem


def _is_permanent_error(exc: Exception) -> bool:
    if isinstance(exc, (ValueError, TypeError, KeyError)):
        return True
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status in (400, 401, 403, 404):
        return True
    msg = str(exc).lower()
    if _NON_RETRYABLE_STATUS_RE.search(msg):
        return True
    return any(tok in msg for tok in _NON_RETRYABLE_PHRASES)


async def invoke_with_retry(
    coro_factory: Callable[[], Awaitable[T]],
    label: str,
    max_attempts: int = 5,
    retry_sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    """Execute an async LLM call with exponential backoff, skipping retries on permanent errors."""
    for attempt in range(max_attempts):
        try:
            return await coro_factory()
        except Exception as exc:
            print(f"[{label}] LLM call failed (attempt {attempt + 1}/{max_attempts}): {exc}")
            if _is_permanent_error(exc) or attempt >= max_attempts - 1:
                raise
            await retry_sleep(2 ** attempt)
    raise RuntimeError(f"[{label}] Exhausted {max_attempts} attempts")


class ThrottledChat(ChatGoogleGenerativeAI):
    """Wraps all async generation calls with a loop-scoped semaphore."""

    async def _agenerate(self, *args, **kwargs):
        async with get_loop_semaphore(_LLM_SEMAPHORES, limit=10):
            return await super()._agenerate(*args, **kwargs)

    async def _astream(self, *args, **kwargs):
        async with get_loop_semaphore(_LLM_SEMAPHORES, limit=10):
            async for chunk in super()._astream(*args, **kwargs):
                yield chunk


def get_chat() -> ThrottledChat:
    """Lazily instantiate and cache ThrottledChat so importing api/models works before keys are injected."""
    global _CHAT_INSTANCE, _CHAT_CONFIG
    active_model = os.getenv("MODEL_NAME") or config.model_name
    active_key = os.getenv("GEMINI_API_KEY") or config.GEMINI_API_KEY
    cfg = (active_model, active_key)
    if _CHAT_INSTANCE is None or _CHAT_CONFIG != cfg:
        _CHAT_INSTANCE = ThrottledChat(
            model=active_model,
            api_key=SecretStr(active_key) if active_key else None,
            retries=2,
            request_timeout=120,
        )
        _CHAT_CONFIG = cfg
    return _CHAT_INSTANCE
