"""Typed Pydantic domain schemas for the skill tagging audit pipeline."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class ScoringMode(StrEnum):
    """Supported evaluation policy modes for skill tag scoring."""

    REQUIRED_STRICT = "required_strict"
    REQUIRED_NORMALIZED = "required_normalized"
    OPTIONAL_TOLERANT_STRICT = "optional_tolerant_strict"
    OPTIONAL_TOLERANT_NORMALIZED = "optional_tolerant_normalized"
    ALL_STATED_STRICT = "all_stated_strict"
    ALL_STATED_NORMALIZED = "all_stated_normalized"


class WrongTagReason(StrEnum):
    """Disjoint failure categories for incorrect predicted tags."""

    OOV_SOFT_SKILL = "oov_soft_skill"
    NON_CANONICAL_ALIAS = "non_canonical_alias"
    COMPANY_PRIOR_HALLUCINATION = "company_prior_hallucination"
    OPTIONAL_AS_FLAT_TAG = "optional_as_flat_tag"
    DUPLICATE_TAG = "duplicate_tag"
    OTHER_UNGROUNDED = "other_ungrounded"


class JDRecord(_FrozenModel):
    """Raw job description record loaded from the dataset."""

    jd_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    company: str = Field(min_length=1)
    description: str = Field(min_length=1)
    model_tags: tuple[str, ...]


class ParsedGroundTruth(_FrozenModel):
    """Extracted ground-truth required and nice-to-have skills for one JD."""

    jd_id: str
    required_skills: tuple[str, ...]
    nice_to_have_skills: tuple[str, ...]


class WrongTagDetail(_FrozenModel):
    """Structured explanation for an individual wrong predicted tag."""

    tag: str
    reason: WrongTagReason
    canonical_target: str | None = None


class JDAuditRow(_FrozenModel):
    """Per-JD labeled evaluation output under the primary rubric."""

    jd_id: str
    title: str
    company: str
    required_skills: tuple[str, ...]
    nice_to_have_skills: tuple[str, ...]
    model_tags: tuple[str, ...]
    right_tags: tuple[str, ...]
    wrong_tags: tuple[str, ...]
    wrong_details: tuple[WrongTagDetail, ...]
    missing_required: tuple[str, ...]
    missing_optional: tuple[str, ...]
    tagged_optional: tuple[str, ...]


class ModeMetrics(_FrozenModel):
    """Aggregate precision, recall, miss rate, and counts for a scoring mode."""

    mode: ScoringMode
    total_jds: int
    total_predicted: int
    total_expected_for_recall: int
    right_count: int
    wrong_count: int
    missing_count: int
    precision: float
    recall: float
    miss_rate: float
    f1: float
    perfect_jd_count: int


class FailurePatternExample(_FrozenModel):
    """Concrete job description example illustrating a failure pattern."""

    jd_id: str
    title: str
    company: str
    evidence: str


class FailurePatternReport(_FrozenModel):
    """Grouped failure pattern report with counts, affected JDs, and examples."""

    pattern_id: str
    title: str
    count: int
    affected_jd_count: int
    affected_jd_ids: tuple[str, ...]
    mechanism: str
    examples: tuple[FailurePatternExample, ...]


class RemediatedJDResult(_FrozenModel):
    """Per-JD output after running the production post-processing gate."""

    jd_id: str
    raw_tags: tuple[str, ...]
    cleaned_tags: tuple[str, ...]
    required_tags: tuple[str, ...]
    optional_tags: tuple[str, ...]
    dropped_oov: tuple[str, ...]
    dropped_ungrounded: tuple[str, ...]
    normalized_aliases: dict[str, str]


class BeforeAfterComparison(_FrozenModel):
    """Measured evaluation metrics before and after applying the remediation gate."""

    baseline_required_strict: ModeMetrics
    baseline_optional_tolerant: ModeMetrics
    fixed_flat_required_strict: ModeMetrics
    fixed_flat_optional_tolerant: ModeMetrics
    fixed_tiered_required_strict: ModeMetrics
    oov_dropped: int
    company_priors_dropped: int
    aliases_recovered: int
    optional_separated: int


class AuditBundleReport(_FrozenModel):
    """Complete reproducible audit report spanning evaluation, failures, and fix."""

    taxonomy_size: int
    alias_count: int
    total_jds: int
    primary_metrics: ModeMetrics
    sensitivity_metrics: tuple[ModeMetrics, ...]
    wrong_breakdown: dict[str, int]
    rows: tuple[JDAuditRow, ...]
    failure_patterns: tuple[FailurePatternReport, ...]
    remediation: BeforeAfterComparison
    remediated_rows: tuple[RemediatedJDResult, ...]
