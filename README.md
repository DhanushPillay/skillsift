# SkillSift

SkillSift scores the model tags in `job-descriptions-tagged.csv` against the canonical skills in `skill-list.csv`. It labels right, wrong, and missing tags, groups the errors into three patterns, and measures one fix. The method, numbers, examples, and verification are written out in [docs/SOLUTION.md](docs/SOLUTION.md).

## Repository layout

- `data/raw/` holds the two input CSV files. We left them unchanged.
- `data/taxonomy/aliases.json` holds the eight surface variants we found in the tags.
- `src/skillsift/` holds the parser, evaluator, diagnostics, remediation gate, exporters, and CLI.
- `tests/` holds 20 tests, including the anonymity and single-page PDF checks.
- `submission/` holds the generated labels, workbook, write-up, JSON report, and tool disclosure.
- The repository itself is the submission. No separate archive is needed.

## Run the audit

```bash
uv sync --all-groups          # install runtime, lint, type, and test dependencies
uv run ruff format --check .  # check formatting
uv run ruff check .           # lint with the ALL rule set
uv run ty check src/          # type check
uv run pytest                 # 20 tests, coverage gate at 90%
uv run skillsift run          # regenerate labels, workbook, JSON, and PDF
uv run skillsift verify-pdf   # confirm the write-up is exactly one page
```

## Results at a glance

Under the primary required-strict check, 134 of 200 tags are right, 43 required skills are missing, and 7 of 50 JDs have no errors. After the closed-vocabulary gate, precision on required tags reaches 152/152. The 25 skills the model never emitted are still missing, so recall stays at 85.9%. The full metric table and the reason for each number are in [docs/SOLUTION.md](docs/SOLUTION.md).

## Deliverables

- `submission/labels.csv`: per-JD right, wrong, missing, sub-reasons, and remediated tags.
- `submission/labels.xlsx`: the same labels plus summary, failure-pattern, and remediation sheets.
- `submission/writeup.pdf`: the one-page write-up required by the task.
- `submission/audit_summary.json`: the machine-readable report behind every number.
- `submission/AI_DISCLOSURE.md`: what AI tools wrote and what we changed by hand.

The GitHub repository is the submission. Every deliverable above is committed at the repository root, so no archive is required.
