"""Tests for the production post-processing remediation gate and before/after benchmark."""

from pathlib import Path

from skillsift.models import JDRecord
from skillsift.parser import load_job_descriptions, parse_all_ground_truths
from skillsift.remediation import SkillPostProcessor, run_remediation_benchmark
from skillsift.taxonomy import SkillTaxonomy

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RAW_JDS = DATA_DIR / "raw" / "job-descriptions-tagged.csv"
SKILL_CSV = DATA_DIR / "raw" / "skill-list.csv"
ALIASES_JSON = DATA_DIR / "taxonomy" / "aliases.json"


def test_post_processor_drops_oov_and_company_bias_and_splits_tiers() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    processor = SkillPostProcessor(taxonomy)
    sample = JDRecord(
        jd_id="JD900",
        title="Backend Developer Intern",
        company="Orbit Logistics",
        description=(
            "We need someone who knows Node.js, REST APIs and Docker. "
            "Bonus if you have used PostgreSQL. Good communication matters in this team."
        ),
        model_tags=("Node", "API", "SAP", "Leadership", "PostgreSQL"),
    )

    result = processor.remediate_jd(sample)
    assert result.cleaned_tags == ("Node.js", "REST APIs", "PostgreSQL")
    assert result.required_tags == ("Node.js", "REST APIs")
    assert result.optional_tags == ("PostgreSQL",)
    assert result.dropped_oov == ("Leadership",)
    assert result.dropped_ungrounded == ("SAP",)
    assert result.normalized_aliases == {"Node": "Node.js", "API": "REST APIs"}


def test_remediation_benchmark_eliminates_all_hallucinations_and_recovers_aliases() -> None:
    taxonomy = SkillTaxonomy.from_files(SKILL_CSV, ALIASES_JSON)
    records = load_job_descriptions(RAW_JDS)
    truths = parse_all_ground_truths(records, taxonomy)

    comparison, remediated_rows = run_remediation_benchmark(records, truths, taxonomy)

    assert len(remediated_rows) == 50
    assert comparison.oov_dropped == 16
    assert comparison.company_priors_dropped == 12
    assert comparison.aliases_recovered == 18
    assert comparison.optional_separated == 20

    assert comparison.baseline_required_strict.right_count == 134
    assert comparison.fixed_flat_required_strict.right_count == 152
    assert comparison.fixed_flat_required_strict.total_predicted == 172
    assert comparison.fixed_flat_optional_tolerant.precision == 1.0
    assert comparison.fixed_tiered_required_strict.precision == 1.0
    assert (
        comparison.fixed_tiered_required_strict.recall > comparison.baseline_required_strict.recall
    )
