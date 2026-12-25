from __future__ import annotations

import asyncio

from app.schemas import EvidenceItem
from app.tools.rag import RagStore


class RagAgent:
    def __init__(self, store: RagStore) -> None:
        self.store = store

    async def run(self, query: str) -> list[EvidenceItem]:
        # Chroma is synchronous; run it in a thread so it overlaps with web search.
        return await asyncio.to_thread(self.store.retrieve, query)
