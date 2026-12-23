import { expect, type Page } from '@playwright/test';

export class SignInPage {
  constructor(private readonly page: Page) {}

  async goto() {
    await this.page.goto('/signin');
  }

  async signInWithApiKey(apiKey: string) {
    await this.page.getByRole('tab', { name: 'API key' }).click();
    await this.page.getByLabel('API key').fill(apiKey);
    await this.page.getByRole('button', { name: 'Sign in' }).click();
  }

  async submitPassword(email: string, password: string) {
    await this.page.getByRole('tab', { name: 'Email & MFA' }).click();
    await this.page.getByLabel('Email').fill(email);
    await this.page.getByLabel('Password').fill(password);
    await this.page.getByRole('button', { name: 'Continue' }).click();
  }

  async submitMfa(code: string) {
    await this.page.getByLabel('MFA code').fill(code);
    await this.page.getByRole('button', { name: 'Verify & sign in' }).click();
  }

  get error() {
    return this.page.getByRole('alert');
  }

  async expectOnSignIn() {
    await expect(this.page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  }
}
