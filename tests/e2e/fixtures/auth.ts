import type { Page } from '@playwright/test';

/**
 * Credentials come from the environment (ground rule: "credentials via environment
 * variables"), one variable per field:
 *
 *   MG_<ACCOUNT>_API_KEY / _EMAIL / _PASSWORD / _TOTP_SECRET / _ORG_ID / _ORG_NAME
 *
 * where <ACCOUNT> is ACME_ADMIN, ACME_VIEWER, GLOBEX_ADMIN or GLOBEX_VIEWER.
 * The defaults are the local staging values published in README/the assignment
 * (test-only, for a localhost sample app), so the suite runs unconfigured while
 * another deployment can be targeted without editing a spec. `role` is test
 * structure, not a credential, so it is not env-driven.
 */
const env = (name: string, fallback: string): string => process.env[name] ?? fallback;

const account = (prefix: string, d: { apiKey: string; email: string; password: string; totp: string; orgId: string; orgName: string }) => ({
  apiKey: env(`MG_${prefix}_API_KEY`, d.apiKey),
  email: env(`MG_${prefix}_EMAIL`, d.email),
  password: env(`MG_${prefix}_PASSWORD`, d.password),
  totp: env(`MG_${prefix}_TOTP_SECRET`, d.totp),
  orgId: env(`MG_${prefix}_ORG_ID`, d.orgId),
  orgName: env(`MG_${prefix}_ORG_NAME`, d.orgName),
});

export const CREDS = {
  acme_admin: { ...account('ACME_ADMIN', { apiKey: 'acme-admin-key-01', email: 'alice@acme.example', password: 'AcmeAdmin!2026', totp: 'JBSWY3DPEHPK3PXP', orgId: 'org_acme', orgName: 'Org Acme' }), role: 'admin' },
  acme_viewer: { ...account('ACME_VIEWER', { apiKey: 'acme-viewer-key-01', email: 'bob@acme.example', password: 'AcmeViewer!2026', totp: 'JBSWY3DPEHPK3PXQ', orgId: 'org_acme', orgName: 'Org Acme' }), role: 'viewer' },
  globex_admin: { ...account('GLOBEX_ADMIN', { apiKey: 'globex-admin-key-01', email: 'carol@globex.example', password: 'GlobexAdmin!2026', totp: 'JBSWY3DPEHPK3PXR', orgId: 'org_globex', orgName: 'Org Globex' }), role: 'admin' },
  globex_viewer: { ...account('GLOBEX_VIEWER', { apiKey: 'globex-viewer-key-01', email: 'dan@globex.example', password: 'GlobexViewer!2026', totp: 'JBSWY3DPEHPK3PXS', orgId: 'org_globex', orgName: 'Org Globex' }), role: 'viewer' },
} as const;

export type Role = keyof typeof CREDS;

const STORAGE_KEY = 'mini-gauntlet.session';

/** Seed an authenticated sessionStorage entry BEFORE the app boots, so most
 * journeys skip the login UI (which has its own dedicated spec). API-key mode. */
export async function signInViaStorage(page: Page, role: Role): Promise<void> {
  const c = CREDS[role];
  const session = {
    cred: { mode: 'apikey', token: c.apiKey },
    profile: { org_id: c.orgId, org_name: c.orgName, role: c.role, email: c.email },
  };
  await page.addInitScript(
    ([key, value]) => window.sessionStorage.setItem(key, value),
    [STORAGE_KEY, JSON.stringify(session)] as const,
  );
}

export const SESSION_STORAGE_KEY = STORAGE_KEY;
