# AGENTS.md

Operating contract for agents working in this repository. Stay inside this
scope; report `BLOCKED` when an action exceeds it.

## Project

- **What:** Unofficial Python client for HowLongToBeat (HLTB) with sync and async APIs.
- **Non-goals:** official HLTB API coverage, GUI/CLI, bulk scraping service.
- **Layout:** `src/hltb/` (`client.py`, `models.py`, `exceptions.py`); `scripts/export_steam_library.py` is a consumer export tool, not library API. `pruebas.py` and `pruebas_req.py` are scratch probes.
- **Stack:** Python 3.12, uv, pydantic v2, rnet (TLS impersonation), selectolax, httpx/requests.
- **Status:** experimental. HLTB has no public API and its web contract changes without notice; verify the live flow before trusting the client. As of 2026-12 the client implements `GET /api/search/site/init?t=<ms>` → token, then `POST /api/search/site` with `x-auth-token` (refresh once on 403; 429 is rate limiting).

## Commands

| Purpose | Command |
|---|---|
| Install/sync | `uv sync` |
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` |
| Type check | `uv run pyrefly check src tests scripts` |
| Tests | `uv run pytest` |
| Coverage | `uv run coverage run -m pytest && uv run coverage report` |
| Export example | `uv run python scripts/export_steam_library.py --csv library.csv --out-csv hltb.csv --out-jsonl hltb.jsonl --detail` |

- Always go through `uv run`; do not call global `python`/`pip`.
- `tests/` uses mocked clients (no network); coverage gate is configured at 95% and currently passes at 100%.
- `pyrefly` has 3 intentional ignores for pydantic `@field_validator` stub issues; do not add new ignores without cause. Never claim a check passed without running it and showing the result.

## Data model notes

- `HowLongToBeatEntry` keeps flat headline fields (`main_story`, `main_extra`, `completionist`, `all_styles`, hours from `comp_*`) and optional nested blocks:
  - `playtime`: per-category `PlaytimeStat` (`hours` = `comp_*`, `submissions` = `comp_*_count`, plus `average_hours`/`median_hours`/`rushed_hours`/`leisure_hours` only from game pages).
  - `detail`: game-page metadata (`developer`, `publisher`, `genre`, `summary`, `steam_appid`, regional release dates, ESRB/PEGI/CERO ratings); `None` on search results.
  - `community`: community counts; `total` is raw `count_total` and is not the sum of status counts; `review_count` differs from `userReviews.review_count` and histogram buckets.
- Do not conflate `comp_*` (headline) with `average_hours`/`median_hours`; `rushed`/`leisure` mirror HLTB `_l`/`_h` labels, not statistical bounds.
- Keep derived/presentation fields (`display`, ranges, confidence labels) out of the models; flatten/format in consumer scripts. `raw_json` preserves the original payload.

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

1. Read `pyproject.toml`, `uv.lock`, and the affected code before editing.
2. Make the smallest correct change. For behavioral changes, write the failing test first, then implement, then refactor.
3. Run the relevant lint, type, and test commands; record exact commands and observed output.
4. Inspect the final diff. Commit and push only with explicit authorization.
5. Report in Spanish; keep code, identifiers, docs, and comments in English.
6. Final report: summary, changes, commands run + results, limitations/residual risks, next step.
