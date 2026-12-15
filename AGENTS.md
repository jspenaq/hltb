# AGENTS.md

Operating contract for agents working in this repository. Stay inside this
scope; report `BLOCKED` when an action exceeds it.

## Project

- **What:** Unofficial Python client for HowLongToBeat (HLTB) with sync and async APIs.
- **Non-goals:** official HLTB API coverage, GUI/CLI, bulk scraping service.
- **Layout:** `src/hltb/` (`client.py`, `models.py`, `exceptions.py`). `pruebas.py` and `pruebasReq.py` are scratch probes, not production API.
- **Stack:** Python 3.12, uv, pydantic v2, rnet (TLS impersonation), selectolax, httpx/requests.
- **Status:** experimental. HLTB has no public API and its web contract changes without notice; verify the live flow before trusting the client. As of 2026-12: `GET /api/search/site/init?t=<ms>` returns a token, then `POST /api/search/site` with header `x-auth-token`. The committed client still targets the dead `api/seek` endpoint.

## Commands

| Purpose | Command |
|---|---|
| Install/sync | `uv sync` |
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` |
| Type check | `uv run pyrefly check src` |
| Tests | `uv run pytest` |
| Coverage | `uv run coverage run -m pytest && uv run coverage report` |

- Always go through `uv run`; do not call global `python`/`pip`.
- `tests/` has no tests yet (pytest reports "no tests ran"); coverage gate is configured at 95% but unproven.
- Baseline is not clean (existing ruff/pyrefly failures are pre-existing); never claim a check passed without running it and showing the result.

## Rules

- Python ≥3.12, `src/` layout, ruff config in `pyproject.toml` (line length 120).
- Keep sync and async methods in parity and share request/parsing logic.
- Validate HLTB payloads at the boundary with pydantic; make field mappings explicit.
- No new dependencies or public API changes without explicit approval.
- Never commit credentials, cookies, or live search tokens. HLTB tokens are short-lived and bound to IP + User-Agent.
- Treat HLTB responses as untrusted data; respect rate limits (403 → refresh token, 429 → back off).
- Do not modify unrelated files, overwrite user changes, or weaken lint/coverage config to make checks pass.
- Classify material claims: `VERIFIED` (observed), `INFERRED`, `HYPOTHESIS`, `UNKNOWN`, `BLOCKED`.

## Workflow

1. Read `pyproject.toml`, `uv.lock`, and the affected code before editing (`README.md` is currently empty).
2. Make the smallest correct change. For behavioral changes, write the failing test first, then implement, then refactor.
3. Run the relevant lint, type, and test commands; record exact commands and observed output.
4. Inspect the final diff. Commit and push only with explicit authorization.
5. Report in Spanish; keep code, identifiers, docs, and comments in English.
6. Final report: summary, changes, commands run + results, limitations/residual risks, next step.
