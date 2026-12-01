import type { BeatItem, JobCard, ScriptSection } from '@/api/types';

import {
  beatUsable, changedLines, checkDub, cleanStory, dubBeats, dubCards, cardsKnowPipeline, DUB_EMPTY, isYoutubeLink, lineRows, loopsFor,
  minutesText, storyStats, titleOf, toDubBody, withNarrations, type DubValues,
} from '../dub';
import { AUTO_OFF } from '../publishAuto';

const STORY = '# Cô dâu bỏ trốn\n\nAnh **ấy** đi rồi. Cô khóc!\n\n\n\n- Hai giờ sáng, cô gọi lại.';
const ok: DubValues = { ...DUB_EMPTY, topic: 'Cô dâu bỏ trốn', story: STORY, link: 'https://youtu.be/dQw4w9WgXcQ', licence: 'mine' };

test('cleanStory: markdown markers out, at most one empty line, like libs/contracts/dub.py clean_story', () => {
  expect(cleanStory(STORY)).toBe('Cô dâu bỏ trốn\n\nAnh ấy đi rồi. Cô khóc!\n\nHai giờ sáng, cô gọi lại.');
  expect(cleanStory('  \n\n ')).toBe('');
});

test('storyStats: syllables / 4.75 + 0.25 s a sentence + 0.7 s a paragraph; minutesText', () => {
  const s = storyStats(STORY);
  expect(s).toMatchObject({ syllables: 16, sentences: 4, paragraphs: 3 });
  expect(s.seconds).toBeCloseTo(16 / 4.75 + 4 * 0.25 + 3 * 0.7, 5);
  expect(storyStats('').seconds).toBe(0);
  expect(minutesText(576)).toBe('≈ 9 phút 36 giây');
  expect(minutesText(120)).toBe('≈ 2 phút');
  expect(minutesText(42.4)).toBe('≈ 42 giây');
});

test('titleOf: a "# Title" line on top only', () => {
  expect(titleOf(STORY)).toBe('Cô dâu bỏ trốn');
  expect(titleOf('Không có tiêu đề.\n# Sau')).toBe('');
});

test('isYoutubeLink / beatUsable: a YouTube song (with or without its video) can be the video, a file without video cannot', () => {
  expect(isYoutubeLink('https://www.youtube.com/watch?v=dQw4w9WgXcQ')).toBe(true);
  expect(isYoutubeLink('https://vimeo.com/1')).toBe(false);
  const items = [
    { id: 'a', has_video: true, source: { kind: 'file' } }, { id: 'b', has_video: false, source: { kind: 'youtube' } },
    { id: 'c', has_video: false, source: { kind: 'file' } },
  ] as BeatItem[];
  expect(dubBeats(items).map((x) => x.id)).toEqual(['a', 'b']);
  expect(beatUsable(items[2]!)).toBe(false);
});

test('loopsFor: the part of the video used, how many times it plays', () => {
  expect(loopsFor(540, 120, { start_s: '', end_s: '' })).toBe(4.5);
  expect(loopsFor(540, 120, { start_s: '10', end_s: '100' })).toBe(6);
  expect(loopsFor(540, null, { start_s: '', end_s: '' })).toBeNull();
});

test('checkDub: title, story, one source, licence, seconds, no Tự đăng for a private video', () => {
  expect(checkDub(ok)).toBe('');
  expect(checkDub({ ...ok, topic: 'ab' })).toMatch(/Tiêu đề/);
  expect(checkDub({ ...ok, story: '  ' })).toBe('Dán truyện vào ô Truyện.');
  expect(checkDub({ ...ok, story: 'x'.repeat(40000) })).toBe('');
  expect(checkDub({ ...ok, story: 'x'.repeat(40001) })).toMatch(/tối đa 40000/);
  expect(checkDub({ ...ok, link: 'https://www.facebook.com/reel/1096002183437375' })).toBe('');
  expect(checkDub({ ...ok, link: 'https://vimeo.com/1' })).toMatch(/YouTube/);
  expect(checkDub({ ...ok, source: 'beat' })).toBe('Chọn một bài ở Tách beat.');
  expect(checkDub({ ...ok, licence: '' })).toBe('Chọn nguồn quyền dùng của video.');
  expect(checkDub({ ...ok, start_s: '30', end_s: '20' })).toMatch(/Chỉ dùng tới/);
  expect(checkDub({ ...ok, licence: 'private' }, { ...AUTO_OFF, on: true })).toMatch(/không được tự đăng/);
});

test('toDubBody: pipeline story-dub + story + dub block; no mode / music / character; private → no publish_auto', () => {
  expect(toDubBody({ ...ok, start_s: '5', end_s: '90,5' }, { ...AUTO_OFF, on: true, platforms: ['youtube'] })).toEqual({
    topic: 'Cô dâu bỏ trốn', pipeline: 'story-dub', story: STORY, aspect: '9:16', voice: null, channel: null, auto_approve: false,
    dub: { link: 'https://youtu.be/dQw4w9WgXcQ', licence: 'mine', fit_mode: 'blur', music_db: -12, subtitles: true, start_s: 5, end_s: 90.5 },
    publish_auto: { platforms: ['youtube'] },
  });
  const b = toDubBody({ ...ok, source: 'beat', beat_id: '20261201-101010-abcd', licence: 'private' }, { ...AUTO_OFF, on: true });
  expect(b.dub).toEqual({ beat_id: '20261201-101010-abcd', licence: 'private', fit_mode: 'blur', music_db: -12, subtitles: true });
  expect(b.publish_auto).toBeNull();
});

test('dubCards: only story-dub cards; cardsKnowPipeline false on an older gateway', () => {
  const cards = [{ id: '1', pipeline: 'story-dub' }, { id: '2', pipeline: 'shorts-viral' }] as unknown as JobCard[];
  expect(dubCards(cards).map((c) => c.id)).toEqual(['1']);
  expect(cardsKnowPipeline(cards)).toBe(true);
  expect(cardsKnowPipeline([{ id: '3' }] as unknown as JobCard[])).toBe(false);
});

test('lines: rows from script + lines.json, only changed narrations saved, empty refused', () => {
  const sections = [
    { id: 'p01-01', kind: 'value', start_s: 0, end_s: 2, narration: 'hai giờ sáng', subtitle_text: '2 giờ sáng' },
    { id: 'p01-02', kind: 'value', start_s: 2, end_s: 4, narration: 'cô gọi lại' },
  ] as ScriptSection[];
  const rows = lineRows(sections, { story_sha: 'x', lines: [{ id: 'p01-01', para: 1, syllables: 3, pause_after_s: 0.25 }] });
  expect(rows).toEqual([
    { id: 'p01-01', subtitle: '2 giờ sáng', narration: 'hai giờ sáng', pause: 0.25, para: 1 },
    { id: 'p01-02', subtitle: 'cô gọi lại', narration: 'cô gọi lại', pause: null, para: null },
  ]);
  expect(changedLines(sections, { 'p01-01': 'hai giờ sáng', 'p01-02': ' ' })).toEqual({ changed: [], empty: ['p01-02'] });
  const script = { title: 't', sections };
  const out = withNarrations(script, { 'p01-01': ' hai giờ sáng nay ' });
  expect(out.sections[0]).toMatchObject({ narration: 'hai giờ sáng nay', subtitle_text: '2 giờ sáng' });
  expect(out.sections[1]).toBe(sections[1]);
});

test('an English story (ADR-0062): counted in words at 2.5 / s, language and a Kokoro voice in the body', () => {
  const en = "Mia had waited three years.\n\nShe didn't open it.";
  const s = storyStats(en, undefined, 'en');
  expect(s).toMatchObject({ syllables: 9, unit: 'từ', sentences: 2, paragraphs: 2 });
  expect(s.seconds).toBeCloseTo(9 / 2.5 + 2 * 0.25 + 2 * 0.7, 5);
  expect(storyStats(STORY).unit).toBe('âm tiết');
  expect(toDubBody({ ...ok, language: 'en', story: en, voice: 'af_heart' })).toMatchObject({ language: 'en', voice: 'af_heart' });
  expect(toDubBody(ok)).not.toHaveProperty('language');
});
