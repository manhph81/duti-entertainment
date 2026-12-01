// Tự đăng chọn lúc tạo (ADR-0036): the form → body, the job page line, the series (PB8) settings.
import {
  AUTO_OFF, autoPublishBody, autoPublishError, autoPublishLine, SERIES_AUTO_OFF, seriesAutoBody, seriesAutoError, togglePlatform,
} from '../publishAuto';

test('autoPublishError / autoPublishBody', () => {
  expect(autoPublishError(AUTO_OFF)).toBe('');
  expect(autoPublishBody(AUTO_OFF)).toBeNull();
  const on = { ...AUTO_OFF, on: true };
  expect(autoPublishBody(on)).toEqual({ platforms: ['youtube', 'facebook', 'tiktok'] });
  expect(autoPublishError({ ...on, platforms: [] })).toBe('Tự đăng: chọn ít nhất một nền tảng.');
  expect(autoPublishError({ ...on, scheduling: true, at: '' })).toBe('Tự đăng: chọn giờ hẹn.');
  expect(autoPublishBody({ ...on, platforms: ['tiktok', 'youtube'], youtube: 'unlisted', scheduling: true, at: '2026-12-07T19:00' }))
    .toEqual({ platforms: ['youtube', 'tiktok'], privacy: { youtube: 'unlisted' }, at: '2026-12-07T19:00' });
  expect(autoPublishBody({ ...on, platforms: ['facebook'], youtube: 'private' })).toEqual({ platforms: ['facebook'] });   // no YouTube → no privacy
  expect(togglePlatform(['youtube'], 'youtube')).toEqual([]);
  expect(togglePlatform([], 'tiktok')).toEqual(['tiktok']);
});

test('autoPublishLine: "Duyệt & đăng" only once the video is done and nobody approved it yet', () => {
  expect(autoPublishLine(undefined)).toBeNull();
  expect(autoPublishLine({ job: '0001', enabled: false, state: null })).toBeNull();
  const v = { job: '0001', enabled: true, state: 'waiting', platforms: ['youtube', 'tiktok'] };
  expect(autoPublishLine(v)).toMatchObject({ approve: false, text: expect.stringContaining('YouTube · TikTok') });
  expect(autoPublishLine({ ...v, state: 'awaiting_approval', done: true })).toMatchObject({ approve: true, tone: 'info' });
  expect(autoPublishLine({ ...v, done: true, approved_by: 'human' })).toMatchObject({ approve: false, tone: 'ok' });
  expect(autoPublishLine({ ...v, state: 'blocked', note: 'video 1920×1080' })).toMatchObject({ approve: false, tone: 'warn', text: expect.stringContaining('video 1920×1080') });
  expect(autoPublishLine({ ...v, state: 'started', at: '2026-12-07T19:00' })?.text).toContain('hẹn 2026-12-07 19:00');
});

test('series: PB8 settings from the create form', () => {
  expect(seriesAutoError(SERIES_AUTO_OFF)).toBe('');
  const on = { ...SERIES_AUTO_OFF, on: true };
  expect(seriesAutoError(on)).toBe('Tự đăng các tập: tick ô cho phép tự đăng (đã đọc checklist).');
  expect(seriesAutoError({ ...on, confirmed: true, interval_h: '0.2' })).toBe('Tự đăng các tập: cách nhau 0.5–48 giờ.');
  expect(seriesAutoError({ ...on, confirmed: true, platforms: [] })).toBe('Tự đăng các tập: chọn ít nhất một nền tảng.');
  expect(seriesAutoBody({ ...on, confirmed: true, platforms: ['facebook'] })).toEqual({
    auto: true, platforms: ['facebook'], interval_h: 3, when: 'all_done', playlist: true, confirmed: true, start: null,
  });
});
