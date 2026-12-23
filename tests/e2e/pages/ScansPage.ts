import { expect, type Locator, type Page } from '@playwright/test';

export class ScansPage {
  constructor(private readonly page: Page) {}

  async goto() {
    await this.page.goto('/scans');
  }

  get heading() {
    return this.page.getByRole('heading', { name: 'Scans', exact: true });
  }

  get newScanButton() {
    return this.page.getByRole('button', { name: 'New scan' });
  }

  row(scanId: string): Locator {
    return this.page.locator(`[data-testid="scan-row"][data-scan-id="${scanId}"]`);
  }

  statusBadge(scanId: string): Locator {
    return this.row(scanId).locator('.badge');
  }

  async openDeleteDialog(scanId: string) {
    await this.row(scanId).getByRole('button', { name: /^Delete scan started/ }).click();
    await expect(this.page.getByRole('heading', { name: 'Delete scan?' })).toBeVisible();
  }

  get deleteDialogCancel() {
    return this.page.getByRole('button', { name: 'Cancel', exact: true });
  }

  get deleteDialogConfirm() {
    return this.page.getByRole('button', { name: 'Delete', exact: true });
  }

  async startScanForAllAccounts() {
    await this.newScanButton.click();
    await expect(this.page.getByRole('heading', { name: 'New scan' })).toBeVisible();
    // Wait for the accounts to load (which pre-selects them and enables Start).
    await expect(this.page.getByRole('checkbox').first()).toBeVisible();
    await this.page.getByRole('button', { name: 'Start', exact: true }).click();
  }
}
