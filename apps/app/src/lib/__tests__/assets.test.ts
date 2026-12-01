import type { AssetStatus, SceneRow } from '@/api/types';

import { assetNow, assetPlan, imageChoices, imageMinutes, imageParams, ownImages, perImage, sceneState, targetVoice, voiceConfirm } from '../assets';

const st: AssetStatus = {
  voice: { total: 4, ok: ['a', 'b'], stale: ['c'], missing: ['d'], provider: 'vieneu', voice: 'Ngọc', source: 'job', character_voice: null, config_voice: 'Minh' },
  images: { total: 3, ok: ['s01'], stale: ['s02'], missing: ['s03'], text_cards: 1, character: null },
  music: { file: null, default_source: 'file' },
  image_s: 120,
};
const scenes = (['s01', 's02', 's03', 's04'] as const).map((id, i) => ({ id, start_s: 0, end_s: 1, visual_type: i === 3 ? 'text_card' : 'ai_image', description: `d${id}` })) as SceneRow[];

test('image minutes from the measured time, else 5 minutes a picture', () => {
  expect(imageMinutes(3, st)).toBe(6);
  expect(imageMinutes(0, st)).toBe(0);
  expect(imageMinutes(2, {})).toBe(10);
  expect(perImage(st)).toBe('~2 phút/ảnh');
  expect(perImage({ image_s: 40 })).toBe('~40 giây/ảnh');
});

test('scene states, default picks and task params', () => {
  expect(['s01', 's02', 's03', 's09'].map((id) => sceneState(st, id))).toEqual(['ok', 'stale', 'missing', '']);
  const { ai, todo } = imageChoices(st, scenes);
  expect(ai.map((x) => x.id)).toEqual(['s01', 's02', 's03']);
  expect(todo).toEqual(['s02', 's03']);
  expect(imageParams(st, ['s01', 's03'])).toEqual({ scenes: 's03', redo: 's01', no_images: '', pick: { todo: 1, redo: 1 } });
  expect(imageParams(st, [])).toMatchObject({ scenes: '', redo: '', no_images: '1' });
});

test('targetVoice / voiceConfirm: @default goes back to the character or config voice', () => {
  const v = st.voice!;
  expect(targetVoice(v, '')).toBe('Ngọc');
  expect(targetVoice(v, '@default')).toBe('Minh');
  expect(voiceConfirm(v, '', false)).toBe('');
  expect(voiceConfirm(v, 'Ngọc', false)).toBe('');
  expect(voiceConfirm(v, 'Lan', true)).toMatch(/^Đổi giọng Ngọc → Lan cho job này: đọc lại cả 4 đoạn\.\n.*\nJob đã phát hành/);
});

test('assetPlan says what the button will do', () => {
  expect(assetPlan(st, { pick: { todo: 2, redo: 0 } })).toBe('Bấm nút sẽ: đọc 2 đoạn giọng · vẽ 2 ảnh (~4 phút) · tạo nhạc: nhạc có sẵn (theo config).');
  expect(assetPlan(st, { only: 'tts', voice: 'Lan' })).toBe('Bấm nút sẽ: đọc lại 4 đoạn bằng giọng Lan (Dựng · Render · Caption thành chưa làm) · nhạc giữ nguyên.');
  expect(assetPlan(st, { only: 'images', pick: { todo: 1, redo: 0 } })).toBe('Bấm nút sẽ: vẽ 1 ảnh (~2 phút) · 1 ảnh còn thiếu để lần sau · nhạc giữ nguyên.');
  expect(assetPlan(st, { only: 'music', music: 'skip' })).toBe('Bấm nút sẽ: bỏ qua nhạc.');
  expect(assetPlan({ error: 'x' })).toBe('');
});

test('assetNow rows', () => {
  const rows = assetNow(st);
  expect(rows.map((r) => [r.key, r.ok])).toEqual([['voice', false], ['images', false], ['music', false]]);
  expect(rows[0]!.main).toBe('2/4 đoạn có giọng · 1 cần đọc lại (c) · 1 chưa có (d)');
  expect(rows[0]!.sub).toBe('vieneu · Ngọc — giọng riêng job này');
  expect(rows[2]!.sub).toBe('Tạo lúc này sẽ theo config: nhạc có sẵn (thư viện)');
});

test('ownImages (ADR-0050): scenes reusing an earlier picture are not counted or drawn', () => {
  const im = { total: 2, ok: ['s01', 's02'], stale: [], missing: ['s03', 's04'], reused: ['s02', 's04'] };
  expect(ownImages(im)).toMatchObject({ ok: ['s01'], missing: ['s03'], stale: [] });
  const now = assetNow({ ...st, images: { ...im, text_cards: 0, character: null } });
  expect(now.find((x) => x.key === 'images')?.main).toBe('1/2 cảnh có ảnh · 2 cảnh dùng lại ảnh · 1 chưa có (s03)');
  expect(assetPlan({ ...st, images: { ...im, text_cards: 0, character: null } }, { only: 'images' })).toContain('vẽ 1 ảnh');
});
