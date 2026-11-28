"""Dataset loader and deterministic ground-truth JD skill extractor."""

import csv
import re
from pathlib import Path

from skillsift.models import JDRecord, ParsedGroundTruth
from skillsift.taxonomy import SkillTaxonomy

_CLAUSE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("required", re.compile(r"^We need someone who knows (.+)\.$")),
    ("required", re.compile(r"^You will use (.+) every day\.$")),
    ("required", re.compile(r"^You must be comfortable with (.+)\.$")),
    ("required", re.compile(r"^Required:\s*(.+)\.$")),
    ("optional", re.compile(r"^Bonus if you have used (.+)\.$")),
    ("optional", re.compile(r"^Nice to have:\s*(.+)\.$")),
    ("optional", re.compile(r"^(.+) is a plus, not a must\.$")),
)


def _split_skill_clause(clause: str) -> list[str]:
    parts = re.split(r",\s*|\s+and\s+", clause.strip().rstrip("."))
    return [part.strip() for part in parts if part.strip()]


def load_job_descriptions(csv_path: Path) -> list[JDRecord]:
    """Read job descriptions and raw model tags from CSV with uniqueness validation."""
    records: list[JDRecord] = []
    seen_ids: set[str] = set()

    with csv_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            jd_id = row["jd_id"].strip()
            if jd_id in seen_ids:
                msg = f"Duplicate jd_id encountered: {jd_id}"
                raise ValueError(msg)
            seen_ids.add(jd_id)
            tags = tuple(t.strip() for t in row.get("model_tags", "").split(";") if t.strip())
            records.append(
                JDRecord(
                    jd_id=jd_id,
                    title=row["title"].strip(),
                    company=row["company"].strip(),
                    description=row["description"].strip(),
                    model_tags=tags,
                )
            )

    if not records:
        msg = f"No job descriptions found in {csv_path}"
        raise ValueError(msg)
    return records


def parse_ground_truth(record: JDRecord, taxonomy: SkillTaxonomy) -> ParsedGroundTruth:
    """Extract required and nice-to-have canonical skills from a JD description."""
    buckets: dict[str, list[str]] = {"required": [], "optional": []}
    for sentence in re.split(r"(?<=[.!?])\s+", record.description.strip()):
        cleaned = sentence.strip()
        for tier, pattern in _CLAUSE_PATTERNS:
            if match := pattern.match(cleaned):
                buckets[tier].extend(_split_skill_clause(match.group(1)))
                break

    if not buckets["required"]:
        msg = f"No required skills clause found in {record.jd_id}"
        raise ValueError(msg)

    duplicates = [
        f"{tier}:{skill}"
        for tier, skills in buckets.items()
        for skill in sorted(set(skills))
        if skills.count(skill) > 1
    ]
    if duplicates:
        msg = f"Duplicate skills inside a tier in {record.jd_id}: {duplicates}"
        raise ValueError(msg)

    unknown = [
        s for s in (*buckets["required"], *buckets["optional"]) if not taxonomy.is_canonical(s)
    ]
    if unknown:
        msg = f"Unrecognized ground-truth skills in {record.jd_id}: {unknown}"
        raise ValueError(msg)

    req_tuple = tuple(dict.fromkeys(buckets["required"]))
    opt_tuple = tuple(dict.fromkeys(buckets["optional"]))
    overlap = set(req_tuple) & set(opt_tuple)
    if overlap:
        msg = f"Skill listed as both required and optional in {record.jd_id}: {sorted(overlap)}"
        raise ValueError(msg)

    return ParsedGroundTruth(
        jd_id=record.jd_id,
        required_skills=req_tuple,
        nice_to_have_skills=opt_tuple,
    )


def parse_all_ground_truths(
    records: list[JDRecord],
    taxonomy: SkillTaxonomy,
) -> list[ParsedGroundTruth]:
    """Parse ground-truth skill tiers for every job description in order."""
    return [parse_ground_truth(record, taxonomy) for record in records]
