import pytest

from app.agents.formatter import FormatterAgent
from app.agents.planner import PlannerAgent
from app.agents.validator import ValidatorAgent
from app.llm import LLMGenerationResult
from app.schemas import Confidence, ReportSection


class StubLLM:
    def __init__(self, data):
        self.data = data

    async def generate_json(self, prompt, fallback):
        return LLMGenerationResult(data=self.data, used_fallback=False, model="stub")


def section(*citations: str) -> ReportSection:
    return ReportSection(heading="Findings", content="Some finding.", citations=list(citations))


@pytest.mark.parametrize(
    "steps",
    [[{"step": "Search"}, {"step": "Write"}], ["Search", "Write"], [{"name": "Search"}, {"name": "Write"}]],
    ids=["documented shape", "plain strings", "other key name"],
)
async def test_planner_accepts_step_shapes_from_local_models(steps):
    result = await PlannerAgent(StubLLM({"steps": steps})).run("AI triage in hospitals")

    assert [step.step for step in result.output.steps] == ["Search", "Write"]


async def test_validator_caps_confidence_without_web_sources(make_evidence):
    evidence = [make_evidence(f"file://doc{i}", "internal_doc") for i in range(10)]

    _, confidence = await ValidatorAgent().run([section("file://doc0", "file://doc1")], evidence)

    assert confidence.overall <= 0.4
    assert confidence.data_quality <= 0.25


async def test_validator_trusts_well_sourced_reports(make_evidence):
    evidence = [make_evidence(f"https://nih.gov/{i}") for i in range(10)]

    _, confidence = await ValidatorAgent().run([section("https://nih.gov/0", "https://nih.gov/1")], evidence)

    assert confidence.overall == 1.0


@pytest.mark.parametrize(
    ("citations", "expected"),
    [((), "confidence is reduced"), (("https://nih.gov/0",), "single cited source")],
)
async def test_validator_flags_weak_sections(make_evidence, citations, expected):
    sections, _ = await ValidatorAgent().run([section(*citations)], [make_evidence("https://nih.gov/0")])

    assert expected in sections[0].content


async def test_formatter_deduplicates_sources(make_evidence):
    evidence = [make_evidence("https://nih.gov/a"), make_evidence("https://nih.gov/a"), make_evidence("https://nih.gov/b")]
    confidence = Confidence(overall=0.5, data_quality=0.5, source_reliability=0.5)

    report = await FormatterAgent().run("AI triage", [section("https://nih.gov/a", "https://nih.gov/a")], evidence, confidence)

    assert [source.url for source in report.sources].count("https://nih.gov/a") == 1
    assert len(report.sources) == 2
    assert report.sections[0].citations == ["https://nih.gov/a"]
