"""Spec section C - findings.csv: exports ALL filtered rows (not just the current
page) and escapes CSV-injection formula prefixes (= + - @ tab cr) with a quote.
"""

import csv
import io
import json
from urllib.parse import parse_qs, urlparse

import pytest

from tests.api.conftest import key_headers, wait_for_scan
from tests.conftest import ACME_ADMIN

pytestmark = [pytest.mark.api, pytest.mark.security]
H = key_headers(ACME_ADMIN)


def _csv_rows(text):
    rows = list(csv.reader(io.StringIO(text)))
    return rows[0], rows[1:]


def test_csv_exports_all_filtered_rows_not_one_page(client, completed_scan):
    # Ground truth: every FAIL finding (page_size large enough to capture all).
    fail_items = client.get(f"/api/scans/{completed_scan}/findings",
                            headers=H, params={"status": "FAIL", "page_size": 100}).json()["items"]
    resp = client.get(f"/api/scans/{completed_scan}/findings.csv", headers=H, params={"status": "FAIL"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    header, data = _csv_rows(resp.text)
    assert header[:3] == ["id", "scan_id", "check_id"]
    assert len(data) == len(fail_items)  # all filtered rows, independent of pagination


def test_csv_escapes_formula_injection(client):
    # Upload a snapshot whose resource name/description start with formula chars,
    # scan it, and verify the exported CSV neutralises them with a leading quote.
    presign = client.post("/api/uploads/presign", headers=H,
                          json={"filename": "inj.json", "content_type": "application/json"})
    assert presign.status_code == 201, presign.text
    body = presign.json()
    upload_id = body["upload_id"]
    q = parse_qs(urlparse(body["upload_url"]).query)
    sig, exp = q["sig"][0], int(q["exp"][0])

    snapshot = {
        "snapshot_taken_at": "2026-11-01T00:00:00Z",
        "accounts": [{
            "provider": "gcp", "account_id": "csv-inj-acct", "name": "inj",
            "errors": {}, "resources": {"gcs_buckets": [{
                "name": "=1+2",
                "description": "@SUM(A1:A2)",
                "uniform_bucket_level_access": False,
                "iam_bindings": [],
            }]},
        }],
    }
    put = client.put(f"/api/uploads/{upload_id}/content", params={"sig": sig, "exp": exp},
                     headers=H, content=json.dumps(snapshot).encode())
    assert put.status_code == 200, put.text

    scan = client.post("/api/scans", headers=H, json={"upload_id": upload_id})
    assert scan.status_code == 202, scan.text
    scan_id = scan.json()["id"]
    try:
        wait_for_scan(client, scan_id, H)
        text = client.get(f"/api/scans/{scan_id}/findings.csv", headers=H).text
        header, data = _csv_rows(text)
        rid_i = header.index("resource_id")
        desc_i = header.index("resource_description")
        rids = {row[rid_i] for row in data}
        descs = {row[desc_i] for row in data}
        assert "'=1+2" in rids, f"resource_id not escaped: {rids}"
        assert "'@SUM(A1:A2)" in descs, f"description not escaped: {descs}"
    finally:
        client.delete(f"/api/scans/{scan_id}", headers=H)
