import pytest

from app.schemas import EvidenceItem


@pytest.fixture
def make_evidence():
    def _make(url: str, source_type: str = "web", score: float = 0.8, snippet: str | None = None) -> EvidenceItem:
        return EvidenceItem(
            title=f"Clinical outcomes {url}",
            url=url,
            snippet=snippet or "A hospital study found that the triage model cut patient waiting time by 20 percent.",
            source_type=source_type,
            score=score,
        )

    return _make
