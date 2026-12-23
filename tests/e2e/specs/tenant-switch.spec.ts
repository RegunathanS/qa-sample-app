import { expect, request as apiFactory, test, type APIRequestContext } from '@playwright/test';

import { CREDS } from '../fixtures/auth';
import { deleteScan, seedCompletedScan } from '../fixtures/seed';
import { ScansPage } from '../pages/ScansPage';
import { SignInPage } from '../pages/SignInPage';

let api: APIRequestContext;
let acmeScanId: string;

test.beforeAll(async () => {
  api = await apiFactory.newContext();
  acmeScanId = await seedCompletedScan(api); // an Acme-only scan row
});

test.afterAll(async () => {
  await deleteScan(api, acmeScanId);
  await api.dispose();
});

test('sign-out clears credentials and returns to /signin', async ({ page }) => {
  const signin = new SignInPage(page);
  await signin.goto();
  await signin.signInWithApiKey(CREDS.acme_admin.apiKey);
  await expect(new ScansPage(page).heading).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signin.expectOnSignIn();
  const stored = await page.evaluate(() => window.sessionStorage.getItem('mini-gauntlet.session'));
  expect(stored).toBeNull();
});

test('next tenant never sees the previous tenant cached scans (BUG-15)', async ({ page }) => {
  test.fail(true, 'BUG-15: signOut() never clears the module-level scans cache in cache.ts');
  const signin = new SignInPage(page);
  const scans = new ScansPage(page);

  // Acme signs in and loads its scans (populates the in-memory cache).
  await signin.goto();
  await signin.signInWithApiKey(CREDS.acme_admin.apiKey);
  await expect(scans.row(acmeScanId)).toBeVisible();

  // Sign out, then BLOCK Globex's scans fetch so nothing can mask a stale cache:
  // the only way an Acme row could appear now is leftover cached tenant state.
  await page.getByRole('button', { name: 'Sign out' }).click();
  await signin.expectOnSignIn();
  await page.route(
    (url) => url.pathname === '/api/scans',
    (route) => route.abort('failed'),
  );

  // Globex signs in; with the list fetch failing, Acme's row must never be shown.
  await signin.signInWithApiKey(CREDS.globex_admin.apiKey);
  await expect(scans.heading).toBeVisible();
  await expect(scans.row(acmeScanId)).toBeHidden(); // spec: cache cleared; build shows stale Acme rows
});
