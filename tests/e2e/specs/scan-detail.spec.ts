import { expect, request as apiFactory, test, type APIRequestContext } from '@playwright/test';

import { signInViaStorage } from '../fixtures/auth';
import { deleteScan, seedCompletedScan } from '../fixtures/seed';
import { ScanDetailPage } from '../pages/ScanDetailPage';

let api: APIRequestContext;
let scanId: string;

test.beforeAll(async () => {
  api = await apiFactory.newContext();
  scanId = await seedCompletedScan(api);
});

test.afterAll(async () => {
  await deleteScan(api, scanId);
  await api.dispose();
});

test.describe('Scan detail (spec D: /scans/:scanId)', () => {
  test('summary cards render score, counts and per-account scores', async ({ page }) => {
    await signInViaStorage(page, 'acme_admin');
    const detail = new ScanDetailPage(page);
    await detail.goto(scanId);
    await expect(detail.score).toBeVisible();
    await expect(detail.count('FAIL')).toBeVisible();
    await expect(page.getByRole('table', { name: 'Score by account' })).toBeVisible();
    await expect(page.locator('[data-testid="account-score-row"]').first()).toBeVisible();
  });

  test('status filter narrows the findings table to matching rows', async ({ page }) => {
    await signInViaStorage(page, 'acme_admin');
    const detail = new ScanDetailPage(page);
    await detail.goto(scanId);
    await expect(detail.findingRows.first()).toBeVisible();

    await detail.statusFilter.selectOption('FAIL');
    // Auto-retries until the table settles: at least one FAIL row and zero non-FAIL badges.
    await expect(detail.findingRows.locator('.badge-fail').first()).toBeVisible();
    await expect(detail.findingRows.locator('.badge:not(.badge-fail)')).toHaveCount(0);
  });

  test('Export CSV triggers a file download', async ({ page }) => {
    await signInViaStorage(page, 'acme_admin');
    const detail = new ScanDetailPage(page);
    await detail.goto(scanId);
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      detail.exportButton.click(),
    ]);
    expect(download.suggestedFilename()).toContain('findings.csv');
  });

  test('a cross-tenant / unknown scan id shows the not-found state', async ({ page }) => {
    await signInViaStorage(page, 'acme_admin');
    await page.goto('/scans/scn_does_not_exist');
    await expect(page.getByRole('heading', { name: 'Scan not found' })).toBeVisible();
  });
});
