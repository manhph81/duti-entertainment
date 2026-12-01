// P-8: each screen of the old ui/ (apps/app/COVERAGE.md UI-001…018) opens on the web from its own address (a
// bookmark / a LINE link / F5), loads its data from the real API and shows no error.
import { expect, loaded, seen, test, title } from './fixtures';

// [COVERAGE id, address, title of the top bar, something of the screen's own data]
const SCREENS: [string, string, string, RegExp][] = [
  ['UI-001', '/ui/dashboard', 'Bảng điều khiển', /Thức trắng 1 đêm, não mất gì\?/],
  ['UI-002', '/ui/create', 'Tạo video', /Tạo video mới/],
  ['UI-003', '/ui/series', 'Series', /Series/],
  ['UI-004', '/ui/characters', 'Nhân vật', /Nhân vật/],
  ['UI-005', '/ui/channels', 'Kênh', /Kênh/],
  ['UI-006', '/ui/beat', 'Tách beat', /Tách beat/],
  ['UI-007', '/ui/game', 'Duti Paint (game)', /Duti Paint/],
  ['UI-008', '/ui/videos', 'Video của tôi', /Thức trắng 1 đêm, não mất gì\?/],
  ['UI-009', '/ui/queue', 'Hàng đợi & lịch sử', /0001/],
  ['UI-010', '/ui/voices', 'Kho giọng', /giọng/i],
  ['UI-011', '/ui/music', 'Thư viện nhạc', /nhạc/i],
  ['UI-012', '/ui/system', 'Trạng thái & cấu hình', /Tính năng của bản/],
  ['UI-013', '/ui/publish-setup', 'Hướng dẫn tạo app đăng bài', /YouTube/],
  ['UI-015', '/ui/videos/0001', 'Video của tôi', /Thức trắng 1 đêm, não mất gì\?/],
  ['UI-018', '/ui/anim', 'Làm hoạt hình 2D', /hoạt hình/i],
  // detail pages with data the repo ships (library/)
  ['UI-004', '/ui/characters/an-kinh-den', 'Nhân vật', /An/],
  ['UI-005', '/ui/channels/tre-em', 'Kênh', /tre-em|Trẻ em/i],
];

for (const [id, path, name, own] of SCREENS) {
  test(`${id} ${path} mở thẳng từ địa chỉ, có dữ liệu, không lỗi`, async ({ page }) => {
    await page.goto(path);
    await expect(title(page, name)).toBeVisible();
    await loaded(page);
    await expect(seen(page, own)).toBeVisible();
  });
}

test('UI-015 trang job (route động [id]) vẫn đúng sau F5', async ({ page }) => {
  await page.goto('/ui/videos/0001');
  await loaded(page);
  await page.reload();
  await loaded(page);
  await expect(seen(page, /Thức trắng 1 đêm, não mất gì\?/)).toBeVisible();
});

test('UI-016 game Duti Paint: trang HTML riêng trong sandbox CSP, cùng địa chỉ cũ', async ({ request }) => {
  const r = await request.get('/ui/duti_pain.html');
  expect(r.status()).toBe(200);
  expect(r.headers()['content-security-policy'] ?? '').toContain('sandbox');
});

test('địa chỉ lạ → trang không tìm thấy của app', async ({ page }) => {
  const r = await page.goto('/ui/khong-co-trang-nay');
  expect(r?.status()).toBe(404);
});
