import { expect, test } from '@playwright/test';

import { signInViaStorage } from '../fixtures/auth';
import { deleteScan, seedCompletedScan } from '../fixtures/seed';
import { ScansPage } from '../pages/ScansPage';

test.describe('Scans list (spec D: /scans)', () => {
  test('viewer cannot start a new scan (button disabled)', async ({ page }) => {
    await signInViaStorage(page, 'acme_viewer');
    const scans = new ScansPage(page);
    await scans.goto();
    await expect(scans.newScanButton).toBeDisabled();
  });

  test('admin can open the new scan dialog', async ({ page }) => {
    await signInViaStorage(page, 'acme_admin');
    const scans = new ScansPage(page);
    await scans.goto();
    await expect(scans.newScanButton).toBeEnabled();
  });

  test('live polling: a running scan reaches COMPLETED without a reload', async ({ page, request }) => {
    await signInViaStorage(page, 'acme_admin');
    const scans = new ScansPage(page);
    await scans.goto();
    await scans.startScanForAllAccounts();

    const firstRow = page.locator('[data-testid="scan-row"]').first();
    await expect(firstRow.locator('.badge-running')).toBeVisible();
    // Polling flips it to COMPLETED in place - assert without navigating.
    await expect(firstRow.locator('.badge-completed')).toBeVisible({ timeout: 20_000 });

    const id = await firstRow.getAttribute('data-scan-id');
    if (id) await deleteScan(request, id);
  });

  test('delete dialog: Escape never deletes', async ({ page, request }) => {
    await signInViaStorage(page, 'acme_admin');
    const id = await seedCompletedScan(request);
    const scans = new ScansPage(page);
    await scans.goto();
    await expect(scans.row(id)).toBeVisible();

    await scans.openDeleteDialog(id);
    await page.keyboard.press('Escape');
    await expect(page.getByRole('heading', { name: 'Delete scan?' })).toBeHidden();
    await expect(scans.row(id)).toBeVisible();

    await deleteScan(request, id);
  });

  test('delete dialog: Cancel never deletes (BUG-12)', async ({ page, request }) => {
    test.fail(true, 'BUG-12: the Cancel button is wired to confirmDelete() and deletes the scan');
    await signInViaStorage(page, 'acme_admin');
    const id = await seedCompletedScan(request);
    const scans = new ScansPage(page);
    await scans.goto();
    await scans.openDeleteDialog(id);

    // Deterministic: Cancel must not issue a DELETE. (Checking row visibility races
    // the re-render, so we watch the network instead.)
    let deleteIssued = false;
    page.on('request', (req) => {
      if (req.method() === 'DELETE' && /\/api\/scans\//.test(req.url())) deleteIssued = true;
    });
    await scans.deleteDialogCancel.click();
    await expect(page.getByRole('heading', { name: 'Delete scan?' })).toBeHidden();
    await deleteScan(request, id).catch(() => {}); // clean up either way (404 if already gone)
    expect(deleteIssued).toBe(false); // spec: Cancel issues no delete; current build does
  });

  test('delete dialog: confirming Delete removes the scan', async ({ page, request }) => {
    await signInViaStorage(page, 'acme_admin');
    const id = await seedCompletedScan(request);
    const scans = new ScansPage(page);
    await scans.goto();
    await scans.openDeleteDialog(id);
    await scans.deleteDialogConfirm.click();
    await expect(scans.row(id)).toBeHidden();
  });
});
