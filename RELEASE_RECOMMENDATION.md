# Release Recommendation — Mini Gauntlet API `2.4.0-rc`

## Verdict: 🔴 NO-GO

Do not ship `2.4.0-rc`. Automated QA reproduced **15 defects**, including **2 Critical** and
**6 High** that break the product's core promises — accurate security verdicts and strict
tenant isolation. Two of the Criticals are the kind of bug this product exists to *prevent*.

## Why (evidence)
Testing ran against the spec with ~185 automated tests (101 scanner, 62 API, 22 E2E).
Spec-correct assertions that currently fail are pinned as `xfail(strict=True)` / Playwright
`test.fail()` to a bug id, so each line below is backed by a deterministic, re-runnable test.

| Blocker | Impact | Evidence |
|---|---|---|
| **BUG-01** EC2-01 ignores IPv6 `::/0` | An internet-facing SSH/RDP port is reported **PASS**. The scanner gives false assurance on exactly the exposure it checks for. | `check_aws_ec2_01(... ::/0 ...) -> PASS`; `test_ec2_rules[ipv6-ssh-open]` |
| **BUG-05** `findings.csv` not tenant-scoped | One tenant can **export another tenant's findings** (IDOR). Confidentiality breach in a multi-tenant product. | `test_cross_tenant_csv_is_404` |
| **BUG-03** malformed record aborts collection | A single bad resource **silently drops** every later resource in that collection → undercounts FAILs. | `test_malformed_record_does_not_abort_remaining` |
| **BUG-06** viewer can delete scans | Read-only role performs a destructive action (DELETE → 204). | live repro + `test_viewer_cannot_delete_scan` |
| **BUG-07** cascade delete dead | Deleting a scan **orphans its findings**; aggregates/counts drift over time. | `test_delete_cascades_findings_in_sql` |
| **BUG-11** TOTP replay | MFA codes are reusable within their window — weakens 2FA. | `test_totp_code_cannot_be_replayed_across_challenges` |
| **BUG-13** Stored XSS in Finding details | Untrusted inventory text runs as HTML in the viewer's session. | `security-xss.spec.ts` |
| **BUG-12** Delete dialog Cancel deletes | The "safe" button destroys data — accidental loss. | `scans.spec.ts` (Cancel issues no DELETE) |

Medium/Low issues (BUG-02 90-day boundary false-positive, BUG-04 wrong filtered totals,
BUG-08 missing concurrency guard, BUG-10 unenforced upload limit, BUG-15 sign-out cache bleed,
BUG-09 presign traversal, BUG-14 inaccessible filters) are documented in `BUG_REPORTS.md` and
are not individually release-blocking.

## Conditions to reach GO
1. Fix **all 8 Critical/High** (BUG-01, 03, 05, 06, 07, 11, 12, 13). Each already has a failing
   regression test — fixes are verified when the corresponding `xfail`/`test.fail` flips to pass
   and its marker is removed (no unexpected XPASS left in CI).
2. Fix BUG-04, BUG-10 and BUG-15 (data-trust, resource-exhaustion, tenant-state); BUG-02/08/09/14
   may be fast-followed.
3. Full suite green on Linux CI, **including** `-m sql` and the complete E2E + axe run.
4. Re-confirm no new Critical/High in a regression pass; update this memo with the green run link.

## Risk if shipped anyway
Incorrect "secure" verdicts (BUG-01/03) and a cross-tenant leak (BUG-05) are reputational and,
for a compliance/evidence tool, potentially contractual failures. Recommend holding the tag.

---
*Owner: QA · Build: API `2.4.0-rc` · Date: 2026-12-23 · Basis: `tests/scanner` + `tests/api`
(see `BUG_REPORTS.md`, `TEST_PLAN.md`).*
