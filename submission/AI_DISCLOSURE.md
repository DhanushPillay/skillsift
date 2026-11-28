# Tool & AI Assistance Disclosure

Per the submission instructions (*"You may use any tool you like. If a tool wrote part of it, say which part and what you changed"*), this document records how automated tools were used in producing this work sample.

## What Was Generated With AI Assistance
The AI model used for this assistance was DeepSeek V4.1 Flash Free (model ID `deepseek-v4.1-flash-free`), running through the OpenCode coding agent.

- Initial scaffolding for the Python package layout (`pyproject.toml`, `src/skillsift/*`), unit test templates (`tests/*`), Excel styling boilerplate (`exporters.py`), and ReportLab PDF layout (`pdf_report.py`).
- Exploratory Python scripts used to inspect phrasing templates, alias frequency, and company-name correlations across the 50 synthetic job descriptions.

## What Was Independently Verified & Changed
1. **Evaluation Policy ("Sound Check"):** Defined and locked in the strict canonical taxonomy rule, alias classification, and required-only vs. optional-tolerant sensitivity framework based on downstream student-job matching risk.
2. **Mathematical & Edge-Case Corrections Fixed During Review:**
   - Fixed recall computation in `Optional-Tolerant` sensitivity mode (`evaluator.py`) so recall measures matched required skills over total required skills (`134/177 = 75.7%`), guaranteeing `recall + miss_rate == 1.0` instead of mixing optional hits into the required denominator.
   - Fixed requirement-tier classification (`remediation.py`) where role titles (`Customer Support Intern`, `Machine Learning Intern`) appeared in intro sentences without optional cues, ensuring all `20/50` flat-tagged nice-to-have skills were properly separated.
   - Added boundary-safe regex matching (`taxonomy.py`) so short or punctuated skills (`C++`, `R`, `SQL`, `Java`) do not collide with `"Delhi NCR"`, `"Rs 20,000"`, `"PostgreSQL"`, or `"JavaScript"`.
3. **Label & Summary Verification:** Cross-checked all `200` model tags (`134 + 20 + 18 + 16 + 12 = 200`), `177` required skills, `50` nice-to-have skills, `jd_id` examples, and strict 1-page PDF pagination via deterministic pytest invariants.
4. **Anonymization:** Removed auto-generated local git author metadata from `pyproject.toml`, cleared creator metadata on generated XLSX/PDF artifacts, and added automated anonymity checks (`tests/test_anonymity.py`).
5. **Final Review Corrections (AI-assisted, manually verified):** Fixed `nice_to_have_omitted` in `labels.csv`; made `Research` no longer ground inside `User Research`; classified duplicate tags separately from hallucinations; derived all failure-pattern and PDF header counts from the report instead of constants; aligned `labels.xlsx` columns with `labels.csv`; and corrected two README table values. All audited counts were re-derived and remained unchanged (`134/200`, `43` misses, `22` tests passing).
6. **Project Name (AI-assisted, manually verified):** Renamed the project to **SkillSift** across the Python package, CLI command, lockfile, documentation, and PDF/XLSX titles. All artifacts were regenerated and every audited count remained unchanged.
7. **Documentation Rewrite (AI-assisted, manually verified):** Replaced the dated plan and design spec with `docs/SOLUTION.md`, a step-by-step account of the check, measurements, failure groups, fix, and reproduction steps. Rewrote `README.md` as a short index pointing to that document. No audit numbers changed.
8. **Final Documentation and Layout Corrections (AI-assisted, manually verified):** Corrected two factual statements in `docs/SOLUTION.md` (five alternatives, and 66 wrong tags), added the synthetic-format limitation, kept `docs/SOLUTION.md` in the repository, and replaced the dashboard-style PDF with a plain one-page report. All audited counts were checked again and remained unchanged.
