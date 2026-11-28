"""Tests for loading raw JDs and extracting required/nice-to-have ground truth."""

from pathlib import Path

import pytest

from skillsift.models import JDRecord
from skillsift.parser import (
    load_job_descriptions,
    parse_all_ground_truths,
    parse_ground_truth,
)
from skillsift.taxonomy import SkillTaxonomy

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RAW_JDS = DATA_DIR / "raw" / "job-descriptions-tagged.csv"
SKILL_CSV = DATA_DIR / "raw" / "skill-list.csv"
ALIASES_JSON = DATA_DIR / "taxonomy" / "aliases.json"


def test_load_50_job_descriptions() -> None:
    records = load_job_descriptions(RAW_JDS)
    assert len(records) == 50
    assert records[0].jd_id == "JD001"
    assert records[-1].jd_id == "JD050"
    assert sum(len(r.model_tags) for r in records) == 200


def test_parse_all_50_jds_strictly_matches_taxonomy() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    records = load_job_descriptions(RAW_JDS)
    truths = parse_all_ground_truths(records, taxonomy)

    assert len(truths) == 50
    assert sum(len(t.required_skills) for t in truths) == 177
    assert sum(len(t.nice_to_have_skills) for t in truths) == 50
    for truth in truths:
        assert len(truth.required_skills) >= 3
        assert len(truth.nice_to_have_skills) == 1
        assert set(truth.required_skills).isdisjoint(truth.nice_to_have_skills)


def test_unrecognized_skill_in_jd_raises_explicit_error() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    bad_record = JDRecord(
        jd_id="JD999",
        title="Test Intern",
        company="Test Co",
        description="Required: Python and UnknownSkillXYZ. Nice to have: SQL.",
        model_tags=("Python",),
    )
    with pytest.raises(ValueError, match="UnknownSkillXYZ"):
        parse_ground_truth(bad_record, taxonomy)


def test_duplicate_skill_inside_a_tier_raises_explicit_error() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    duplicate_record = JDRecord(
        jd_id="JD997",
        title="Test Intern",
        company="Test Co",
        description="Required: Python and Python. Nice to have: SQL.",
        model_tags=("Python",),
    )
    with pytest.raises(ValueError, match="Duplicate"):
        parse_ground_truth(duplicate_record, taxonomy)


def test_missing_required_clause_raises_explicit_error() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    empty_record = JDRecord(
        jd_id="JD998",
        title="Test Intern",
        company="Test Co",
        description="Good communication matters in this team.",
        model_tags=("Python",),
    )
    with pytest.raises(ValueError, match="required"):
        parse_ground_truth(empty_record, taxonomy)
