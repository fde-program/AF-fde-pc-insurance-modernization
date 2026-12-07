# Project agent memory

This file is the project's committed home for project-intrinsic agent knowledge: build, test, release, architecture, and sharp-edge notes that should travel with the code.

- Keep execution local: `uv sync --locked --group dev`, `uv run python -m scripts.reset_db`, then `uv run python run.py` on `127.0.0.1:8765`.
- Validate with `uv run ruff check .`, `uv run ruff format --check .`, and `uv run pytest`.
- Treat `app/domain.py` and `docs/roles-and-security.md` as the authority for role and human-decision boundaries; UI visibility never replaces server checks.
- Seed state is fictional and deterministic. Do not add production credentials, external model calls, outbound messaging, or insurance records.
- Modernization work belongs behind `app/modernization/contracts.py`; preserve the honest limits in `docs/architecture.md` until the owning change request in `training/change_requests.json` is implemented.
- Refresh `.ua/knowledge-graph.json`, `docs/UA_ONBOARDING.md`, and `.archify/` artifacts when architecture-relevant files change.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
