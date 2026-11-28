"""Tests for multi-policy skill tag evaluation and per-JD labeling invariants."""

from pathlib import Path

from skillsift.evaluator import compute_wrong_breakdown, evaluate_dataset
from skillsift.models import ScoringMode, WrongTagReason
from skillsift.parser import load_job_descriptions, parse_all_ground_truths
from skillsift.taxonomy import SkillTaxonomy

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RAW_JDS = DATA_DIR / "raw" / "job-descriptions-tagged.csv"
SKILL_CSV = DATA_DIR / "raw" / "skill-list.csv"
ALIASES_JSON = DATA_DIR / "taxonomy" / "aliases.json"


def test_primary_required_strict_evaluation_exact_counts() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    records = load_job_descriptions(RAW_JDS)
    truths = parse_all_ground_truths(records, taxonomy)

    metrics, rows = evaluate_dataset(records, truths, taxonomy, ScoringMode.REQUIRED_STRICT)

    assert metrics.total_jds == 50
    assert metrics.total_predicted == 200
    assert metrics.total_expected_for_recall == 177
    assert metrics.right_count == 134
    assert metrics.wrong_count == 66
    assert metrics.missing_count == 43
    assert metrics.right_count + metrics.wrong_count == metrics.total_predicted
    assert metrics.right_count + metrics.missing_count == metrics.total_expected_for_recall

    breakdown = compute_wrong_breakdown(rows)
    assert breakdown == {
        WrongTagReason.OPTIONAL_AS_FLAT_TAG: 20,
        WrongTagReason.NON_CANONICAL_ALIAS: 18,
        WrongTagReason.OOV_SOFT_SKILL: 16,
        WrongTagReason.COMPANY_PRIOR_HALLUCINATION: 12,
    }
    assert sum(breakdown.values()) == metrics.wrong_count


def test_sensitivity_modes_preserve_conservation_laws() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    records = load_job_descriptions(RAW_JDS)
    truths = parse_all_ground_truths(records, taxonomy)

    opt_strict, _ = evaluate_dataset(
        records, truths, taxonomy, ScoringMode.OPTIONAL_TOLERANT_STRICT
    )
    assert opt_strict.right_count == 154
    assert opt_strict.wrong_count == 46
    assert opt_strict.missing_count == 43

    req_norm, _ = evaluate_dataset(records, truths, taxonomy, ScoringMode.REQUIRED_NORMALIZED)
    assert req_norm.right_count == 152
    assert req_norm.wrong_count == 48
    assert req_norm.missing_count == 25

    opt_norm, _ = evaluate_dataset(
        records, truths, taxonomy, ScoringMode.OPTIONAL_TOLERANT_NORMALIZED
    )
    assert opt_norm.right_count == 172
    assert opt_norm.wrong_count == 28
    assert opt_norm.missing_count == 25

    for mode in ScoringMode:
        metrics, _ = evaluate_dataset(records, truths, taxonomy, mode)
        assert metrics.right_count + metrics.wrong_count == metrics.total_predicted
        assert abs((metrics.recall + metrics.miss_rate) - 1.0) < 1e-4
        assert 0.0 <= metrics.recall <= 1.0
        assert 0.0 <= metrics.precision <= 1.0


def test_primary_missing_optional_reflects_tagged_bonus() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    records = load_job_descriptions(RAW_JDS)
    truths = parse_all_ground_truths(records, taxonomy)

    _, rows = evaluate_dataset(records, truths, taxonomy, ScoringMode.REQUIRED_STRICT)
    jd004 = next(row for row in rows if row.jd_id == "JD004")

    assert jd004.tagged_optional == ("SEO",)
    assert jd004.missing_optional == ()


def test_duplicate_required_tag_is_not_a_hallucination() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    records = load_job_descriptions(RAW_JDS)
    truths = parse_all_ground_truths(records, taxonomy)
    skill = truths[0].required_skills[0]
    duplicated = records[0].model_copy(update={"model_tags": (skill, skill)})

    _, rows = evaluate_dataset([duplicated], [truths[0]], taxonomy, ScoringMode.REQUIRED_STRICT)

    assert rows[0].right_tags == (skill,)
    assert rows[0].wrong_tags == (skill,)
    assert rows[0].wrong_details[0].reason == WrongTagReason.DUPLICATE_TAG
