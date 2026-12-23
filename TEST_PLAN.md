# Test Plan — Mini Gauntlet (`qa-sample-app`)

## 1. Objective & scope
Validate a multi-tenant cloud-posture platform (FastAPI + SQLite + check engine + React/TS)
against its written specification, black-box, and surface regressions before release.
**In scope:** the 7-check scan engine + scoring, the REST API (auth/MFA, RBAC, tenant
isolation, uploads, scans, findings, CSV), persistence/cascade, and the dashboard
(`/signin`, `/scans`, `/scans/:id`). **Out of scope:** modifying the SUT, real cloud
accounts, load/perf beyond a smoke budget (listed as stretch).

## 2. Risk matrix (drives where effort goes)
| Risk area | Likelihood | Impact | Priority | Primary coverage |
|---|---|---|---|---|
| Wrong security verdict (missed FAIL) | High | Critical | **P0** | scanner unit (all 7 checks, boundaries, `::/0`) |
| Cross-tenant data exposure (IDOR) | Med | Critical | **P0** | api: `test_tenant_isolation`, CSV IDOR |
| AuthN/MFA bypass or replay | Med | High | **P1** | api: `test_auth_mfa` (401/replay/429) |
| RBAC bypass (viewer mutates) | Med | High | **P1** | api: `test_rbac` |
| Data integrity (orphans, bad totals) | Med | High | **P1** | api: `test_sql`, `test_findings` |
| Resilience (malformed input aborts scan) | Med | High | **P1** | scanner: `test_resilience` |
| Scoring / rounding errors | Low | Med | P2 | scanner: `test_scoring` (HALF_UP) |
| UI safety (XSS, cache bleed, a11y) | Med | Med | P2 | e2e: XSS dialog, tenant-switch, axe |

## 3. Test pyramid (fast → slow, wide → narrow)
```
         ▲  E2E (Playwright + axe)  — critical journeys only; browser truth: login/MFA,
        ╱ ╲                           tenant-switch cache, viewer limits, live polling,
       ╱   ╲                          filters/CSV, Delete/Cancel/Escape, XSS, a11y
      ╱─────╲ API (pytest + httpx)  — the contract: auth, RBAC, IDOR, uploads, scans,
     ╱       ╲                        findings, CSV-injection, concurrency, + direct SQL
    ╱─────────╲ Scanner unit (pytest + moto) — the engine: 7 checks × PASS/FAIL/
   ╱___________╲                      CANNOT_SCAN, boundaries, resilience, scoring, collector
```
Most assertions live at the bottom (pure, millisecond, no server). The API layer owns the
HTTP contract. E2E is deliberately thin — only journeys a human/browser can prove.

## 4. Data isolation strategy
- **Tenants:** `org_acme` and `org_globex` are never mixed; cross-tenant tests assert 404/422.
- **Per-test isolation:** the `completed_scan` fixture creates and **deletes** its own scan;
  mutating tests clean up after themselves. No test depends on another's ordering.
- **Shared-state hazards are quarantined:** the MFA rate-limit counter is per-user and
  cross-test, so that test runs on a **dedicated account** (`dan@globex`) with a tolerant
  assertion, never on the accounts other auth tests fail against.
- **Determinism:** scanner tests pin `snapshot_taken_at = 2026-11-01` so age checks never
  depend on wall-clock. TOTP helpers retry across a 30 s window boundary to avoid flakes.
- **SUT untouched:** `backend/ frontend/ data/` are read-only; only scanner unit tests import
  `app.checks`/`app.aws_collector`, exactly as the rules permit.

## 5. Flake-quarantine policy
1. A test that fails intermittently in CI is tagged `@pytest.mark.flaky`/`.quarantine` and
   **moved out of the merge gate within one business day** — it must never block green PRs.
2. Quarantined tests still run (reported separately); an owner + issue is assigned.
3. Root-cause before re-admitting: fix the race/ordering/timing, add a deterministic hook
   (poll on state, not `sleep`), then return it to the gate. E2E uses **zero fixed sleeps**
   (`waitForTimeout`) — only state/locator waits — to prevent timing flakes at the source.
4. Known environment-only artifacts (e.g. SQLite-WAL mmap crash on Windows bind mounts) are
   made **opt-in**, not run in the default loop, and documented.

## 6. Quality metrics (release scorecard)
| Metric | Definition | Target |
|---|---|---|
| **Escaped defects** | bugs found in staging/prod ÷ total bugs found | trend → 0; 0 Critical |
| **Flaky-test rate** | tests needing a retry ÷ total runs (7-day) | < 1% |
| **Critical-journey coverage** | P0/P1 journeys with a green E2E/API gate | 100% |
| Check-boundary coverage | check × {PASS,FAIL,CANNOT_SCAN,boundary} cells hit | 100% of 7 checks |
| xfail debt | open `xfail(strict)` markers = known unfixed bugs | tracked per release |

The `xfail(strict=True)` markers double as a live defect ledger: when a bug is fixed the test
**XPASSes and fails CI**, forcing the marker (and the bug) to be closed together.

## 7. Gates
**PR gate (fast, every push/PR — must be green to merge):**
- `ruff` + `eslint` + `tsc --noEmit`
- `pytest tests/scanner` (no server)
- `pytest tests/api` against a Compose-started SUT
- E2E smoke: login/MFA + one scan-view journey + axe on `/signin`
- xfail markers must hold (no unexpected XPASS)

**Release gate (full, pre-tag — stricter):**
- Entire E2E + axe suite across all routes/dialogs
- `tests/api -m sql` (direct DB, cascade/integrity) on Linux
- Zero open Critical/High bugs without an accepted waiver
- Metrics scorecard reviewed; RELEASE_RECOMMENDATION.md updated with the run link
