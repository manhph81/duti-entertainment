// The shell on every width (projects desktop + phone of playwright.config.ts): the menu reaches each screen, old
// hash links of LINE messages / bookmarks still land on the right page.
import { expect, loaded, seen, test, title } from './fixtures';

test('menu → Kho giọng (cạnh bên trên máy tính, ngăn kéo trên điện thoại)', async ({ page }, info) => {
  await page.goto('/ui/videos');
  await loaded(page);
  if (info.project.name === 'phone') {
    await page.getByRole('button', { name: 'Ẩn / hiện menu' }).click();
    await expect(page.getByTestId('menu-drawer')).toBeVisible();
    await page.getByTestId('menu-drawer').getByText('Kho giọng', { exact: true }).click();
    await expect(page.getByTestId('menu-drawer')).toHaveCount(0);           // closes after the navigation
  } else {
    await seen(page, 'Kho giọng', { exact: true }).click();
  }
  await expect(page).toHaveURL(/\/ui\/voices$/);
  await expect(title(page, 'Kho giọng')).toBeVisible();
  await loaded(page);
});

test('link cũ dạng #/videos/0001 (tin LINE, bookmark) → trang job', async ({ page }) => {
  await page.goto('/ui/#/videos/0001');
  await expect(page).toHaveURL(/\/ui\/videos\/0001$/);
  await loaded(page);
  await expect(seen(page, /Thức trắng 1 đêm, não mất gì\?/)).toBeVisible();
});
