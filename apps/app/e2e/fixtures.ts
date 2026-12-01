// Every E2E test watches the page it drives: an uncaught error, a console error, an /api answer the app did not
// expect (5xx, or a 4xx not listed by the test) or an ErrorCard on screen fails the test — a screen that "opens" but
// shows "Không tải được…" is not a pass.
import { expect, test as base, type Page } from '@playwright/test';

export interface Watch {
  errors: string[];
  /** 4xx answers this test expects (e.g. a 404 of an unknown id): `GET /api/series/nope` → '/api/series/nope' */
  allow: (path: string | RegExp) => void;
}

// The browser logs a failed sub-resource (a thumbnail, an audio file not in the fixture data) as a console error:
// the /api ones are judged by their status below, the others are files of a sample job — not the app's fault.
const NOISE = [/Failed to load resource/i];

export const test = base.extend<{ watch: Watch }>({
  watch: [async ({ page }, use) => {
    const errors: string[] = [];
    const allowed: (string | RegExp)[] = [];
    page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
    page.on('console', (m) => {
      if (m.type() === 'error' && !NOISE.some((re) => re.test(m.text()))) errors.push(`console: ${m.text()}`);
    });
    page.on('response', (r) => {
      const url = new URL(r.url());
      if (!url.pathname.startsWith('/api/')) return;
      const s = r.status();
      const ok = s < 400 || (s < 500 && allowed.some((a) => (typeof a === 'string' ? url.pathname === a : a.test(url.pathname))));
      if (!ok) errors.push(`api: ${r.request().method()} ${url.pathname} → ${s}`);
    });
    await use({ errors, allow: (p) => allowed.push(p) });
    await expect(page.getByTestId('error-card'), 'ErrorCard trên màn').toHaveCount(0);
    expect(errors, 'lỗi trong trang / API').toEqual([]);
  }, { auto: true }],
});

export { expect };

/** A text the person can see: a screen may also hold a copy hidden by CSS (a wide table and a phone list of the same
 * rows, `md:` breakpoints) — the first match in the page may be the hidden one. */
export function seen(page: Page, text: string | RegExp, opts?: { exact?: boolean }) {
  return page.getByText(text, opts).filter({ visible: true }).first();
}

/** The page has its data: the profile pill of the top bar (GET /api/capabilities) and no skeleton left. */
export async function loaded(page: Page): Promise<void> {
  await expect(seen(page, /^(local|compose|hosted)$/)).toBeVisible();
  await expect(page.getByTestId('skeleton')).toHaveCount(0);
  await expect(page.getByTestId('skeleton-block')).toHaveCount(0);
}

/** The title of the top bar (nav.ts label): the heading of the screen. */
export function title(page: Page, text: string) {
  return page.getByRole('heading', { name: text, exact: true }).first();
}
