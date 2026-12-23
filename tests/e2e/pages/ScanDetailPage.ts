import { type Locator, type Page } from '@playwright/test';

export class ScanDetailPage {
  constructor(private readonly page: Page) {}

  async goto(scanId: string) {
    await this.page.goto(`/scans/${scanId}`);
  }

  get score() {
    return this.page.getByTestId('scan-score');
  }

  count(status: 'PASS' | 'FAIL' | 'CANNOT_SCAN') {
    return this.page.getByTestId(`count-${status}`);
  }

  get findingRows(): Locator {
    return this.page.locator('[data-testid="finding-row"]');
  }

  get statusFilter() {
    return this.page.getByTestId('filter-status');
  }

  get exportButton() {
    return this.page.getByRole('button', { name: /Export CSV/ });
  }

  async openFirstFindingDetails() {
    await this.findingRows.first().getByRole('button', { name: /^View details/ }).click();
  }

  get findingDialog() {
    return this.page.getByRole('heading', { name: 'Finding details' });
  }

  findingField(field: string) {
    return this.page.getByTestId(`finding-${field}`);
  }
}
