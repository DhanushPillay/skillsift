"""Tests for grouping errors into three failure patterns with verified jd_id examples."""

from pathlib import Path

from skillsift.diagnostics import build_failure_patterns
from skillsift.evaluator import evaluate_dataset
from skillsift.models import ScoringMode
from skillsift.parser import load_job_descriptions, parse_all_ground_truths
from skillsift.taxonomy import SkillTaxonomy

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RAW_JDS = DATA_DIR / "raw" / "job-descriptions-tagged.csv"
SKILL_CSV = DATA_DIR / "raw" / "skill-list.csv"
ALIASES_JSON = DATA_DIR / "taxonomy" / "aliases.json"


def test_build_three_failure_patterns_with_exact_counts_and_examples() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    records = load_job_descriptions(RAW_JDS)
    truths = parse_all_ground_truths(records, taxonomy)
    _, rows = evaluate_dataset(records, truths, taxonomy, ScoringMode.REQUIRED_STRICT)

    patterns = build_failure_patterns(rows)
    assert len(patterns) == 3

    p1, p2, p3 = patterns
    assert p1.count == 34  # 16 OOV soft skills + 18 non-canonical aliases
    assert p2.count == 12  # 12 company-prior hallucinations
    assert p3.count == 45  # 25 true required drops + 20 flat-tagged optional skills
    assert "16 generic soft skills" in p1.mechanism
    assert "18 unnormalized surface aliases" in p1.mechanism
    assert "25 explicitly stated required skills" in p3.mechanism
    assert "20/50 nice-to-have skills" in p3.mechanism

    for pattern in patterns:
        assert 2 <= len(pattern.examples) <= 3
        for example in pattern.examples:
            assert example.jd_id.startswith("JD")
            assert example.jd_id in pattern.affected_jd_ids
