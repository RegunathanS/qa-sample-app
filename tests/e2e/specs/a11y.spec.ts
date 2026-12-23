import AxeBuilder from '@axe-core/playwright';
import { expect, request as apiFactory, test, type APIRequestContext } from '@playwright/test';

import { signInViaStorage } from '../fixtures/auth';
import { deleteScan, seedCompletedScan } from '../fixtures/seed';

const WCAG = ['wcag2a', 'wcag2aa'];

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

test.describe('Accessibility (axe) across routes and dialogs', () => {
  test('sign-in page has no WCAG A/AA violations', async ({ page }) => {
    await page.goto('/signin');
    const results = await new AxeBuilder({ page }).withTags(WCAG).analyze();
    expect(results.violations).toEqual([]);
  });

  test('scans list has no WCAG A/AA violations', async ({ page }) => {
    await signInViaStorage(page, 'acme_admin');
    await page.goto('/scans');
    const results = await new AxeBuilder({ page }).withTags(WCAG).analyze();
    expect(results.violations).toEqual([]);
  });

  test('scan-detail filter dropdowns are accessible (BUG-14)', async ({ page }) => {
    test.fail(true, 'BUG-14: FilterSelect uses a <span> label, so the <select>s have no accessible name');
    await signInViaStorage(page, 'acme_admin');
    await page.goto(`/scans/${scanId}`);
    await expect(page.getByTestId('filter-status')).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(WCAG).analyze();
    expect(results.violations).toEqual([]);
  });

  test('finding details dialog has no WCAG A/AA violations', async ({ page }) => {
    await signInViaStorage(page, 'acme_admin');
    await page.goto(`/scans/${scanId}`);
    await page.locator('[data-testid="finding-row"]').first().getByRole('button', { name: /^View details/ }).click();
    await expect(page.getByRole('heading', { name: 'Finding details' })).toBeVisible();
    const results = await new AxeBuilder({ page }).include('dialog').withTags(WCAG).analyze();
    expect(results.violations).toEqual([]);
  });
});
