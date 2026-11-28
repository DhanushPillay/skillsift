"""Tests for canonical taxonomy loading, alias normalization, and boundary-safe text matching."""

import json
from pathlib import Path

import pytest

from skillsift.taxonomy import SkillTaxonomy

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
SKILL_CSV = DATA_DIR / "raw" / "skill-list.csv"
ALIASES_JSON = DATA_DIR / "taxonomy" / "aliases.json"


def test_load_canonical_taxonomy_counts_and_membership() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    assert len(taxonomy.skills) == 54
    assert taxonomy.is_canonical("Node.js")
    assert taxonomy.is_canonical("Financial Modelling")
    assert not taxonomy.is_canonical("Node")
    assert not taxonomy.is_canonical("Leadership")


def test_normalize_alias_vs_canonical_vs_oov() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    assert taxonomy.normalize("Node") == ("Node.js", True)
    assert taxonomy.normalize("Financial Modeling") == ("Financial Modelling", True)
    assert taxonomy.normalize("Python") == ("Python", False)
    assert taxonomy.normalize("Leadership") == ("Leadership", False)


def test_invalid_alias_target_raises_value_error(tmp_path: Path) -> None:
    bad_aliases = tmp_path / "aliases.json"
    bad_aliases.write_text(
        json.dumps({"aliases": {"BadAlias": "Nonexistent Skill"}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Nonexistent Skill"):
        SkillTaxonomy.from_files(SKILL_CSV, bad_aliases)


def test_boundary_safe_text_grounding_avoids_substring_false_positives() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    # "Delhi NCR" and "Rs 20,000" must NOT trigger "R";
    # "PostgreSQL" must NOT trigger "SQL";
    # "JavaScript" must NOT trigger "Java";
    # "C++" MUST match cleanly despite non-word '+' characters.
    text = (
        "Join our team in Delhi NCR (Stipend: Rs 20,000). "
        "You will use PostgreSQL, JavaScript, and C++ every day."
    )
    found = taxonomy.find_grounded_skills_in_text(text)
    assert found == {"PostgreSQL", "JavaScript", "C++"}


def test_longer_canonical_skill_wins_over_nested_skill() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    text = "We need someone who knows User Research."
    assert taxonomy.is_grounded_in_text("User Research", text)
    assert not taxonomy.is_grounded_in_text("Research", text)
    assert taxonomy.is_grounded_in_text("Research", "We need someone who knows Research.")
