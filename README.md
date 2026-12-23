# Mini Gauntlet — Staging Sample Application (`rc-2.4.0`)

This is the local System Under Test (SUT) for the QA Engineer Selection Assignment. It runs a Python FastAPI service with SQLite persistence and a React + TypeScript dashboard.

## Quick start (Docker)

Requirements: Docker Engine / Docker Desktop with Compose and free ports `3000` and `8000`.

```bash
docker compose up -d --build --wait
```

- Dashboard: `http://localhost:3000`
- REST API & OpenAPI Docs: `http://localhost:8000` (`http://localhost:8000/docs`)
- Stop: `docker compose down`
- Reset database and uploads: `docker compose down -v && docker compose up -d --build --wait`

If ports `3000` or `8000` are busy on your machine, override them:

```bash
MG_WEB_PORT=3001 MG_API_PORT=8001 docker compose up -d --build --wait
```

## Running locally without Docker

Backend:

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
MG_DATA_DIR=../data MG_DB_PATH=/tmp/mg_scans.db MG_UPLOAD_DIR=/tmp/mg_uploads uvicorn app.main:app --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

## Staging Organisations & Test Credentials

All accounts, keys, and TOTP secrets below are local staging test values only.

| Organisation | Role | API Key (`X-API-Key`) | Email & Password | TOTP Secret (Base32) | Snapshot File |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Org Acme (`org_acme`) | `admin` | `acme-admin-key-01` | `alice@acme.example` / `AcmeAdmin!2026` | `JBSWY3DPEHPK3PXP` | `data/acme_inventory.json` |
| Org Acme (`org_acme`) | `viewer` | `acme-viewer-key-01` | `bob@acme.example` / `AcmeViewer!2026` | `JBSWY3DPEHPK3PXQ` | `data/acme_inventory.json` |
| Org Globex (`org_globex`) | `admin` | `globex-admin-key-01` | `carol@globex.example` / `GlobexAdmin!2026` | `JBSWY3DPEHPK3PXR` | `data/globex_inventory.json` |
| Org Globex (`org_globex`) | `viewer` | `globex-viewer-key-01` | `dan@globex.example` / `GlobexViewer!2026` | `JBSWY3DPEHPK3PXS` | `data/globex_inventory.json` |

## Snapshot & Collector Notes

- `data/acme_inventory.json` and `data/globex_inventory.json` are mounted read-only into the API container (`/app/data`). Do not modify the shipped snapshots when evaluating expected results.
- `backend/app/aws_collector.py` provides `collect_aws_account(...)`, an adapter that translates `boto3` S3, EC2, and IAM responses into the Mini Gauntlet snapshot schema so you can run mocked AWS tests with `moto`.

---

# QA Submission — Automated Test Suite

Black-box QA suite for Mini Gauntlet. `backend/`, `frontend/`, and `data/` are left
**unmodified**; only scanner/collector unit tests import `app.checks` / `app.aws_collector`,
as the assignment permits. Spec-correct assertions that fail on a confirmed defect are pinned
with `@pytest.mark.xfail(strict=True, reason="BUG-XX")` (pytest) or `test.fail()` (Playwright),
so CI stays green while each defect stays documented and will re-break the build once fixed.

- **Test plan:** [`TEST_PLAN.md`](TEST_PLAN.md)
- **Defects (15 found):** [`BUG_REPORTS.md`](BUG_REPORTS.md)
- **Go/No-Go:** [`RELEASE_RECOMMENDATION.md`](RELEASE_RECOMMENDATION.md) → **NO-GO**

## Layout
```
tests/
  scanner/   pytest + moto  — check engine & scoring (spec A/B)       [may import app.*]
  api/       pytest + httpx — HTTP contract, incl. direct SQLite       [black-box]
  e2e/       Playwright + @axe-core/playwright — dashboard (spec D)     [black-box]
pytest.ini · ruff.toml · requirements-test.txt · docker-compose.sqltests.yml (opt-in DB mount)
.github/workflows/ci.yml
```

## Setup & commands for each suite

```bash
# 0. Start the SUT (required for API + E2E)
docker compose up -d --build --wait

# 1. Python test deps (into a venv)
python -m venv .venv && . .venv/Scripts/activate   # Windows; use .venv/bin/activate on macOS/Linux
pip install -r requirements-test.txt

# 2. Scanner unit + moto tests (no server needed)
pytest tests/scanner

# 3. API / security / SQL tests (black-box; server must be up)
pytest tests/api                     # SQL tests auto-skip unless DB_PATH is set

# 3b. Direct-SQLite tests (cross-platform) — opt-in DB bind mount:
mkdir -p .tmp/mg && chmod 777 .tmp/mg   # API runs as uid 999; bind mount shadows the image chown
docker compose -f docker-compose.yml -f docker-compose.sqltests.yml up -d --build --wait
DB_PATH="$(pwd)/.tmp/mg/scans.db" pytest tests/api -m sql

# 4. E2E + accessibility (Playwright + axe)
cd tests/e2e
npm ci && npx playwright install chromium
npx playwright test                  # HTML report: npx playwright show-report

# 5. Lint / typecheck (what CI runs)
ruff check tests/
cd frontend && npm ci && npm run typecheck
cd tests/e2e && npm run lint && npm run typecheck
```

## Environment overrides

Endpoints (default to localhost): `API_BASE_URL`, `WEB_BASE_URL`, `DB_PATH`.

Credentials are read from the environment by both the pytest and Playwright suites, one
variable per field, so no credential is baked into a test in a form you cannot override:

```
MG_<ACCOUNT>_API_KEY   MG_<ACCOUNT>_EMAIL     MG_<ACCOUNT>_PASSWORD
MG_<ACCOUNT>_ORG_ID    MG_<ACCOUNT>_ORG_NAME  MG_<ACCOUNT>_TOTP_SECRET
```

`<ACCOUNT>` is `ACME_ADMIN`, `ACME_VIEWER`, `GLOBEX_ADMIN` or `GLOBEX_VIEWER`. Each defaults to
the published local staging value in the table above, so the suite runs with no configuration;
set any variable to point the suite at a different deployment without editing a test. (`role` is
not env-driven: it names which fixture is which, and is test structure rather than a credential.)

## Assumptions
- The staging credentials and snapshots shipped in this repo are the system under test; expected
  scan results are derived from `data/*_inventory.json` and the written spec, never from the
  current (buggy) runtime output.
- The spec is the source of truth. Where the build contradicts the spec, the spec wins and the
  deviation is filed as a bug (not accommodated by a weakened test).
- `tests/api/test_sql.py` never attaches a reader to the SUT's live WAL database: its `read_db()`
  fixture copies `scans.db` + `-wal` to a temp dir and queries the copy. Attaching directly used to
  crash the SUT worker on **Windows** Docker Desktop (`disk I/O error`, mmap of the `-shm` file);
  copying is plain file I/O, so the three tests now pass in one process on Linux, macOS and Windows.
  They remain opt-in only because they need the DB bind mount (`DB_PATH`), not because of the OS.
- The MFA rate-limit test drains the SUT's 60s failed-attempt window before asserting, so the suite
  is safely re-runnable. A re-run started inside that window pauses up to ~60s on that one test
  (it is not hung); a first/CI run costs nothing. The SUT cannot be changed, and the spec assertion
  (`429` after `401`s) is not weakened to accommodate the leftover state.
- CI runs the SUT via Docker Compose on `ubuntu-latest` with Python 3.12 / Node 20.

## Time per part
Actual wall-clock, across two sessions on 23 Dec 2026 (14:16–16:45 and 17:50–18:55).

| Part | Actual |
| :--- | :--- |
| Spec study, SUT setup & exploration | ~1.4 h |
| Scanner suite (spec A/B) | ~0.3 h |
| API / security / SQL suite (spec C) | ~0.2 h |
| E2E + axe suite (spec D) | ~0.2 h |
| Docs (test plan, bug reports, release memo, README) | ~0.6 h |
| CI workflow + lint setup | ~0.1 h |
| Portability & re-runnability hardening, green CI | ~1.1 h |
| **Total** | **~3.9 h** |

Most of the first session went on reading the spec and the SUT; once the expected results were
pinned down, the suites themselves came together quickly with AI assistance (see below). The last
session was spent making the suite survive a cold machine — OS-portable SQL fixtures, a
re-runnable rate-limit test, env-supplied credentials — and getting CI actually green.

## AI usage
Per the ground rules ("AI coding assistants are allowed; state where you used them"), I used
**Claude Code (Anthropic)** as a pair-programming assistant throughout. Specifically, AI assistance
was used to:
- read and analyse the SUT (`backend/app/*`, `frontend/src/*`, inventories) and map the spec to
  concrete edge cases;
- identify the planted defects and draft the `xfail`/`test.fail` regression tests that pin them;
- scaffold and write the scanner, API, and E2E suites, the Page Objects/fixtures, the three
  markdown deliverables, and the GitHub Actions workflow;
- debug flaky assertions (TOTP windows, delete-dialog/cache-bleed races, strict-locator matches).

Every test was executed and reviewed locally against the running SUT; I understand each assertion,
its mapping to the spec section and bug ID, and can modify and extend the suite live. All findings
were verified by reproducing the behaviour, not taken from model output alone.

## Continuous Integration
`.github/workflows/ci.yml` runs on every push and pull request: **lint** (`ruff`, `eslint`),
**`tsc --noEmit`**, starts the SUT via Docker Compose, runs **pytest** (scanner + API + SQL) and
**Playwright + axe**, and uploads JUnit reports, the Playwright HTML report, traces, and failure
screenshots.

**Green CI run:** https://github.com/RegunathanS/qa-sample-app/actions/runs/51342106341 (commit `617135d`)

| Job | Result | Duration |
| :--- | :--- | :--- |
| Lint & typecheck (`ruff`, `eslint`, `tsc --noEmit`) | pass | 17s |
| Scanner + API tests (`pytest`, incl. direct-SQLite via `DB_PATH`) | 148 passed, 15 xfailed, 0 skipped | 1m 32s |
| E2E + axe (Playwright) | 22 passed | 1m 43s |

Full run: **~1m 45s** wall clock (jobs run in parallel), of which only **74s** is tests actually
executing — 13.7s scanner, 29.3s API/SQL, 31.2s Playwright + axe. The remainder is the Docker
build, `npm ci`, and the Chromium download. Cheap enough to gate every pull request.

The 15 `xfailed` are the strict bug pins for BUG-01 … BUG-15: each asserts the spec, fails on the
confirmed defect, and will break the build the moment the defect is fixed.

