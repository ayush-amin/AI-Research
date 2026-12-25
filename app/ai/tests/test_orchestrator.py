import asyncio
import time

import pytest

from app import orchestrator as orchestrator_module
from app.agents import search as search_agent_module
from app.llm import LLMGenerationResult
from app.orchestrator import ResearchOrchestrator
from app.schemas import ResearchRequest


class FallbackLLM:
    async def generate_json(self, prompt, fallback):
        return LLMGenerationResult(data=fallback, used_fallback=True, error="offline", model="stub")


class StubStore:
    def __init__(self, items=None, delay=0.0, error=None):
        self.items, self.delay, self.error = items or [], delay, error

    def retrieve(self, query):
        time.sleep(self.delay)
        if self.error:
            raise self.error
        return self.items


@pytest.fixture
def build(monkeypatch):
    def _build(store, web_results=(), web_steps=0):
        async def fake_search(query, limit=5):
            for _ in range(web_steps):
                await asyncio.sleep(0.1)
            return list(web_results)

        monkeypatch.setattr(orchestrator_module, "OllamaClient", FallbackLLM)
        monkeypatch.setattr(orchestrator_module, "RagStore", lambda: store)
        monkeypatch.setattr(search_agent_module, "search_web", fake_search)
        return ResearchOrchestrator()

    return _build


REQUEST = ResearchRequest(query="Impact of AI on hospital triage", session_id="s1")


async def test_run_completes_with_enough_sources(build, make_evidence):
    web = [make_evidence(f"https://nih.gov/{i}") for i in range(6)]
    orchestrator = build(StubStore([make_evidence("file://notes", "internal_doc")]), web)

    response = await orchestrator.run(REQUEST)

    assert response.status == "completed"
    assert response.report is not None and len(response.report.sources) == 7
    types = [event.type for event in response.events]
    assert types[0] == "planning_started" and types[-1] == "completed"
    assert "planner_warning" in types


async def test_run_is_partial_without_web_sources(build, make_evidence):
    orchestrator = build(StubStore([make_evidence("file://notes", "internal_doc")]))

    response = await orchestrator.run(REQUEST)

    assert response.status == "partial"
    assert "search_warning" in [event.type for event in response.events]
    assert response.report.confidence.overall <= 0.4


async def test_errors_become_a_failed_event(build):
    response = await build(StubStore(error=RuntimeError("chroma is down"))).run(REQUEST)

    assert response.status == "failed"
    assert response.events[-1].error == "chroma is down"


async def test_retrieval_does_not_block_web_search(build, make_evidence):
    web = [make_evidence(f"https://nih.gov/{i}") for i in range(6)]
    orchestrator = build(StubStore(delay=0.4), web, web_steps=4)

    started = time.perf_counter()
    await orchestrator.run(REQUEST)

    assert time.perf_counter() - started < 0.6
