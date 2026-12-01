// Main flows end to end against the real API (the orchestrator engine is a stub: a new job waits in the queue, no
// model, no render, no post — tools/app_e2e_server.py).
import { expect, loaded, seen, test } from './fixtures';

test('Tạo video → trang job mới, job nằm trong Video của tôi và Hàng đợi', async ({ page }) => {
  const topic = `E2E ${Date.now()}: vì sao mèo thích hộp giấy?`;
  await page.goto('/ui/create');
  await loaded(page);
  await page.getByTestId('topic').fill(topic);
  await page.getByTestId('duration').fill('45');
  await page.getByTestId('create-submit').click();

  await expect(page).toHaveURL(/\/ui\/videos\/\d{4}$/);
  const job = page.url().split('/').pop() ?? '';
  expect(job).not.toBe('0001');
  await loaded(page);
  await expect(seen(page, topic)).toBeVisible();

  await page.goto('/ui/videos');
  await loaded(page);
  await expect(seen(page, topic)).toBeVisible();
  await page.goto('/ui/queue');
  await loaded(page);
  await expect(seen(page, job)).toBeVisible();
});

test('Tạo video có sườn kịch bản & nhân vật (ADR-0048) → trang job hiện sườn ở bước Brief', async ({ page }) => {
  const topic = `E2E ${Date.now()}: shipper giao nhầm bánh cưới`;
  const sketch = 'Nhân vật:\n- Tùng (24 tuổi): shipper, thật thà.\n- Vy (22 tuổi): tiểu thư, lanh lợi.\nKết: Vy huỷ cưới.';
  await page.goto('/ui/create');
  await loaded(page);
  await page.getByTestId('topic').fill(topic);
  await page.getByTestId('create-outline-text').fill(sketch);
  await page.getByTestId('create-submit').click();

  await expect(page).toHaveURL(/\/ui\/videos\/\d{4}$/);
  await page.goto(`${page.url()}?step=intake`);
  await loaded(page);
  await expect(page.getByTestId('job-outline')).toHaveText(sketch);
});

test('Tạo video: chủ đề trống bị chặn ngay trên form, không gọi API', async ({ page }) => {
  let posted = false;
  page.on('request', (r) => { if (r.method() === 'POST' && new URL(r.url()).pathname === '/api/jobs') posted = true; });
  await page.goto('/ui/create');
  await loaded(page);
  await page.getByTestId('create-submit').click();
  await expect(page).toHaveURL(/\/ui\/create$/);
  expect(posted).toBe(false);
});

test('Video của tôi → bấm job → trang job; quay lại danh sách', async ({ page }) => {
  await page.goto('/ui/videos');
  await loaded(page);
  await seen(page, /Thức trắng 1 đêm, não mất gì\?/).click();
  await expect(page).toHaveURL(/\/ui\/videos\/0001$/);
  await loaded(page);
  await page.goBack();
  await expect(page).toHaveURL(/\/ui\/videos$/);
});
