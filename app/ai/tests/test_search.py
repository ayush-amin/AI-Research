import pytest

from app.tools.search import build_search_variants, is_candidate_relevant, relevance_score

QUERY = "clinical impact of triage models"


@pytest.mark.parametrize(
    ("title", "url", "expected"),
    [
        ("Clinical triage study", "https://www.nih.gov/study", True),
        ("Clinical triage for each hospital patient", "https://example.com/post", True),
        ("Clinical triage for each hospital patient", "https://www.reddit.com/r/medicine", False),
        ("Football results", "https://example.com/sport", False),
    ],
    ids=["trusted domain", "relevant page", "blocked domain", "off topic"],
)
def test_relevance_filter(title, url, expected):
    query = QUERY if expected or "reddit" in url else "latest football results"

    assert is_candidate_relevant(query, title, "", url) is expected


def test_trusted_domains_score_higher():
    trusted = relevance_score(QUERY, "Triage", "", "https://nih.gov/a")
    other = relevance_score(QUERY, "Triage", "", "https://example.com/a")

    assert trusted > other


def test_search_variants_are_unique():
    variants = build_search_variants("AI triage", ["statistics", "Statistics"])

    assert len({variant.lower() for variant in variants}) == len(variants)
