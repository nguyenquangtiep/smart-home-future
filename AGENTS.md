# Repository Guidelines

## Autonomous Project Workflow (current authority)

The Director's current operating model supersedes historical routine approval gates in design documents, plans and reports. Preserve historical D1-D7 approvals as evidence, but do not require another approval form for routine design, implementation, milestones or documentation within an authorized work package. Passing CI is technical evidence, never fabricated human approval. Runtime policy confirmations and physical reliability profile approval remain mandatory.

Work proportionately: inspect requirements, scope ownership, analyze/design, record rationale and trade-offs, implement authorized work, review, test, fix, update technical documents and relevant centralized reports, commit/push, then continue dependencies within scope. Small fixes do not require all departments or full executive reports. Escalate material objective/scope changes, architecture outside agreed direction, costs, missing credentials/access, destructive/data-loss operations, unsafe physical actions, serious unresolved security risks and irreconcilable requirements. Respect branch protections and required checks; never bypass them.

Documentation owners: docs/01_project_management (scope/roadmap/handoffs); 02_product_and_ba (requirements/traceability); 03_architecture (architecture/ADR/LLD); 04_ui_ux_and_frontend (UI/assets/3D); 05_backend (API/DB); 06_ai_engineering (agent/automation/eval); 07_iot_engineering (gateway/profiles/hardware); 08_quality_assurance (test/acceptance evidence); 09_security_and_governance (security/data/AI governance); 10_devops (deployment/operations). Preserve src package boundaries. No empty frontend implementation.

Use docs/README.md for navigation and reports/PROJECT_STATUS.md for current status. Keep one authoritative ADR/LLD/acceptance record; reports link evidence instead of duplicating decisions. reports/PROJECT_SUMMARY.md, SYSTEM_WALKTHROUGH.md, DECISION_REGISTER.md and LEARNING_GUIDE.md must evolve with meaningful work. Sprint SUMMARY, DEPARTMENT_REPORTS, IMPLEMENTATION_REPORT and QUALITY_REPORT explain why/how/data flow/files/tests/results/limits/next action. Record baseline and date; never call manually maintained reports live monitoring or invent historical/customer/hardware evidence. Handoffs identify owning role, contract, dependencies, test evidence and unresolved limits. QA verifies real results; Security/DevOps participate when relevant; PM updates reports. The Director retains product authority and genuine escalation decisions, without repetitive routine approval gates.

Historical document paths are mapped in docs/01_project_management/MIGRATION_MANIFEST.json. Validation must discover README.md, AGENTS.md, all docs/ and reports/ Markdown and relocated SVGs. Preserve historical commit-specific links. Do not weaken tests to hide broken navigation.

## Project Structure

Python package in `src/smarthome/` (Python 3.12, FastAPI, LangGraph):

- `domain/`: home, rooms, devices, capabilities, observed state. Imports nothing else from `smarthome`.
- `gateway/`: `DeviceGateway` contract and adapters (`simulator.py`; Home Assistant planned).
- `control/`: policy engine, execution engine (`ControlService`), audit log. The only path that changes a device.
- `agent/`: LangGraph agent (currently a sample). Must never call a gateway directly.
- `api/`: FastAPI app (`main.py`), routes, dev identity. `demo_home.py`: simulated pilot home for dev/tests.
- Tests in `tests/unit`, `tests/integration`, `tests/eval`; eval data in `eval/`; docs in `docs/` (start at `docs/03_architecture/ARCHITECTURE.md`, `docs/01_project_management/ROADMAP.md`).

## Build, Test, and Development

From the repository root: `python -m pip install -e ".[dev]"`, then `python -m pytest`, `ruff check .`, `ruff format --check .`, `python eval/scripts/run_eval.py`. Run locally with `uvicorn smarthome.api.main:app --reload`. Environment variables use the `SMARTHOME_` prefix; see `.env.example` (set `SMARTHOME_DEV_IDENTITY_ENABLED=true` to use the control API locally).

## Coding Style and Naming

Follow the chosen language's conventions and the project's formatter and linter once configured. Keep indentation consistent within each file. Use names that describe what a file, function, or test does, and follow the naming patterns already established in the module you are editing. Document any project-specific conventions when they are introduced.

## Testing

pytest, files `tests/**/test_*.py`; async code is tested with `asyncio.run` (no plugin). Tests use the simulator only, never real devices. For behavior changes, run the relevant tests and cover the changed behavior with a focused regression test when existing coverage would miss it. Document any manual checks needed to verify changes that the automated suite does not cover.

## Commits and Pull Requests

Use a short, imperative commit subject that describes the change. In pull requests, summarize what changed and why, list the checks you ran, and link related issues when available. Include screenshots for visible UI changes and mention any setup steps reviewers need.

## Permanent Project Language and Documentation Policy

This is the authoritative language policy for the entire project and all future sprints. Preserve the other repository instructions. Any future `CLAUDE.md` or other AI instruction file must reference this section instead of maintaining a separate language policy.

- Use English for AI development prompts and technical instructions, source code, identifiers, API paths and schema fields, configuration keys and environment variables, comments and docstrings, test names, branch names, commit messages, machine-readable statuses and error codes.
- Write all new or updated human-facing project documentation in natural Vietnamese with proper diacritics. This includes README, requirements and business rules, architecture, HLD/LLD, ADRs, reviews, security/risk and Data/AI Governance documents, roadmaps, progress and implementation logs, acceptance and testing explanations, installation/deployment/user guides, PR titles and descriptions, and final human-facing reports.
- Preserve established English technical terms when necessary and explain them in Vietnamese at first use. Never translate code identifiers, API paths, protocol fields, filenames or machine-readable values.
- Begin substantial documents with an executive summary. For each major technical topic explain what it is, why it is needed, how it works, its place in the system, the problem it solves, remaining risks/limits, testing, and the next action. Use practical smart-home examples, comparison tables and Mermaid diagrams for architecture, workflows, sequences, dependencies and state machines. Explain abbreviations and keep terminology consistent. Follow `docs/04_ui_ux_and_frontend/VISUAL_DESIGN_STANDARD.md` as well.
- Avoid unexplained abbreviations, unnecessary English prose, unnatural literal translations, academic padding, unsupported claims and duplicated sources of truth. Never claim implementation, verification or acceptance without actual evidence. Distinguish designed, implemented, tested, accepted and unverified work.
- Preserve historical records. Do not rewrite unrelated historical documentation solely to change its language. New and changed human-facing passages must follow this policy; unchanged historical passages may remain.
- Automated tests use simulators or isolated protocol/development fixtures, never hazardous physical devices. Explicit physical validation is a separate, supervised activity with an approved safety procedure where required.
