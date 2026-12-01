import type { PostCheck } from '@/api/types';

import {
  canPost, cancelText, checkBody, checklistDone, keepExtras, NEW_PLAYLIST, playlistEdits, playlistValue, postConfirm, postParams, waiting, type PublishPick,
} from '../publish';

const res: PostCheck = {
  job: '0007', release: 2, checklist: ['nhãn AI', 'nguồn nhạc'],
  posts: { youtube: { ok: true, post: { text: 't', privacy: 'unlisted' } }, tiktok: { ok: false, blocks: ['chưa kết nối'] } },
  history: [], accounts: {}, defaults: { platforms: ['youtube'], caption: 1, tiktok_mode: 'inbox' },
};
const pick: PublishPick = { to: ['youtube'], caption: 2, privacy: {}, edits: {}, at: '', scheduling: false, again: false };

test('canPost: a platform picked, nothing blocking, every picked one ok, a time when scheduling', () => {
  expect(canPost(res, pick)).toBe(true);
  expect(canPost(res, { ...pick, to: ['youtube', 'tiktok'] })).toBe(false);
  expect(canPost(res, { ...pick, to: [] })).toBe(false);
  expect(canPost(res, { ...pick, scheduling: true })).toBe(false);
  expect(canPost({ ...res, blocks: ['x'] }, pick)).toBe(false);
});

test('checklist ticks and posts still moving', () => {
  expect(checklistDone(res, [true])).toBe(false);
  expect(checklistDone(res, [true, true])).toBe(true);
  expect(checklistDone({ ...res, checklist: [] }, [])).toBe(true);
  expect(waiting([{ id: 'p1', platform: 'tiktok', state: 'inbox' }])).toBe(true);
  expect(waiting([{ id: 'p1', platform: 'tiktok', state: 'published' }])).toBe(false);
});

test('another caption keeps the YouTube thumbnail / playlist only; playlist choice → edits', () => {
  expect(keepExtras({ youtube: { title: 'a', text: 'b', thumbnail: 's02' }, tiktok: { text: 'c' } })).toEqual({ youtube: { thumbnail: 's02' } });
  expect(keepExtras({ youtube: { title: 'a' } })).toEqual({});
  const lists = [{ id: 'PL1', title: 'Giấc ngủ' }];
  const e = playlistEdits({ youtube: { title: 'x', playlist_new: '' } }, 'PL1', lists);
  expect(e).toEqual({ youtube: { title: 'x', playlist_id: 'PL1', playlist_title: 'Giấc ngủ' } });
  expect(playlistValue(e)).toBe('PL1');
  expect(playlistValue(playlistEdits(e, NEW_PLAYLIST, lists))).toBe(NEW_PLAYLIST);
  expect(playlistEdits(e, '', lists)).toEqual({ youtube: { title: 'x' } });
});

test('body, task params and confirm text', () => {
  const p = { ...pick, at: '2026-12-07T19:00', scheduling: true, privacy: { youtube: 'public' } };
  expect(checkBody(p, true)).toEqual({ to: ['youtube'], caption: 2, privacy: { youtube: 'public' }, edits: {}, at: '2026-12-07T19:00', again: false, confirmed: true });
  expect(postParams('0007', p)).toEqual({ job: '0007', to: 'youtube', confirmed: '1', caption: '2', privacy: { youtube: 'public' }, at: '2026-12-07T19:00' });
  const c = postConfirm('0007', res, { ...p, to: ['youtube', 'tiktok'] }, new Date(2026, 11, 6, 19, 0));
  expect(c.title).toBe('Đăng #0007?');
  expect(c.confirmLabel).toBe('Hẹn đăng');
  expect(c.text).toBe('• YouTube Shorts — Không công khai\n• TikTok — vào hộp nháp, bấm đăng trong app\nHẹn: Thứ Hai, 07/12/2026 · 19:00 (còn 1 ngày)\n\nBài đăng ra ngoài — studio không tự rút lại được.');
  expect(cancelText('facebook')).toMatch(/Facebook/);
});
