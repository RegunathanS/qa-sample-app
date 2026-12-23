import { expect, test } from '@playwright/test';

import { CREDS } from '../fixtures/auth';
import { totp } from '../fixtures/totp';
import { ScansPage } from '../pages/ScansPage';
import { SignInPage } from '../pages/SignInPage';

test.describe('Sign-in (spec D: /signin)', () => {
  test('API-key sign-in lands on /scans', async ({ page }) => {
    const signin = new SignInPage(page);
    await signin.goto();
    await signin.signInWithApiKey(CREDS.acme_admin.apiKey);
    await expect(new ScansPage(page).heading).toBeVisible();
    await expect(page).toHaveURL(/\/scans$/);
  });

  test('invalid API key shows an accessible (role=alert) error', async ({ page }) => {
    const signin = new SignInPage(page);
    await signin.goto();
    await signin.signInWithApiKey('definitely-not-a-key');
    await expect(signin.error).toHaveText('Invalid API key');
    await signin.expectOnSignIn();
  });

  test('password + MFA sign-in issues a session', async ({ page }) => {
    const signin = new SignInPage(page);
    await signin.goto();
    await signin.submitPassword(CREDS.acme_admin.email, CREDS.acme_admin.password);
    // Generate the code as late as possible; the SUT accepts +/-1 step so there is no boundary flake.
    await signin.submitMfa(totp(CREDS.acme_admin.totp));
    await expect(new ScansPage(page).heading).toBeVisible();
  });

  test('a wrong MFA code is rejected with an accessible error', async ({ page }) => {
    const signin = new SignInPage(page);
    await signin.goto();
    await signin.submitPassword(CREDS.acme_admin.email, CREDS.acme_admin.password);
    await signin.submitMfa('000000');
    await expect(signin.error).toBeVisible();
    await signin.expectOnSignIn();
  });

  test('session persists in sessionStorage', async ({ page }) => {
    const signin = new SignInPage(page);
    await signin.goto();
    await signin.signInWithApiKey(CREDS.acme_admin.apiKey);
    await expect(new ScansPage(page).heading).toBeVisible();
    const stored = await page.evaluate(() => window.sessionStorage.getItem('mini-gauntlet.session'));
    expect(stored).toContain(CREDS.acme_admin.orgId);
  });
});
