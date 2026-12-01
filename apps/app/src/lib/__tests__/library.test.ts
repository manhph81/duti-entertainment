// Kho giọng · Thư viện nhạc · Kênh · Nhân vật · tài khoản đăng bài · Trạng thái (U2 libs)
import type { CharacterSummary, ChannelSummary, EngineCatalog, JobCard, PublishAccounts } from '@/api/types';

import { accountState, envSuffix, loginChanged, loginOver } from '../accounts';
import { checkChannel, defaultsOf, formOf, learningOf, profileOf, ready } from '../channel';
import { checkNewCharacter, coverOf, editBody, editValuesOf, steps, trainPct } from '../character';
import { clockSeconds, cutJobs, musicUseParams, suggestFields } from '../music';
import { creativeBody, creativeForm, effectiveLine, publicRows, publicSaved, serviceState } from '../system';
import { isCurrent, voiceOptions } from '../voices';

test('voices: the voice in use, options of one engine', () => {
  expect(isCurrent({ provider: '', voice: 'Ngọc' }, 'vieneu', 'Ngọc')).toBe(true);
  expect(isCurrent({ provider: 'zerotts', voice: 'Ngọc' }, 'vieneu', 'Ngọc')).toBe(false);
  expect(voiceOptions({ vieneu: { voices: [{ id: 'a', label: 'A' }, { id: 'b', label: 'b' }] } } as never, 'vieneu'))
    .toEqual([{ value: 'a', label: 'a — A' }, { value: 'b', label: 'b' }]);
  expect(voiceOptions({}, 'zerotts')).toEqual([]);
});

test('voices: Kokoro (English, ADR-0049) — a fixed list, in use = tts.en.voice (default af_heart)', () => {
  expect(voiceOptions({}, 'kokoro').map((o) => o.value).slice(0, 6)).toEqual(['af_heart', 'af_bella', 'am_michael', 'am_adam', 'bf_emma', 'bm_george']);
  expect(voiceOptions({}, 'kokoro').map((o) => o.value)).toContain('bm_lewis');               // ADR-0062: one per cartoon character
  expect(voiceOptions({}, 'kokoro')[2]).toEqual({ value: 'am_michael', label: 'am_michael — nam, Mỹ' });
  expect(isCurrent({ provider: 'vieneu', voice: 'Ngọc' }, 'kokoro', 'af_heart')).toBe(true);
  expect(isCurrent({ provider: 'vieneu', voice: 'Ngọc', en: { voice: 'bm_george' } }, 'kokoro', 'bm_george')).toBe(true);
  expect(isCurrent({ provider: 'vieneu', voice: 'Ngọc', en: { voice: 'bm_george' } }, 'kokoro', 'af_heart')).toBe(false);
  expect(isCurrent({ provider: 'vieneu', voice: 'af_heart' }, 'vieneu', 'af_heart')).toBe(true);           // engines apart
});

test('music: jobs that can take a track, times, suggestion fields', () => {
  const jobs = [{ id: '1', view: 'running' }, { id: '2', view: 'done' }, { id: '3', view: 'cancelled' }] as JobCard[];
  expect(cutJobs(jobs).map((j) => j.id)).toEqual(['2']);
  expect(clockSeconds('0:45')).toBe(45);
  expect(clockSeconds('1:05.5')).toBe(65.5);
  expect(clockSeconds('45')).toBe(45);
  expect(clockSeconds('abc')).toBeNull();
  expect(clockSeconds(' ')).toBeNull();
  expect(suggestFields({ from_s: 65, length_s: 44.6 } as never)).toEqual({ start: '1:05', length: '45' });
  expect(musicUseParams('0001', 'a.mp3', ' 0:10 ', '')).toEqual({ job: '0001', name: 'a.mp3', start: '0:10', length: '' });
});

test('channel: form ↔ profile, defaults, check, learnings', () => {
  const c: ChannelSummary = { id: 'main', name: 'Chính', audience: 'Gen Z', voice: { tone: 'vui vẻ', words_use: ['a', 'b'] }, hashtags: ['#ngu'],
    defaults: { duration_s: 45, music_track: 'lofi.mp3', auto_approve: true } } as ChannelSummary;
  const f = formOf(c);
  expect(f).toMatchObject({ words_use: 'a\nb', hashtags: '#ngu', d_duration_s: '45', d_music: 'track:lofi.mp3', d_auto_approve: true });
  expect(defaultsOf({ ...f, d_duration_s: '500' })).toEqual({ music: 'library', music_track: 'lofi.mp3', auto_approve: true });
  expect(profileOf({ ...f, hashtags: 'Ngu, ##SucKhoe' }).hashtags).toEqual(['#ngu', '#suckhoe']);
  expect(checkChannel({ ...f, tone: 'ab' })).toMatch(/Giọng điệu/);
  expect(checkChannel(f)).toBeNull();
  expect(ready(c)).toBe(true);
  expect(ready({ ...c, draft: true })).toBe(false);
  expect(learningOf('## 2026-12-01 · #0003 · t\n- a\n\n- b')).toEqual({ head: '2026-12-01 · #0003 · t', items: ['a', 'b'] });
  // Dành cho trẻ em (ADR-0053 K5): kept through the form, only written when on
  expect(f.made_for_kids).toBe(false);
  expect(profileOf(f)).not.toHaveProperty('made_for_kids');
  expect(profileOf(formOf({ ...c, made_for_kids: true })).made_for_kids).toBe(true);
});

test('character: steps, cover, train %, forms', () => {
  const c = { id: 'an', name: 'An', ref: 'ref.png', dataset: 4, images: [{ name: 'ref.png', mtime: 5 }], train: { min_images: 10, last_step: 50, steps_total: 200 } } as CharacterSummary;
  expect(steps(c).map((s) => [s.label, s.done, s.hint])).toEqual([
    ['Ảnh ref', true, 'ref.png'], ['Dataset', false, '4 ảnh (cần ≥ 10)'], ['Train', true, 'bước 50/200'], ['LoRA', false, 'chưa export'],
  ]);
  expect(coverOf(c)).toEqual({ name: 'ref.png', mtime: 5 });
  expect(coverOf({ id: 'x' } as CharacterSummary)).toBeNull();
  expect(trainPct(c)).toBe(25);
  expect(checkNewCharacter({ id: 'A', name: 'x', description: 'xxxxxxxxxx', identity: '', seed: '' })).toMatch(/Mã thư mục/);
  expect(checkNewCharacter({ id: 'an', name: 'An', description: 'ngắn', identity: '', seed: '' })).toMatch(/Mô tả/);
  expect(editBody(editValuesOf(c))).toMatchObject({ name: 'An', seed: 4, strength: 0, lora_scale: 1 });
});

test('accounts: state line, login finished, env suffix', () => {
  const data = { platforms: { youtube: { connected: false } }, studio: { youtube: { connected: true, account: { name: 'Studio' } } } } as unknown as PublishAccounts;
  expect(accountState('youtube', { connected: true, account: { name: 'Kênh A' } } as never, data, 'a')).toEqual(['✓ Kênh A', 'ok']);
  expect(accountState('youtube', { connected: false } as never, data, '')).toEqual(['chưa kết nối', 'muted']);
  expect(accountState('youtube', { connected: false } as never, data, 'a')[0]).toMatch(/tài khoản chung: Studio/);
  expect(loginChanged({ connected: false } as never, { connected: true } as never)).toBe(true);
  expect(loginChanged({ connected: false } as never, { connected: false } as never)).toBe(false);
  expect(envSuffix('tre-em')).toBe('TRE_EM');
  const w = { p: 'youtube', before: data, until: 100 };
  expect(loginOver(w, data, 50)).toBeNull();
  expect(loginOver(w, data, 150)).toBe('timeout');
  expect(loginOver(w, { ...data, platforms: { youtube: { connected: true } } } as never, 50)).toBe('changed');
});

test('system: services, engine defaults form → body, public address rows', () => {
  expect(serviceState({ state: 'up' } as never)).toEqual(['Đang chạy', 'emerald']);
  expect(serviceState({ state: 'failed' } as never)).toEqual(['Lỗi', 'red']);
  const cat = { local: { sources: [] }, default: { local_model: 'qwen3:8b', creative: { engine: 'local', model: 'm', fallback_models: ['f1'], stages: { script: { model: 'big' } } } } } as unknown as EngineCatalog;
  const f = creativeForm(cat);
  expect(f.base).toEqual({ engine: 'local', model: 'm', claude_model: '' });
  expect(f.fallbacks).toEqual(['f1']);
  expect(creativeBody(f)).toEqual({ engine: 'local', model: 'm', claude_model: '', stages: { script: { model: 'big' } }, fallback_models: ['f1'] });
  expect(effectiveLine({ engine: 'local', model: 'api:acc:google/gemini-3', source: 'config', model_source: 'bước' })).toBe('→ Local-AI · gemini-3 (theo config · model theo bước)');
  expect(effectiveLine(undefined)).toBe('');
  const rows = publicRows({ url: 'https://x.dev', up: false, port: 8081, webhook: 'https://x.dev/line/webhook' } as never, true, { matches: true, active: false } as never);
  expect(rows.map((r) => [r.label, r.tone ?? ''])).toEqual([
    ['Địa chỉ', ''], ['Kết nối', 'bad'], ['Webhook URL', ''], ['LINE', 'ok'], ['Webhook trên LINE', 'ok'], ['Use webhook', 'bad'],
  ]);
  expect(publicRows(null, true, null)).toEqual([]);
  expect(publicSaved({ url: '' } as never)).toEqual(['Đã xoá địa chỉ public.', 'success']);
  expect(publicSaved({ url: 'https://x', up: false } as never)[1]).toBe('warn');
});
