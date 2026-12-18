# Testing

## Commands

```bash
python -m pytest -q                                    # full suite (285 tests)
python -m pytest -q tests/unit                         # pure unit + repository layer (168)
python -m pytest -q tests/integration                  # HTTP contract tests via TestClient (89)
python -m pytest -q tests/service                      # direct tool-function tests (28)
python -m pytest -q --cov=app --cov-report=term-missing # line coverage (99%)
python -m ruff check app tests                         # lint (clean)
```

The suite is deterministic: no network, no sleeping, no shared state. Any test may be run alone or in any order.

## Isolation model

- Every test gets a fresh copy of `data/` in a temp directory; `conftest.py` points
  `ALCOVIA_DATA_DIR` / `ALCOVIA_ACTIONS_LOG` at it and restores the real paths afterwards.
  The pristine `data/*.json` files are never read for mutation and never modified.
- The FastAPI `client` fixture is function-scoped, so no state leaks between tests.
- Service-level tests (`tests/service/`) call the tool functions directly with a
  constructed `CallerContext` — no HTTP layer, no Pydantic request parsing.
- Unit tests monkeypatch at the module attribute level (`app.repositories.dataset`),
  which is safe because the application has no caches: every call re-reads from disk.

## Suite layout

| File | Layer | Covers |
|---|---|---|
| `unit/test_permissions.py` | unit | role matrix, casefold matching, error-message hygiene (34) |
| `unit/test_dataset.py` | repository | dedupe, shape validation, lookups, reset semantics (20) |
| `unit/test_json_store.py` | repository | atomic write, append, truncate, malformed/missing files (13) |
| `unit/test_serializers.py` | unit | field allowlists (8) |
| `unit/test_clock.py` | unit | frozen now, malformed/naive meta (7) |
| `unit/test_dispatcher.py` | unit | unknown tool, handler wiring (3) |
| `unit/test_parsing.py` | unit | date/datetime parsing, tokens, DataError paths (28) |
| `unit/test_tool_args.py` | unit | all eight Pydantic arg models, aliases, extras (30) |
| `unit/test_envelope.py` | unit | envelope shape, error payload, validation messages (13) |
| `unit/test_dispatch_flow.py` | unit | dispatch order: unknown → auth → args → handler (6) |
| `unit/test_write_failures.py` | repository | failure injection: replace/unlink/append/truncate/read (6) |
| `integration/test_read_tools.py` | API | five read tools, scopes, boundaries, refusals (46) |
| `integration/test_action_tools.py` | API | three action tools, persistence, log rules (28) |
| `integration/test_system_endpoints.py` | API | `GET /tools`, `GET /health`, `POST /reset` (10) |
| `integration/test_error_paths.py` | API | 500 generic body, malformed JSON, broken working copy (5) |
| `service/test_tool_services.py` | service | direct `fn(ctx, args)` boundary/order/persistence tests (28) |

Numbers in parentheses are collected test counts (parametrized tests count once each);
they sum to 285.

## Coverage

`--cov=app` reports **99% line coverage** (601 statements, 1 missed).

The single missed line is `main.py:51` — the `logger.error` branch for `AppError`
with `http_status >= 500`. The application only raises `AppError` with 200 or 404,
so this defensive branch is unreachable by design; it is documented rather than
tested.

Every other module in `app/` is at 100%, including `permissions`, `parsing`,
`read_tools`, `action_tools`, `tool_dispatcher`, `dataset`, `json_store`, and both
route files.

## Mutation probes

Five deliberate mutations were applied one at a time, the suite run, and the
mutation reverted. Each was detected:

| Mutation | Detected by |
|---|---|
| `require_access` permission check disabled | 16 failures |
| `list_sessions` upcoming ignores `status` | 2 failures |
| `reschedule_session` status check bypassed | 4 failures |
| `reschedule_session` persistence removed | 6 failures |
| `list_students` scope filter removed | 8 failures |

All five were reverted; the final suite is green with no mutation in the code.

## Live end-to-end

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000   # in one shell
python scripts/e2e_alcovia.py                        # in another
```

41 rubric-representative checks against a real server (scopes, privacy fields,
time boundaries, dedupe, error codes, action log, reset). Exits non-zero on any
failure. The script ends with `POST /reset` and then removes the empty
`actions_log.jsonl` and `data/runtime/` it may have created, so the repository is
left exactly as found.
