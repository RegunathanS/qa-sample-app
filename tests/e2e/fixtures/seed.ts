import type { APIRequestContext } from '@playwright/test';

import { CREDS } from './auth';

const API = process.env.API_BASE_URL ?? 'http://localhost:8000';
const ADMIN = { 'X-API-Key': CREDS.acme_admin.apiKey };

/** Start a full-account Acme scan and wait for it to COMPLETE; returns its id. */
export async function seedCompletedScan(request: APIRequestContext): Promise<string> {
  const res = await request.post(`${API}/api/scans`, { headers: ADMIN, data: {} });
  if (res.status() !== 202) throw new Error(`scan start failed: ${res.status()} ${await res.text()}`);
  const id = (await res.json()).id as string;
  await waitForScan(request, id);
  return id;
}

export async function waitForScan(request: APIRequestContext, scanId: string, timeoutMs = 20_000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const r = await request.get(`${API}/api/scans/${scanId}`, { headers: ADMIN });
    if (r.ok() && (await r.json()).status !== 'RUNNING') return;
    await new Promise((res) => setTimeout(res, 250));
  }
  throw new Error(`scan ${scanId} did not finish`);
}

export async function deleteScan(request: APIRequestContext, scanId: string): Promise<void> {
  await request.delete(`${API}/api/scans/${scanId}`, { headers: ADMIN });
}

/**
 * Seed a scan containing one finding whose resource_description is attacker-controlled,
 * by uploading a crafted snapshot through the signed-upload flow. Returns the scan id.
 */
export async function seedScanWithDescription(request: APIRequestContext, description: string): Promise<string> {
  const presign = await request.post(`${API}/api/uploads/presign`, {
    headers: ADMIN, data: { filename: 'xss.json', content_type: 'application/json' },
  });
  if (presign.status() !== 201) throw new Error(`presign failed: ${presign.status()}`);
  const body = await presign.json();
  const url = new URL(body.upload_url, API);
  const sig = url.searchParams.get('sig')!;
  const exp = url.searchParams.get('exp')!;

  const snapshot = {
    snapshot_taken_at: '2026-11-01T00:00:00Z',
    accounts: [{
      provider: 'gcp', account_id: 'xss-acct', name: 'xss', errors: {},
      resources: { gcs_buckets: [{ name: 'xss-bucket', description, uniform_bucket_level_access: false, iam_bindings: [] }] },
    }],
  };
  const put = await request.put(`${API}/api/uploads/${body.upload_id}/content?sig=${sig}&exp=${exp}`, {
    headers: ADMIN, data: JSON.stringify(snapshot),
  });
  if (put.status() !== 200) throw new Error(`upload failed: ${put.status()} ${await put.text()}`);

  const scan = await request.post(`${API}/api/scans`, { headers: ADMIN, data: { upload_id: body.upload_id } });
  if (scan.status() !== 202) throw new Error(`upload scan failed: ${scan.status()}`);
  const id = (await scan.json()).id as string;
  await waitForScan(request, id);
  return id;
}
