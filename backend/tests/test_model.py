import asyncio
import os
import subprocess
import sys
from unittest.mock import AsyncMock, patch
from weakref import WeakKeyDictionary
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import SecretStr
from models.model import ThrottledChat, get_chat, get_loop_semaphore, invoke_with_retry


def test_get_loop_semaphore_isolates_across_event_loops():
    registry: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = WeakKeyDictionary()

    async def contend():
        sem = get_loop_semaphore(registry, limit=2)

        async def worker():
            async with sem:
                await asyncio.sleep(0.005)

        await asyncio.gather(*(worker() for _ in range(6)))

    asyncio.run(contend())
    asyncio.run(contend())


def test_throttled_chat_agenerate_over_10_tasks_across_event_loops():
    instance = ThrottledChat(model="gemini-2.5-flash", api_key=SecretStr("test-key"), retries=2)
    fake_result = ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])

    async def run_batch():
        with patch(
            "langchain_google_genai.ChatGoogleGenerativeAI._agenerate",
            AsyncMock(return_value=fake_result),
        ):
            tasks = [instance._agenerate([HumanMessage(content="hi")]) for _ in range(12)]
            results = await asyncio.gather(*tasks)
            assert len(results) == 12

    asyncio.run(run_batch())
    asyncio.run(run_batch())


@pytest.mark.anyio
async def test_invoke_with_retry_retries_transient_then_succeeds():
    attempts = 0
    sleeps = []

    async def fake_sleep(delay: float):
        sleeps.append(delay)

    async def op():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RuntimeError("429 Resource Exhausted")
        return "ok"

    result = await invoke_with_retry(op, label="test", max_attempts=5, retry_sleep=fake_sleep)
    assert result == "ok"
    assert attempts == 3
    assert sleeps == [1, 2]


@pytest.mark.anyio
async def test_invoke_with_retry_retries_transient_containing_4000_or_8403():
    attempts = 0

    async def fake_sleep(_delay: float):
        return None

    async def op():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("timeout after 4000ms on port 8403")
        return "recovered"

    result = await invoke_with_retry(op, label="test", max_attempts=3, retry_sleep=fake_sleep)
    assert result == "recovered"
    assert attempts == 2


@pytest.mark.anyio
async def test_invoke_with_retry_skips_permanent_errors():
    attempts = 0

    async def fake_sleep(_delay: float):
        raise AssertionError("Should not sleep on permanent error")

    async def bad_op():
        nonlocal attempts
        attempts += 1
        raise ValueError("Invalid argument")

    with pytest.raises(ValueError, match="Invalid argument"):
        await invoke_with_retry(bad_op, label="test", max_attempts=5, retry_sleep=fake_sleep)
    assert attempts == 1


def test_throttled_chat_max_retries_capped_and_has_astream(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    c = get_chat()
    assert c.max_retries <= 2
    assert "_astream" in type(c).__dict__


def test_api_imports_and_readiness_503_without_gemini_key():
    env = dict(os.environ)
    env["GEMINI_API_KEY"] = ""
    env["GOOGLE_API_KEY"] = ""
    env["TAVILY_API_KEY"] = ""
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; sys.path.insert(0, 'backend'); "
                "import config; config.GEMINI_API_KEY=''; config.TAVILY_API_KEY=''; "
                "from fastapi.testclient import TestClient; import api; "
                "r = TestClient(api.app).get('/health/ready'); "
                "assert r.status_code == 503, f'got {r.status_code}: {r.text}'"
            ),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
