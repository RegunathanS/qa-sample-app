import { expect, request as apiFactory, test, type APIRequestContext } from '@playwright/test';

import { signInViaStorage } from '../fixtures/auth';
import { deleteScan, seedScanWithDescription } from '../fixtures/seed';
import { ScanDetailPage } from '../pages/ScanDetailPage';

let api: APIRequestContext;
let scanId: string;

// An attacker-controlled resource_description that fires JS if rendered as HTML.
const XSS_PAYLOAD = '<img src=x onerror="window.__xssFired=true">';

test.beforeAll(async () => {
  api = await apiFactory.newContext();
  scanId = await seedScanWithDescription(api, XSS_PAYLOAD);
});

test.afterAll(async () => {
  await deleteScan(api, scanId);
  await api.dispose();
});

test('finding details renders untrusted text safely, never as HTML (BUG-13)', async ({ page }) => {
  test.fail(true, 'BUG-13: FindingDetailsDialog uses dangerouslySetInnerHTML on resource_description');
  await signInViaStorage(page, 'acme_admin');
  const detail = new ScanDetailPage(page);
  await detail.goto(scanId);

  await expect(detail.findingRows.first()).toBeVisible();
  await detail.openFirstFindingDetails();
  await expect(detail.findingDialog).toBeVisible();

  // Safe behaviour: the payload appears as literal text and no injected <img> runs.
  const fired = await page.evaluate(() => (window as unknown as { __xssFired?: boolean }).__xssFired === true);
  expect(fired).toBe(false);
  await expect(detail.findingField('resource_description')).toContainText('<img');
});
