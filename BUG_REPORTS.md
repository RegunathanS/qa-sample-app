# Bug Reports — Mini Gauntlet (`qa-sample-app`)

Build under test: API `2.4.0-rc` · evaluated 2026-12-23 · black-box + scanner unit tests.

Every defect below has a **deterministic regression test** that encodes the spec-correct
behaviour and is marked `xfail(strict=True)` so CI stays green today and will flip to a
failure (alerting us) the moment the bug is fixed and the marker should be removed.

**Severity** = impact if shipped · **Priority** = fix urgency.

| ID | Title | Sev | Pri | Component |
|----|-------|-----|-----|-----------|
| [BUG-01](#bug-01) | IPv6 `::/0` SSH/RDP exposure not detected | Critical | P0 | `checks.py` (AWS-EC2-01) |
| [BUG-05](#bug-05) | Cross-tenant data leak via `findings.csv` (IDOR) | Critical | P0 | `main.py` (CSV export) |
| [BUG-03](#bug-03) | One malformed resource aborts the rest of its collection | High | P1 | `checks.py` (`run_collection`) |
| [BUG-06](#bug-06) | Viewer can delete scans (missing RBAC) | High | P1 | `main.py` (`delete_scan`) |
| [BUG-07](#bug-07) | Scan delete orphans findings (cascade never fires) | High | P1 | `db.py` (`connect`) |
| [BUG-11](#bug-11) | TOTP code is replayable (not single-use) | High | P1 | `auth.py` (MFA) |
| [BUG-02](#bug-02) | Access key at exactly 90 days wrongly FAILs | Medium | P2 | `checks.py` (AWS-IAM-01) |
| [BUG-04](#bug-04) | Filtered findings `total` ignores the filter | Medium | P2 | `db.py` (`page_findings`) |
| [BUG-08](#bug-08) | No 409 guard for an account already being scanned | Medium | P2 | `main.py` (`start_scan`) |
| [BUG-10](#bug-10) | Upload size limit (`max_bytes`) not enforced | Medium | P2 | `uploads.py` (`store_content`) |
| [BUG-13](#bug-13) | Stored XSS in Finding details (`dangerouslySetInnerHTML`) | High | P1 | `FindingDetailsDialog.tsx` |
| [BUG-12](#bug-12) | Delete dialog **Cancel** deletes the scan | High | P1 | `DeleteScanDialog.tsx` |
| [BUG-15](#bug-15) | Sign-out doesn't clear scans cache (cross-tenant bleed) | Medium | P2 | `cache.ts` / `auth.tsx` |
| [BUG-09](#bug-09) | Presign accepts path-traversal filenames | Low | P3 | `uploads.py` (`create_presigned`) |
| [BUG-14](#bug-14) | Filter dropdowns have no accessible name | Low | P3 | `FilterSelect.tsx` |

---

## BUG-01
**IPv6 `::/0` SSH/RDP exposure is scored PASS** &nbsp;·&nbsp; Critical · P0 · AWS-EC2-01

- **Spec:** AWS-EC2-01 FAILs when ingress allows 22/3389 over tcp/`-1` "from `0.0.0.0/0` **or `::/0`**".
- **Actual:** A security group opening tcp/22 from `::/0` is scored **PASS** — an internet-facing SSH port is reported as safe.
- **Evidence (witness resource `sg-acme-ssh-v6` in `acme_inventory.json`):**
  ```
  check_aws_ec2_01({'ingress':[{'protocol':'tcp','from_port':22,'to_port':22,'cidrs':['::/0']}]})
  -> ('PASS', 'No ingress rule exposes SSH or RDP to the internet')     # spec: FAIL
  ```
- **Root cause:** `INTERNET_CIDRS = ("0.0.0.0/0",)` omits `::/0`. The IPv4 check uses this tuple while GCP uses `GCP_INTERNET_CIDRS = ("0.0.0.0/0", "::/0")`. EC2-01 only ever matches IPv4.
- **Fix:** add `"::/0"` to `INTERNET_CIDRS` (or reuse the GCP constant).
- **Regression test:** `tests/scanner/test_aws_checks.py::test_ec2_rules[ipv6-ssh-open]`, `tests/scanner/test_inventory.py::test_ipv6_ssh_group_should_fail`.

## BUG-05
**`GET /scans/{id}/findings.csv` leaks another tenant's data** &nbsp;·&nbsp; Critical · P0 · IDOR

- **Spec:** cross-tenant access to a scan's CSV must return **404**.
- **Actual:** the CSV endpoint returns **200** with the other organisation's findings.
- **Root cause:** `download_findings_csv` calls `db.get_scan_by_id(conn, scan_id)` (no `org_id`), whereas every sibling endpoint uses the tenant-scoped `db.get_scan(conn, scan_id, principal.org_id)`.
- **Repro:** create a scan as Acme admin → `GET /api/scans/{acme_scan}/findings.csv` with `X-API-Key: globex-admin-key-01` → 200 + Acme rows.
- **Fix:** use `db.get_scan(conn, scan_id, principal.org_id)` and 404 when `None`; also stop binding `_principal` unused.
- **Regression test:** `tests/api/test_tenant_isolation.py::test_cross_tenant_csv_is_404`.

## BUG-03
**A malformed record aborts scanning of the rest of its collection** &nbsp;·&nbsp; High · P1

- **Spec:** "One malformed record must emit `CANNOT_SCAN` **without aborting remaining resources**."
- **Actual:** given `[FAIL, malformed, PASS]`, the engine emits only `[FAIL, CANNOT_SCAN]` — the resource **after** the malformed one is silently dropped, under-reporting posture.
- **Root cause:** in `run_collection`, the `try/except` wraps the **entire `for res in resources` loop** instead of the per-record body, so the first exception breaks out of the loop.
- **Fix:** move the `try/except` inside the loop (per-record), appending a `CANNOT_SCAN` finding and `continue`-ing.
- **Regression test:** `tests/scanner/test_resilience.py::test_malformed_record_does_not_abort_remaining`.

## BUG-06
**A viewer can delete scans** &nbsp;·&nbsp; High · P1

- **Spec:** `viewer` calling `DELETE /api/scans/{id}` must get **403**.
- **Actual:** returns **204** and deletes the scan.
  ```
  POST /api/scans (admin) -> scn_b31fa0650aa7
  DELETE /api/scans/scn_b31fa0650aa7  (X-API-Key: acme-viewer-key-01) -> 204    # spec: 403
  ```
- **Root cause:** `delete_scan` depends on `require_principal` (any authenticated user) instead of `require_admin`, unlike the other mutating routes.
- **Fix:** change the dependency to `require_admin`.
- **Regression test:** `tests/api/test_rbac.py::test_viewer_cannot_delete_scan`.

## BUG-07
**Deleting a scan orphans its findings (cascade never fires)** &nbsp;·&nbsp; High · P1

- **Spec:** `DELETE /api/scans/{id}` "cascades findings in SQL".
- **Actual:** the `scans` row is removed but the `findings` rows remain, accumulating orphaned data and corrupting any count/aggregate that later joins on scan ids.
- **Root cause:** SQLite enforces `ON DELETE CASCADE` only when `PRAGMA foreign_keys = ON` is set **per connection**. `Database.connect()` sets `journal_mode = WAL` but never enables `foreign_keys`, so the FK on `findings.scan_id` is inert.
- **Fix:** execute `PRAGMA foreign_keys = ON` in `connect()` (every connection).
- **Regression test:** `tests/api/test_sql.py::test_delete_cascades_findings_in_sql` (direct `DB_PATH`).

## BUG-11
**TOTP code is not single-use — replayable within its window** &nbsp;·&nbsp; High · P1

- **Spec:** `POST /api/auth/mfa` uses a "single-use TOTP code"; a replayed code must be **401**.
- **Actual:** the same 6-digit code authenticates a second login (a fresh challenge) within the same 30 s step — only the *challenge token* is single-use, not the code.
- **Root cause:** `AuthService.verify_mfa` pops the challenge but never records consumed `(user, code)` pairs, and `_verify_totp` accepts any code valid for steps −1/0/+1 with no replay ledger.
- **Fix:** record accepted `(email, step)` (or code hash) for the window and reject reuse.
- **Regression test:** `tests/api/test_auth_mfa.py::test_totp_code_cannot_be_replayed_across_challenges`.

## BUG-02
**Access key at exactly 90 days is wrongly FAILed** &nbsp;·&nbsp; Medium · P2 · AWS-IAM-01

- **Spec:** FAIL only when age **> 90 days**; "Exactly 90 days (≤ 90d) is **PASS**."
- **Actual:** a key exactly 90 days old FAILs (false positive). Witness: `deploy-bot`'s active key, created `2026-08-03`, is exactly 90 days before the `2026-11-01` snapshot.
- **Root cause:** `if age >= MAX_KEY_AGE` (90 d) treats the boundary as a failure; spec wants a strict `>`.
- **Fix:** `if age > MAX_KEY_AGE`.
- **Regression test:** `tests/scanner/test_aws_checks.py::test_iam_key_age[exactly-90-days]`, `tests/scanner/test_inventory.py::test_exactly_90_day_key_should_pass`.

## BUG-04
**Filtered findings `total` ignores the filter** &nbsp;·&nbsp; Medium · P2

- **Spec:** for `GET /scans/{id}/findings`, "`total` equals matching count".
- **Actual:** `total` is the count of **all** findings in the scan regardless of `status/severity/...` filters, so paginated UIs compute wrong page counts and show phantom pages.
- **Root cause:** `page_findings` computes `total` with `SELECT COUNT(*) ... WHERE scan_id = ?`, dropping the filter `where` clause that is correctly applied to the `items` query.
- **Fix:** count with the same `where`/`params` used for the page.
- **Regression test:** `tests/api/test_findings.py::test_filtered_total_equals_match_count`.

## BUG-08
**No 409 when an account is already being scanned** &nbsp;·&nbsp; Medium · P2

- **Spec:** `POST /api/scans` returns **409** "if an account already has a RUNNING scan".
- **Actual:** a second concurrent scan on the same account is accepted (202), allowing duplicate/racing scans.
- **Root cause:** `start_scan` never queries existing RUNNING scans for the requested accounts before inserting.
- **Fix:** reject with 409 if any requested account id appears in a RUNNING scan for the org.
- **Regression test:** `tests/api/test_scans.py::test_concurrent_scan_on_running_account_is_409`.

## BUG-10
**Upload `max_bytes` is advertised but not enforced** &nbsp;·&nbsp; Medium · P2

- **Spec:** `PUT /api/uploads/{id}/content` must return **413** when the body exceeds `max_bytes` (5 MiB).
- **Actual:** a >5 MiB payload is accepted (200 READY) and written to disk — unbounded upload / disk-exhaustion vector.
- **Root cause:** `store_content` validates signature, expiry and JSON but never checks `len(body)` against `self._settings.max_upload_bytes`.
- **Fix:** `if len(body) > max_upload_bytes: raise HTTPException(413)` before parsing/writing.
- **Regression test:** `tests/api/test_uploads.py::test_upload_over_max_bytes_is_413`.

## BUG-09
**Presign accepts path-traversal filenames** &nbsp;·&nbsp; Low · P3

- **Spec:** `POST /api/uploads/presign` must reject path-traversal names (`../`, `/`, `\`) with **422**.
- **Actual:** `filename="../../etc/passwd"` returns **201** and the name is echoed into `upload_url` (`?path=...`).
- **Impact:** limited — the stored file path is derived from `upload_id` (`{upload_id}.json`), not the filename, so no arbitrary write occurs today. It is a **contract violation and defence-in-depth gap** (the unsanitised name flows into a URL and could reach a path-joining sink in future).
- **Root cause:** `create_presigned` validates `content_type` but not `filename`.
- **Fix:** reject names containing `..`, `/`, or `\` with 422.
- **Regression test:** `tests/api/test_uploads.py::test_presign_rejects_path_traversal`.

## BUG-13
**Stored XSS — Finding details renders `resource_description` as HTML** &nbsp;·&nbsp; High · P1

- **Spec:** the Finding details dialog renders "untrusted text safely (never HTML)". Cloud inventory is explicitly "untrusted input".
- **Actual:** `resource_description` is injected via `dangerouslySetInnerHTML`, so markup in an inventory/snapshot field executes in the viewer's session. E2E seeds `<img src=x onerror=…>` and the handler fires.
- **Root cause:** `FindingDetailsDialog.tsx` renders `<span dangerouslySetInnerHTML={{ __html: finding.resource_description }} />`.
- **Fix:** render as text (`{finding.resource_description}`) like every other field.
- **Regression test:** `tests/e2e/specs/security-xss.spec.ts` (asserts no injected script runs).

## BUG-12
**Delete-scan dialog: the Cancel button deletes the scan** &nbsp;·&nbsp; High · P1

- **Spec:** "Delete modal where Cancel/Escape never deletes." (Escape is correct; Cancel is not.)
- **Actual:** clicking **Cancel** permanently deletes the scan — the destructive path on the safe button → accidental data loss.
- **Root cause:** in `DeleteScanDialog.tsx` the Cancel button's `onClick` is `() => void confirmDelete()` — identical to the Delete button. It should call `onClose`.
- **Fix:** wire Cancel to `onClose` (no deletion).
- **Regression test:** `tests/e2e/specs/scans.spec.ts::delete dialog: Cancel never deletes` (asserts Cancel issues no DELETE).

## BUG-15
**Sign-out leaves the previous tenant's scans cached** &nbsp;·&nbsp; Medium · P2

- **Spec:** "sign-out clears credentials and **all cached tenant state**."
- **Actual:** after a sign-out + different-tenant sign-in, the new tenant transiently sees the previous tenant's scan rows (cross-tenant info disclosure in the UI) before the refetch returns.
- **Root cause:** `cache.ts` holds a module-level `scansPageCache`; `signOut()` in `auth.tsx` clears `sessionStorage` and session state but never clears this cache. `ScansPage` seeds its initial state from it.
- **Fix:** export a `clearCachedScans()` and call it from `signOut` (clear all per-tenant caches on sign-out).
- **Regression test:** `tests/e2e/specs/tenant-switch.spec.ts::next tenant never sees the previous tenant cached scans`.

## BUG-14
**Filter dropdowns have no accessible name** &nbsp;·&nbsp; Low · P3

- **Spec:** "accessible filter dropdowns (Status, Severity, Provider, Account)".
- **Actual:** each `<select>` is labelled only by an adjacent `<span>`, so it has no programmatic name — axe flags `select-name` (WCAG 4.1.2). Screen-reader users can't tell the filters apart.
- **Root cause:** `FilterSelect.tsx` uses `<span className="filter-label">` instead of a `<label htmlFor>` / `aria-label` / `aria-labelledby`.
- **Fix:** associate the label (e.g. `aria-label={label}` on the `<select>`, or a real `<label htmlFor={id}>`).
- **Regression test:** `tests/e2e/specs/a11y.spec.ts::scan-detail filter dropdowns are accessible` (axe, zero violations).

---

### Notes on test-only observations (not product bugs)
- The direct-SQLite tests (`tests/api/test_sql.py`) can crash the SUT worker **only on Windows Docker Desktop**, because SQLite WAL memory-maps its `-shm` file and that mmap is unstable over a Windows bind mount. This is an environment artifact of the *test harness*, not a product defect; the tests run cleanly on Linux/CI. They are opt-in (`docker-compose.sqltests.yml` + `DB_PATH`).
