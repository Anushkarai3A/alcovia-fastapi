# Alcovia Tool Layer

FastAPI service exposing the eight assistant tools plus `GET /tools` and `POST /reset`.

## Run

```bash
pip install -r requirements.txt        # once
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Interactive docs at `/docs`, health check at `/health`.

## Test

```bash
python -m pytest -q                             # 285 tests, includes all 8 sample_calls contracts
python -m pytest -q --cov=app --cov-report=term-missing   # 99% line coverage
python -m ruff check app tests
```

Tests run against isolated copies of `data/` (via `ALCOVIA_DATA_DIR` / `ALCOVIA_ACTIONS_LOG`), so the real dataset is never modified. Suite layout, mutation-probe results, and the live 41-check end-to-end run (`scripts/e2e_alcovia.py`) are documented in [TESTING.md](TESTING.md).

## What we found in the data

- **"Now" is frozen** in `meta.json` (`2026-12-21T10:00:00+05:30`); the system clock is never used for comparisons or logs.
- **Duplicate session S057** (two identical records) → deduped by `session_id` so it counts once.
- **S006 is in the past but still `scheduled`** → not "upcoming"; only scheduled sessions from now on are.
- **S007 ends in `Z`** (`2026-12-21T06:00:00Z`) → compared as instants, so it *is* upcoming. A request datetime with no offset is refused with `needs_clarification` rather than guessed.
- **Slash dates (`17/12/2026`)** → read as DD/MM/YYYY (the only ordering consistent with every record) and returned as ISO.
- **Messy identifiers** (`st003`, `" aarav khanna"`) → case-insensitive, trimmed matching.
- **Duplicate FAQ questions** (F002/F017, F003/F018) → the newer `updated_at` ranks first.
- **Two internal FAQs** (F020, F021) → visible to coaches only.
- **ST015 has no roadmap** → `not_found`, never an empty guess.

## Decisions and assumptions

- **Uniform envelope.** Success and refusal are both HTTP 200 with `{ok, data}` / `{ok:false, error:{code, message}}`; only an unknown tool *name* is 404. Error codes: `forbidden` (bad caller or unreachable resource), `not_found` (unknown resource), `invalid_request` (bad arguments), `needs_clarification` (datetime without timezone).
- **Permissions before data.** Every call first proves `caller_id`+`role` match an account, then passes `require_access` for the target student/session. Unknown caller or wrong role → `forbidden`; known-but-unlinked resource → `forbidden`; unknown resource → `not_found`. Teens may act only for themselves.
- **Privacy by allowlist.** Serializers define exactly which fields leave the service — `internal_note`, `phone`, `parent_ids`, `logged_by`, `mentor_id` are never exposed; session `summary` is the family-visible note.
- **Actions are real and append-only.** Successful actions append to `actions_log.jsonl` (project root); refusals write nothing. Session edits go to `data/runtime/sessions.json`; pristine `data/*.json` stay byte-identical. `T-0001`/`FB-0001` ids derive from the log, so they restart after `POST /reset` (delete working copy + truncate log; idempotent).
- **FAQ policies are not tool rules.** The "12h notice / 3 reschedules a month" text lives in FAQs only; the tools don't re-enforce it.
- **`GET /tools` schemas are generated from the live Pydantic argument models**, so advertised contracts cannot drift from implemented validation.

## Layout

`api/routes → services (dispatcher, tool_impls, catalog) → repositories (dataset, json_store) → core (permissions, parsing, clock, config, errors)`. Permission rules exist only in `core/permissions.py`; response field filtering only in `services/serializers.py`.
