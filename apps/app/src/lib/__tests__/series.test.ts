import type { ChannelsResponse, EngineCatalog, SeriesData } from '@/api/types';

import {
  applySeriesChannel, blankEpisode, checkSeries, cleanFallbacks, draftOf, EMPTY_SERIES, epState, isChat, lockedCount, movePlan, musicBody, musicValue,
  OUTLINE_MAX, planBody, planKey, readingEstimate, seriesBody, seriesPrefill, seriesState, suggestFallbacks, usesFallbacks,
} from '../series';

test('outline (owner 2026-12-09): ≤ 12000 ký tự, shown with its syllables and how long the voice reads it', () => {
  expect(OUTLINE_MAX).toBe(12000);
  expect(readingEstimate('  ')).toBe('');
  expect(readingEstimate('Ý 1: dọn rác')).toBe('≈ 4 âm tiết · đọc ≈ 1 giây');
  expect(readingEstimate(Array(285).fill('từ').join(' '))).toBe('≈ 285 âm tiết · đọc ≈ 1 phút');   // 4.75 âm tiết/giây
  expect(readingEstimate(Array(2513).fill('từ').join(' '))).toBe('≈ 2513 âm tiết · đọc ≈ 8,8 phút');   // docs/prompts/story.md
});

const data: ChannelsResponse = {
  default: 'main',
  channels: [
    { id: 'main', name: 'Chính', defaults: { audience: 'Gen Z', duration_s: 45, music_track: 'lofi.mp3', auto_approve: false } },
    { id: 'kids', name: 'Trẻ em', defaults: { music: 'library' } },
  ],
};

const series = {
  title: 'Giấc ngủ', hashtag: '#ngu',
  episodes: [
    { n: 1, title: 'T1', question: 'Q1?', angle: 'a', recap: '', open_loop: 'L', fact_ids: ['f01', 'f02'], beats: ['b1', 'b2'], status: 'done', job: '0010' },
    { n: 2, title: 'T2', question: 'Q2?', angle: 'b', fact_ids: [], beats: [] },
  ],
} as unknown as SeriesData;

test('state labels fall back to the raw state / planned', () => {
  expect(seriesState('review')).toEqual(['Chờ duyệt kế hoạch', 'amber']);
  expect(seriesState('weird')).toEqual(['weird', 'gray']);
  expect(epState(undefined)).toEqual(['chưa tạo', 'gray']);
  expect(lockedCount(series.episodes)).toBe(1);
});

test('plan editor: draft → body (made episodes not sent), moves, key ignores progress', () => {
  const p = draftOf(series);
  expect(p.eps[0]).toMatchObject({ facts: 'f01, f02', beats: 'b1\nb2', status: 'done' });
  const body = planBody({ ...p, title: ' Giấc ngủ ' }, 1);
  expect(body).toEqual({ title: 'Giấc ngủ', hashtag: '#ngu', episodes: [{ title: 'T2', question: 'Q2?', angle: 'b', recap: '', open_loop: '', fact_ids: [], beats: [] }] });
  expect(planBody(p).episodes[0]).toMatchObject({ fact_ids: ['f01', 'f02'], beats: ['b1', 'b2'] });
  expect(movePlan(p.eps, 'down', 0).map((e) => e.n)).toEqual([2, 1]);
  expect(movePlan(p.eps, 'add').at(-1)).toEqual(blankEpisode(3));
  expect(movePlan(Array.from({ length: 10 }, (_, i) => blankEpisode(i + 1)), 'add')).toHaveLength(10);
  const progressed = { ...series, episodes: series.episodes.map((e) => ({ ...e, status: 'running' })) };
  expect(planKey(progressed)).toBe(planKey(series));
  // a lesson course (ADR-0053 K6): what each lesson teaches survives an edit; other series send no `lesson`
  expect(planBody(p).episodes[0]).not.toHaveProperty('lesson');
  const course = { ...series, episodes: series.episodes.map((e, i) => ({ ...e, lesson: { goal: 'Bé đọc được', items: i ? ['B', 'C'] : ['A'] } })) };
  const lp = draftOf(course);
  expect(lp.eps[1]).toMatchObject({ goal: 'Bé đọc được', items: 'B\nC' });
  expect(planBody({ ...lp, eps: lp.eps.map((e, i) => (i ? { ...e, items: 'B\n\nC\nD' } : e)) }).episodes[1]!.lesson)
    .toEqual({ goal: 'Bé đọc được', items: ['B', 'C', 'D'] });
  expect(planKey(course)).not.toBe(planKey(series));
});

test('create form: channel pre-fill, kept hand edits, check, body', () => {
  expect(seriesPrefill(data, 'main')).toMatchObject({ audience: 'Gen Z', duration: '45', music: 'track:lofi.mp3', auto_approve: false });
  expect(seriesPrefill(data, 'kids')).toMatchObject({ music: 'library' });
  const a = applySeriesChannel(EMPTY_SERIES, data, 'main', new Set(), new Set());
  const b = applySeriesChannel({ ...a.values, audience: 'Của tôi' }, data, 'kids', new Set(['audience']), a.filled);
  expect(b.values).toMatchObject({ channel: 'kids', audience: 'Của tôi', music: 'library', duration: '60' });
  expect(checkSeries({ ...EMPTY_SERIES, theme: 'ab' })).toMatch(/3 ký tự/);
  expect(checkSeries({ ...EMPTY_SERIES, theme: 'Giấc ngủ', episodes: '11' })).toBe('Số tập 3–10.');
  expect(checkSeries({ ...EMPTY_SERIES, theme: 'Giấc ngủ', max_tokens: '10' })).toMatch(/1000/);
  expect(checkSeries({ ...EMPTY_SERIES, theme: 'Giấc ngủ' })).toBe('');
  const body = seriesBody({ ...EMPTY_SERIES, theme: ' Giấc ngủ ', music: 'track:lofi.mp3', engine: 'claude', fallbacks: ['x'] });
  expect(body).toMatchObject({ theme: 'Giấc ngủ', music: null, music_track: 'lofi.mp3', engine: 'claude', fallback_models: [], outline: null });
  expect(seriesBody({ ...EMPTY_SERIES, theme: 'x', fallbacks: ['m1', ' m1 ', 'm2', 'm3'] }).fallback_models).toEqual(['m1', 'm2']);
});

test('music value round trip; chat engine', () => {
  expect(musicValue('lofi.mp3')).toBe('track:lofi.mp3');
  expect(musicValue('ai')).toBe('ai');
  expect(musicValue(null)).toBe('');
  expect(musicBody('track:a.mp3')).toEqual({ music_track: 'a.mp3' });
  expect(musicBody('ai')).toEqual({ music: 'ai' });
  expect(isChat('', { default: { engine: 'chat' } } as EngineCatalog)).toBe(true);
  expect(isChat('local', { default: { engine: 'chat' } } as EngineCatalog)).toBe(false);
});

test('fallbacks: Local-AI only, cleaned, suggested from strong models', () => {
  expect(usesFallbacks('', 'local')).toBe(true);
  expect(usesFallbacks('claude', 'local')).toBe(false);
  expect(cleanFallbacks(['', 'a', 'a', 'b', 'c'])).toEqual(['a', 'b']);
  const cat = { local: { sources: [
    { id: 'g', label: 'G', external: true, provider: 'google', models: [{ id: 'g1', label: 'g1', tier: 'strong' }, { id: 'g2', label: 'g2', tier: 'strong' }] },
    { id: 'o', label: 'O', external: true, provider: 'openai', models: [{ id: 'o1', label: 'o1', tier: 'small' }, { id: 'o2', label: 'o2', tier: 'strong' }] },
  ] } } as unknown as EngineCatalog;
  expect(suggestFallbacks(cat, 'g1')).toEqual(['g2', 'o2']);
});
