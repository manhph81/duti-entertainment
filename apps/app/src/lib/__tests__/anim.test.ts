// Port of tests/ui/unit.mjs "anim" (names kept; the pure parts — the screens' parts are in app/__tests__/anim.test.tsx).
import { animBackgroundUrl, animPageUrl, animPuppetImg } from '@/api/files';
import type { AnimEpisode, AnimJobRow, AnimLine, Puppet } from '@/api/types';

import {
  ANIM_TABS, animBusy, animTab, answerProblem, castOff, changedLines, episodeBusy, forChildren, jobNext, kidsChannelNote, lineDraft, listenLabel, NEW_ANIM, newAnimError, TOPIC_LABEL,
  newAnimRequest, promptDirNote, savedText, staleVoices, toggleCast, voiceChoices, waitingStep,
  actedAs, cardEdit, cardSavedText, linesByScene, voiceFile, voiceSummary,
} from '../anim';

const puppets: Puppet[] = [
  { id: 'niblet', name: 'Niblet', status: 'approved', voice: 'Trúc Ly', preview_v: 5, compare_v: 0 },
  { id: 'frost', name: 'Frost', status: 'draft', voice: null, preview_v: 7, compare_v: 7, species: 'tuần lộc <con>' },
];
const job: AnimJobRow = {
  id: '0031', topic: 'Hamster', cast: ['niblet', 'biscuit'], aspect: '9:16', done: 5, total: 9,
  next: { stage: 'proposal', status: 'awaiting_human', by: 'agent' }, state: null, final: true, episode: null,
};
const cast = [
  { puppet: 'niblet', name: 'Niblet', voice: 'Trúc Ly', poses: ['rest', 'wave'], expressions: ['happy', 'stuffed'] },
  { puppet: 'biscuit', name: 'Biscuit', voice: 'Thùy Dung', poses: ['rest', 'point'], expressions: ['surprised'] },
];
const lines: AnimLine[] = [
  { id: 'l01', who: 'biscuit', narration: 'Ê <Niblet>!', subtitle_text: 'Ê <Niblet>!', emotion: 'surprised', pose: 'point', action: 'hop', scene: 0, line: 0, voice_s: 2.8, voice_ok: true },
  { id: 'l02', who: 'niblet', narration: 'hai cái túi', subtitle_text: '2 cái túi', emotion: 'stuffed', pose: 'wave', action: null, scene: 0, line: 1, voice_ok: false },
];
const ep: AnimEpisode = {
  job: '0031', title: 'Ba lô', cast, width: 1080, height: 1920, page: true, page_v: 9, final: false, state: null, tasks: [], actions: [],
  steps: [{ stage: 'script', status: 'completed' }, { stage: 'render', status: 'awaiting_human' }], scenes: [{ background: 'burrow', label: 'Hang', lines: 2 }], lines,
};

test('anim: tabs', () => {
  expect(ANIM_TABS).toHaveLength(3);
  expect(animTab('phong')).toBe('phong');
  expect(animTab('x')).toBe('san-xuat');
  expect(animTab(undefined)).toBe('san-xuat');
});

test('anim: urls', () => {
  expect(animPuppetImg('frost', 'preview', 7)).toBe('/api/anim/puppet/frost/image/preview?v=7');
  expect(animPuppetImg('niblet', 'avatar', 9)).toBe('/api/anim/puppet/niblet/image/avatar?v=9');
  expect(animBackgroundUrl('park')).toBe('/api/anim/background/park');
  expect(animPageUrl('0031', 9)).toBe('/api/anim/jobs/0031/page/index.html?preview=1&v=9');
});

test('anim: production', () => {
  expect(castOff(puppets[0]!)).toBe(false);
  expect(castOff(puppets[1]!)).toBe(true);                       // a draft cannot be cast
  expect(jobNext(job)).toBe('chờ duyệt: proposal');
  expect(jobNext({ ...job, next: null, state: 'done' })).toBe('✓ xong · done');
});

test('anim: overview polls while something runs', () => {
  const d = { tasks: [], jobs: [job] } as never;
  expect(animBusy(d)).toBe(false);
  expect(animBusy({ tasks: [], jobs: [{ ...job, state: 'running' }] } as never)).toBe(true);
  expect(animBusy({ tasks: [{ id: 1 }], jobs: [] } as never)).toBe(true);
});

test('anim: new video / series request', () => {
  expect(newAnimError({ ...NEW_ANIM, topic: 'Hamster' })).toBe('Chọn 2–4 nhân vật.');
  const f = { ...NEW_ANIM, topic: ' Vì sao hamster phồng má? ', cast: toggleCast(['niblet'], 'biscuit'), channel: 'hoat-hinh' };
  expect(newAnimError(f)).toBeNull();
  expect(newAnimRequest(f)).toEqual({ kind: 'video', body: {
    topic: 'Vì sao hamster phồng má?', audience: null, duration: 60, channel: 'hoat-hinh', pipeline: 'animation', cast: ['niblet', 'biscuit'], aspect: '9:16', auto_approve: true,
  } });
  const s = newAnimRequest({ ...f, kind: 'series', episodes: '20' });
  expect(s.kind).toBe('series');
  expect(s.body).toMatchObject({ theme: 'Vì sao hamster phồng má?', episodes: 10, review_plan: true, start: false, pipeline: 'animation' });
  expect(toggleCast(['a', 'b'], 'a')).toEqual(['b']);
});

test('anim: engine & model picked on the form go with the job / the series, nothing picked = body as before', () => {
  const f = { ...NEW_ANIM, topic: 'Chim cánh cụt', cast: ['niblet', 'biscuit'], channel: 'hoat-hinh' };
  expect(newAnimRequest(f).body).not.toHaveProperty('engine');
  const v = newAnimRequest({ ...f, engine: 'local', model: 'api:acc:gemini-3.7-flash' });
  expect(v.body).toMatchObject({ engine: 'local', model: 'api:acc:gemini-3.7-flash', claude_model: null });
  expect(v.body).not.toHaveProperty('fallback_models');                 // a job takes no fallbacks here
  const s = newAnimRequest({ ...f, kind: 'series', engine: 'local', model: 'api:acc:pro', fallbacks: [' api:b:flash ', 'api:b:flash', ''] });
  expect(s.body).toMatchObject({ engine: 'local', model: 'api:acc:pro', fallback_models: ['api:b:flash'] });
  const c = newAnimRequest({ ...f, kind: 'series', engine: 'claude', claude_model: 'opus', fallbacks: ['api:b:flash'] });
  expect(c.body).toMatchObject({ engine: 'claude', model: null, claude_model: 'opus', fallback_models: [] });   // Claude: no fallbacks
});

test('anim: series episode count outside 3–10 is reported, not changed', () => {
  const f = { ...NEW_ANIM, topic: 'Chim trĩ', cast: ['niblet', 'frost'], kind: 'series' as const };
  expect(newAnimError({ ...f, episodes: '2' })).toBe('Series cần 3–10 tập (muốn ít hơn: chọn “1 video”).');
  expect(newAnimError({ ...f, episodes: '11' })).not.toBeNull();
  expect(newAnimError({ ...f, episodes: '' })).not.toBeNull();
  expect(newAnimError({ ...f, episodes: '3' })).toBeNull();
  expect(newAnimError({ ...f, kind: 'video', episodes: '2' })).toBeNull();
  expect(newAnimError({ ...f, episodes: '3', mode: 'lesson' })).toBeNull();                 // K6: a series of each kind
  const s = newAnimRequest({ ...f, episodes: '5', mode: 'lesson', lessonKind: 'letters' });
  expect(s.body).toMatchObject({ theme: 'Chim trĩ', episodes: 5, mode: 'lesson', lesson_kind: 'letters', pipeline: 'animation' });
  expect(newAnimRequest({ ...f, episodes: '3' }).body).not.toHaveProperty('mode');       // Giải mã: the series as before
});

test('anim: kind of a cartoon for children (ADR-0053 K4)', () => {
  const f = { ...NEW_ANIM, topic: 'Chữ A, Ă, Â', cast: ['niblet', 'biscuit'], channel: 'hoat-hinh' };
  expect(newAnimRequest(f).body).not.toHaveProperty('mode');                       // Giải mã: the brief as before
  expect(newAnimRequest({ ...f, mode: 'lesson', lessonKind: 'math' }).body).toMatchObject({ mode: 'lesson', lesson_kind: 'math' });
  const st = newAnimRequest({ ...f, mode: 'story', lessonKind: 'math' }).body;
  expect(st).toMatchObject({ mode: 'story' });
  expect(st).not.toHaveProperty('lesson_kind');                                    // only a lesson has a group
  expect(TOPIC_LABEL.values).toContain('Bài học sống');
  expect(forChildren('facts')).toBe(false);
  expect(forChildren('values')).toBe(true);
  // ADR-0053 K5: said (never blocked) when the channel is not marked for children
  expect(kidsChannelNote('lesson', { made_for_kids: false })).toContain('chưa đánh dấu Dành cho trẻ em');
  expect(kidsChannelNote('lesson', { made_for_kids: true })).toBeNull();
  expect(kidsChannelNote('facts', {})).toBeNull();
  expect(kidsChannelNote('story', null)).toBeNull();                               // no channel known: nothing to say
});

test('anim: saved voice shown when nothing picked', () => {
  expect(voiceChoices([], 'Trúc Ly')).toEqual([{ value: 'Trúc Ly', label: 'Trúc Ly' }]);   // the machine's list not made yet
  expect(voiceChoices([{ id: 'Trúc Ly', label: 'Trúc Ly' }, { id: 'lan', label: 'Lan (nữ)' }], 'Trúc Ly'))
    .toEqual([{ value: 'Trúc Ly', label: 'Trúc Ly' }, { value: 'lan', label: 'lan — Lan (nữ)' }]);
  expect(voiceChoices([], '')).toEqual([]);
});

test('anim: PROMPT folder note (ADR-0035)', () => {
  expect(promptDirNote({ path: '/x', source: 'env', editable: false })).toContain('STUDIO_PROMPT_DIR');
  expect(promptDirNote({ path: null, source: 'none', editable: false })).toContain('máy studio');
  expect(promptDirNote({ path: '/x', source: 'local', editable: true })).toBeNull();
});

test('anim: listen button states', () => {
  expect(listenLabel('paused', true)).toBe('Nghe tiếp');
  expect(listenLabel('playing', true)).toBe('Tạm dừng');
  expect(listenLabel(null, true)).toBe('Nghe thử');
});

test('anim: agent answer must hold the SVG', () => {
  expect(answerProblem('ngắn')).toContain('Chưa có câu trả lời');
  expect(answerProblem('<<<FILE puppet.json>>> {"id": "x"} <<<END>>>')).toContain('không có SVG');
  expect(answerProblem('<<<FILE art.svg>>> <svg viewBox="0 0 1 1"></svg> <<<END>>>')).toBeNull();
});

test('anim: episode editor', () => {
  expect(staleVoices(ep)).toBe(1);
  expect(waitingStep(ep)?.stage).toBe('render');
  expect(episodeBusy(ep)).toBe(false);
  const d = { l02: { ...lineDraft(lines[1]!), subtitle_text: '2 cái túi ', emotion: 'happy' }, l01: lineDraft(lines[0]!) };
  expect(changedLines(lines, d)).toEqual([{ id: 'l02', emotion: 'happy' }]);          // the subtitles are trimmed: unchanged
  expect(changedLines(lines, { l01: { ...lineDraft(lines[0]!), action: '' } })).toEqual([{ id: 'l01', action: '' }]);
});

test('anim: busy episode', () => {
  expect(episodeBusy({ ...ep, state: 'running' })).toBe(true);
  expect(episodeBusy({ ...ep, tasks: [{ id: 1, kind: 'anim_voices', title: '', state: 'running', params: {} }] })).toBe(true);
});

test('anim: saved lines toast', () => {
  expect(savedText({ changed: ['l01'], voices: [], page: true }).text).toBe('Đã lưu 1 câu. Trang đã dựng lại — xem ngay.');
  const m = savedText({ changed: ['l01', 'l02'], voices: ['l02'], page: false, qa: { passed: false, score: 70, issues: ['câu dài'] } });
  expect(m.text).toContain('Cần đọc giọng 1 câu (l02)');
  expect(m.text).toContain('QA kịch bản 70/100: câu dài');
  expect(m.warn).toBe(true);
});

describe('anim: job step panel (Phân cảnh / Giọng đọc)', () => {
  const L = (id: string, scene: number | null, extra: Partial<AnimLine> = {}): AnimLine => ({
    id, who: 'niblet', narration: id, subtitle_text: id, scene, line: 0, voice_ok: true, voice_s: 1.5, ...extra,
  });
  const ep = {
    job: '0008', cast: [], steps: [], actions: [], width: 1080, height: 1920, page: true, page_v: 1, final: true,
    scenes: [{ background: 'park', label: 'Bờ ao', lines: 1 }, { background: 'park', label: null, lines: 1 }],
    lines: [L('l01', 0, { emotion: 'happy', pose: 'point', action: 'tremble' }), L('l02', 1, { voice_ok: false }), L('l03', null)],
  } as AnimEpisode;

  it('groups the lines by scene, loose lines last', () => {
    expect(linesByScene(ep).map((s) => [s.label, s.lines.map((l) => l.id)])).toEqual([
      ['Cảnh 1 · Bờ ao', ['l01']], ['Cảnh 2 · Công viên', ['l02']], ['Chưa xếp cảnh', ['l03']]]);
  });
  it('says how a line is acted', () => {
    const [l1, , l3] = ep.lines as [AnimLine, AnimLine, AnimLine];
    expect(actedAs(l1)).toBe('mặt vui · tay chỉ · run');
    expect(actedAs(l3)).toBe('');
  });
  it('sums only the voices that are there', () => {
    expect(voiceSummary(ep)).toEqual({ total: 3, missing: 1 });
    expect(voiceFile(ep.lines[0] as AnimLine)).toBe('assets/voice/l01.wav');
  });
});


test('card edits: the toast and the body (ADR-0053 K2)', () => {
  expect(cardSavedText({ changed: 'đổi ảnh “chim trĩ”', cards: [], reset: ['render'], voices: [], page: true, warnings: [] }))
    .toEqual({ text: 'Đã đổi ảnh “chim trĩ”. Trang đã dựng lại — xem ngay.', warn: false });
  expect(cardSavedText({ changed: 'bỏ thẻ 1 cảnh 1', cards: [], reset: [], voices: ['l01'], page: false, warnings: ['Chưa có ảnh tự do'] }))
    .toEqual({ text: 'Đã bỏ thẻ 1 cảnh 1. Còn 1 câu chưa có giọng — bấm Đọc giọng. · Chưa có ảnh tự do', warn: true });
  expect(cardEdit({ scene: 1, index: 2 }, 'other', ' ')).toEqual({ scene: 1, index: 2, action: 'other' });
  expect(cardEdit({ scene: 1, index: 2 }, 'note', 'x'.repeat(90)).text).toHaveLength(80);
  expect(cardEdit({ scene: 1, index: 2 }, 'remove', 'ignored')).toEqual({ scene: 1, index: 2, action: 'remove' });
});

test('anim: an English cartoon (ADR-0062) — only characters with an English voice, 1 video only, language in the body', () => {
  const p = { id: 'x', name: 'X', status: 'approved', voice: 'Trúc Ly' } as Puppet;
  expect(castOff(p)).toBe(false);
  expect(castOff(p, true)).toBe(true);                             // no voice_en
  expect(castOff({ ...p, voice_en: 'af_nova' }, true)).toBe(false);
  const f = { ...NEW_ANIM, topic: 'Why do cats purr?', cast: ['niblet', 'biscuit'], language: 'en' as const };
  expect(newAnimError(f)).toBeNull();
  expect(newAnimRequest(f).body).toMatchObject({ pipeline: 'animation', language: 'en' });
  expect(newAnimRequest({ ...f, language: 'vi' }).body).not.toHaveProperty('language');
  expect(newAnimError({ ...f, kind: 'series' })).toContain('Series hoạt hình tiếng Anh chưa làm');
});
