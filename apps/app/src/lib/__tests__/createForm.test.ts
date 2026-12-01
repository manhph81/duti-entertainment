import type { ChannelsResponse } from '@/api/types';

import { applyChannel, channelOf, channelOptions, checkValues, dropMissingTrack, EMPTY, englishVideo, KOKORO_VOICES, longEstimate, toBody, voicesOf } from '../createForm';

const data: ChannelsResponse = {
  default: 'main',
  channels: [
    { id: 'main', name: 'Kênh chính', defaults: { audience: 'Gen Z', duration_s: 45, music_track: 'lofi.mp3', auto_approve: true } },
    { id: 'kids', name: 'Thiếu nhi', defaults: { audience: 'Trẻ em', music: 'ai' } },
    { id: 'wip', name: 'Đang làm', draft: true },
    { id: 'bad', error: 'channel.json hỏng' },
  ],
};

test('channelOf: the picked one, the default when none, never a draft', () => {
  expect(channelOf(data, '')?.id).toBe('main');
  expect(channelOf(data, 'kids')?.id).toBe('kids');
  expect(channelOf(data, 'wip')).toBeNull();
  expect(channelOptions(data).map((o) => [o.value, o.label, !!(o as { disabled?: boolean }).disabled])).toEqual([
    ['', 'Mặc định (Kênh chính)', false], ['main', 'Kênh chính', false], ['kids', 'Thiếu nhi', false], ['wip', 'Đang làm — nháp, chưa dùng được', true],
  ]);
});

test('applyChannel: pre-fills, keeps fields changed by hand, clears what the previous channel filled', () => {
  const a = applyChannel(EMPTY, data, '', new Set(), new Set());
  expect(a.values).toMatchObject({ audience: 'Gen Z', duration: '45', music: 'track', music_track: 'lofi.mp3', auto_approve: true });
  const touched = new Set(['audience']);
  const b = applyChannel({ ...a.values, audience: 'Của tôi' }, data, 'kids', touched, a.filled);
  expect(b.values).toMatchObject({ channel: 'kids', audience: 'Của tôi', duration: '60', music: 'ai', music_track: '', auto_approve: false });
});

test('toBody: like readForm of the old form', () => {
  expect(toBody({ ...EMPTY, topic: '  Ngủ  ', duration: '45', music: 'track', music_track: 'lofi.mp3', voice: 'Bình', auto_approve: true })).toEqual({
    topic: 'Ngủ', audience: null, duration: 45, character: null, channel: null, music: null, music_track: 'lofi.mp3',
    engine: null, model: null, claude_model: null, voice: 'Bình', auto_approve: true,
  });
  expect(toBody({ ...EMPTY, topic: 'abc', music: 'ai', music_track: 'x', duration: '' })).toMatchObject({ music: 'ai', music_track: null, duration: null });
});

test('dropMissingTrack: a channel track gone from the library → ask at the music step (was a 404 "Not Found" on submit)', () => {
  const v = { ...EMPTY, topic: 'abc', music: 'track' as const, music_track: 'lofi.mp3' };
  expect(dropMissingTrack(v, undefined)).toBeNull();                       // library not loaded yet: wait
  expect(dropMissingTrack(v, ['lofi.mp3', 'x.wav'])).toBeNull();
  expect(dropMissingTrack({ ...v, music: 'ai' }, [])).toBeNull();
  const r = dropMissingTrack(v, []);
  expect(r?.gone).toBe('lofi.mp3');
  expect(toBody(r!.values)).toMatchObject({ music: null, music_track: null });
});

test('checkValues: topic ≥ 3 characters, length 15–180', () => {
  expect(checkValues({ ...EMPTY, topic: 'ab' })).toBe('Chủ đề cần ít nhất 3 ký tự.');
  expect(checkValues({ ...EMPTY, topic: 'abc', duration: '5' })).toBe('Độ dài 15–180 giây.');
  expect(checkValues({ ...EMPTY, topic: 'abc' })).toBe('');
});

test('checkValues: only a single story runs past 180 s, up to 720 (ADR-0050)', () => {
  expect(checkValues({ ...EMPTY, topic: 'abc', duration: '181' })).toBe('Độ dài 15–180 giây.');
  expect(checkValues({ ...EMPTY, topic: 'abc', kind: 'animation', cast: ['a', 'b'], duration: '600' })).toBe('Độ dài 15–180 giây.');
  expect(checkValues({ ...EMPTY, topic: 'abc', kind: 'story', duration: '720' })).toBe('');
  expect(checkValues({ ...EMPTY, topic: 'abc', kind: 'story', duration: '721' })).toBe('Độ dài 15–720 giây (truyện dài tối đa 12 phút).');
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'story', duration: '600' })).toMatchObject({ mode: 'story', duration: 600 });
});

test('longEstimate: pictures, machine hours and where it is posted — nothing for a Short', () => {
  expect(longEstimate(180)).toBe('');
  expect(longEstimate(Number.NaN)).toBe('');
  const ten = longEstimate(600);
  expect(ten).toContain('≈ 34 ảnh AI · ≈ 2.8–4 giờ tạo ảnh');
  expect(ten).toContain('≈ 2850 âm tiết lời đọc');
  expect(ten).not.toContain('TikTok');
  expect(longEstimate(720)).toContain('≈ 40 ảnh AI');
  expect(longEstimate(720)).toContain('TikTok chỉ nhận ≤ 10 phút');
});

test('voicesOf: voices grouped across VieNeu-TTS, ZeroTTS and Kokoro · English', () => {
  const res = voicesOf({
    tts: { provider: 'vieneu' },
    lists: {
      vieneu: { voices: [{ id: 'binh' }, { id: 'lan', label: 'Lan (nữ)' }] },
      zerotts: { voices: [{ id: 'zero_a', label: 'Zero A' }] },
    },
  });
  expect(res.slice(0, 3)).toEqual([
    { id: 'binh', label: 'binh', group: 'VieNeu-TTS', provider: 'vieneu' },
    { id: 'lan', label: 'Lan (nữ)', group: 'VieNeu-TTS', provider: 'vieneu' },
    { id: 'zero_a', label: 'Zero A', group: 'ZeroTTS', provider: 'zerotts' },
  ]);
  expect(res.slice(3)).toEqual(KOKORO_VOICES.map((v) => ({ ...v, group: 'Kokoro · English', provider: 'kokoro' })));
  expect(voicesOf(undefined)).toEqual(KOKORO_VOICES.map((v) => ({ ...v, group: 'Kokoro · English', provider: 'kokoro' })));
});


test('toBody: Loại video (ADR-0043) — facts as before, story adds mode, animation sends only what a cartoon uses', () => {
  expect(toBody({ ...EMPTY, topic: 'abc' })).not.toHaveProperty('mode');
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'story' }).mode).toBe('story');
  const cartoon = toBody({ ...EMPTY, topic: 'abc', kind: 'animation', cast: ['a', 'b'], aspect: '16:9', voice: 'x', character: 'y', music: 'ai' });
  expect(cartoon).toMatchObject({ pipeline: 'animation', cast: ['a', 'b'], aspect: '16:9' });
  expect(cartoon).not.toHaveProperty('voice');
  expect(cartoon).not.toHaveProperty('character');
  expect(cartoon).not.toHaveProperty('music');
  expect(checkValues({ ...EMPTY, topic: 'abc', kind: 'animation', cast: ['a'] })).toBe('Hoạt hình 2D: chọn 2–4 nhân vật.');
  expect(checkValues({ ...EMPTY, topic: 'ab', kind: 'story' })).toBe('Ý tưởng truyện cần ít nhất 3 ký tự.');
  expect(cartoon).not.toHaveProperty('mode');                                       // Giải mã: as before
  // ADR-0053 K4: the kind of a cartoon for children
  const lesson = toBody({ ...EMPTY, topic: 'abc', kind: 'animation', cast: ['a', 'b'], anim_mode: 'lesson', lesson_kind: 'math' });
  expect(lesson).toMatchObject({ pipeline: 'animation', mode: 'lesson', lesson_kind: 'math' });
  const values = toBody({ ...EMPTY, topic: 'abc', kind: 'animation', cast: ['a', 'b'], anim_mode: 'values' });
  expect(values).toMatchObject({ mode: 'values' });
  expect(values).not.toHaveProperty('lesson_kind');
  expect(toBody({ ...EMPTY, topic: 'abc', anim_mode: 'lesson' })).not.toHaveProperty('mode');   // not a cartoon: ignored
});

test('Ngôn ngữ (ADR-0049): language en only for a story, a Kokoro voice only with English, words in the estimate', () => {
  expect(EMPTY.language).toBe('vi');
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'story' })).not.toHaveProperty('language');
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'story', language: 'en', voice: 'am_michael' })).toMatchObject({ mode: 'story', language: 'en', voice: 'am_michael' });
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'facts', language: 'en' })).not.toHaveProperty('language');
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'story', language: 'en', voice: 'Bình' }).voice).toBeNull();   // a VieNeu voice
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'story', voice: 'af_heart' }).voice).toBeNull();               // Kokoro, Vietnamese
  expect(englishVideo({ kind: 'story', language: 'en' })).toBe(true);
  expect(englishVideo({ kind: 'facts', language: 'en' })).toBe(false);
  expect(voicesOf(undefined, 'en')).toEqual(KOKORO_VOICES.map((v) => ({ ...v, group: 'Kokoro · English', provider: 'kokoro' })));
  expect(KOKORO_VOICES.map((v) => v.id).slice(0, 6)).toEqual(['af_heart', 'af_bella', 'am_michael', 'am_adam', 'bf_emma', 'bm_george']);
  expect(longEstimate(600, 4.75, 'en')).toContain('≈ 1500 từ tiếng Anh lời đọc');
  expect(longEstimate(600, 4.75, 'en')).not.toContain('âm tiết');
  expect(longEstimate(180, 4.75, 'en')).toBe('');
});

test('sườn kịch bản & nhân vật (ADR-0048): sent only when typed, ≤ 12000, never for a cartoon', () => {
  expect(toBody({ ...EMPTY, topic: 'abc' })).not.toHaveProperty('outline');
  expect(toBody({ ...EMPTY, topic: 'abc', outline: '   ' })).not.toHaveProperty('outline');
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'story', outline: 'Nhân vật:\n- Tùng' })).toMatchObject({ mode: 'story', outline: 'Nhân vật:\n- Tùng' });
  expect(toBody({ ...EMPTY, topic: 'abc', kind: 'animation', cast: ['a', 'b'], outline: 'x' })).not.toHaveProperty('outline');
  expect(checkValues({ ...EMPTY, topic: 'abc', outline: 'x'.repeat(12000) })).toBe('');
  expect(checkValues({ ...EMPTY, topic: 'abc', outline: 'x'.repeat(12001) })).toBe('Sườn kịch bản tối đa 12000 ký tự (đang có 12001).');
  expect(checkValues({ ...EMPTY, topic: 'abc', kind: 'animation', cast: ['a', 'b'], outline: 'x'.repeat(12001) })).toBe('');
});

test('Ngôn ngữ (ADR-0062): a cartoon can be English too: each character reads with its Kokoro voice, no voice of the job', () => {
  const cartoon = { ...EMPTY, topic: 'Why do cats purr?', kind: 'animation' as const, cast: ['niblet', 'biscuit'] };
  expect(englishVideo({ kind: 'animation', language: 'en' })).toBe(true);
  expect(toBody({ ...cartoon, language: 'en' })).toMatchObject({ pipeline: 'animation', language: 'en' });
  expect(toBody(cartoon)).not.toHaveProperty('language');                          // Vietnamese: the body as before
  expect(toBody({ ...cartoon, language: 'en' })).not.toHaveProperty('voice');
  expect(KOKORO_VOICES.map((v) => v.id)).toContain('am_puck');                       // one voice per character
});
