"""Canonical skill taxonomy, alias registry, and boundary-safe text matching."""

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

SOFT_SKILL_OOV: frozenset[str] = frozenset(
    {"Communication", "Leadership", "Problem Solving", "Teamwork", "Time Management"}
)


def _compile_skill_pattern(term: str) -> re.Pattern[str]:
    """Compile a case-sensitive boundary-safe regex for a canonical skill."""
    return re.compile(rf"(?<![A-Za-z0-9_+]){re.escape(term)}(?![A-Za-z0-9_+])")


@dataclass(frozen=True)
class SkillTaxonomy:
    """Immutable canonical skill list paired with a validated alias dictionary."""

    ordered_skills: tuple[str, ...]
    skills: frozenset[str]
    aliases: dict[str, str]
    _patterns: dict[str, re.Pattern[str]] = field(repr=False, compare=False)

    @classmethod
    def from_files(cls, skill_csv: Path, aliases_json: Path) -> "SkillTaxonomy":
        """Load and cross-validate the canonical skill list and alias registry."""
        with skill_csv.open(encoding="utf-8", newline="") as handle:
            ordered = tuple(
                r["skill"].strip() for r in csv.DictReader(handle) if r.get("skill", "").strip()
            )
        if not ordered:
            msg = f"Skill taxonomy CSV is empty: {skill_csv}"
            raise ValueError(msg)

        skill_set = frozenset(ordered)
        if len(skill_set) != len(ordered):
            msg = f"Duplicate skills found in taxonomy CSV: {skill_csv}"
            raise ValueError(msg)

        raw_aliases = json.loads(aliases_json.read_text(encoding="utf-8")).get("aliases", {})
        if not isinstance(raw_aliases, dict):
            msg = f"Expected dict under 'aliases' in {aliases_json}"
            raise TypeError(msg)

        aliases = {str(k).strip(): str(v).strip() for k, v in raw_aliases.items()}
        unknown = [target for target in aliases.values() if target not in skill_set]
        if unknown:
            msg = f"Alias registry targets unknown canonical skill(s): {unknown}"
            raise ValueError(msg)

        return cls(
            ordered_skills=ordered,
            skills=skill_set,
            aliases=aliases,
            _patterns={skill: _compile_skill_pattern(skill) for skill in ordered},
        )

    def is_canonical(self, tag: str) -> bool:
        """Return True iff the tag matches a canonical taxonomy entry verbatim."""
        return tag in self.skills

    def normalize(self, tag: str) -> tuple[str, bool]:
        """Map an exact skill or registered alias to `(resolved_tag, was_aliased)`."""
        if tag in self.skills:
            return tag, False
        if tag in self.aliases:
            return self.aliases[tag], True
        return tag, False

    def _grounded_spans(self, text: str) -> list[tuple[int, int, str]]:
        """Return non-overlapping canonical matches, preferring the longest at each position."""
        matches = [
            (match.start(), match.end(), skill)
            for skill, pattern in self._patterns.items()
            for match in pattern.finditer(text)
        ]
        matches.sort(key=lambda span: (-(span[1] - span[0]), span[0]))
        accepted: list[tuple[int, int, str]] = []
        for start, end, skill in matches:
            if any(
                start < other_end and other_start < end for other_start, other_end, _ in accepted
            ):
                continue
            accepted.append((start, end, skill))
        return accepted

    def is_grounded_in_text(self, canonical_skill: str, text: str) -> bool:
        """Return True if a canonical skill is a non-overlapping verbatim match in `text`."""
        return any(skill == canonical_skill for _, _, skill in self._grounded_spans(text))

    def find_grounded_skills_in_text(self, text: str) -> set[str]:
        """Extract all canonical skills grounded verbatim in `text`."""
        return {skill for _, _, skill in self._grounded_spans(text)}
