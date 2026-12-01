// Làm hoạt hình 2D as data (AnimView.js, components/anim/*.js): tabs, labels, the new-video form → request, the edited
// lines of an episode, small texts. Pure: tested in lib/__tests__/anim.test.ts.
import type { AnimCard, AnimCardEdit, AnimCardReply, AnimCast, AnimEpisode, AnimJobRow, AnimLine, AnimLineEdit, AnimOverview, Puppet } from '@/api/types';

import { cleanFallbacks, episodesOk } from './series';

export const ANIM_TABS = [
  { id: 'san-xuat', label: 'Sản xuất' },
  { id: 'nhan-vat', label: 'Nhân vật' },
  { id: 'phong', label: 'Phông' },
] as const;
export type AnimTab = (typeof ANIM_TABS)[number]['id'];
export const animTab = (t: unknown): AnimTab => (ANIM_TABS.some((x) => x.id === t) ? (t as AnimTab) : 'san-xuat');

export const BG_LABEL: Record<string, string> = { room: 'Căn phòng', burrow: 'Hang đất', library: 'Thư viện', park: 'Công viên', snowfield: 'Đồng tuyết' };
export const STEP_LABEL: Record<string, string> = {
  intake: 'Brief', research: 'Research', proposal: 'Góc', script: 'Kịch bản', animation_plan: 'Phân cảnh',
  voices: 'Giọng', compose: 'Dựng', render: 'Render', package: 'Caption',
};
export const STEP_ICON: Record<string, string> = { completed: '✅', awaiting_human: '⏸️', in_progress: '🔄', failed: '❌', paused: '⏯️' };
export const EXPR: Record<string, string> = {
  neutral: 'bình thường', happy: 'vui', surprised: 'ngạc nhiên', sad: 'buồn', angry: 'giận', cry: 'khóc', laugh: 'cười lớn',
  sleepy: 'buồn ngủ', doubt: 'nghi ngờ', nervous: 'lo lắng', proud: 'tự hào', stuffed: 'má phồng',
};
export const POSE: Record<string, string> = {
  rest: 'thả tay', wave: 'vẫy', point: 'chỉ', open: 'giang tay', cheer: 'reo', shrug: 'nhún vai', hips: 'chống hông',
  think: 'nghĩ', cover: 'che miệng',
};
export const ACT: Record<string, string> = { bounce: 'nhún', hop: 'nhảy', shake: 'lắc', nod: 'gật', lean: 'nghiêng', tremble: 'run' };

/** the overview polls while a cartoon job or an anim_* task runs */
export const animBusy = (d: AnimOverview | undefined) =>
  !!d && (d.tasks.length > 0 || d.jobs.some((j) => j.state === 'running' || j.state === 'queued'));

export const approvedCount = (ps: Puppet[]) => ps.filter((p) => p.status !== 'draft').length;
/** a puppet that cannot be cast: a draft or no voice yet */
/** a puppet that cannot play: a draft, no voice — an English cartoon (ADR-0062): no English (Kokoro) voice either */
export const castOff = (p: Puppet, english = false) => p.status === 'draft' || !p.voice || (english && !p.voice_en);
export const puppetSub = (p: Puppet) => [p.species, p.tagline].filter(Boolean).join(' · ') || p.description || '';

export const progressPct = (j: AnimJobRow) => Math.round((100 * j.done) / Math.max(1, j.total));
export const jobNext = (j: AnimJobRow) =>
  (j.next ? `${j.next.status === 'awaiting_human' ? 'chờ duyệt' : 'tiếp'}: ${j.next.stage}` : '✓ xong') + (j.state ? ` · ${j.state}` : '');

/** the voices for a puppet's picker; its voice is kept even when the machine's list does not have it (not listed yet
 * — VoiceOptions of the old UI) */
export function voiceChoices(voices: { id: string; label: string }[], current: string): { value: string; label: string }[] {
  const list = voices.map((v) => ({ value: v.id, label: v.label && v.label !== v.id ? `${v.id} — ${v.label}` : v.id }));
  return current && !voices.some((v) => v.id === current) ? [{ value: current, label: current }, ...list] : list;
}

export const listenLabel = (state: 'playing' | 'paused' | null, hasSample: boolean) =>
  state === 'playing' ? 'Tạm dừng' : state === 'paused' ? 'Nghe tiếp' : 'Nghe thử';
export const tryLine = (name: string) => `Chào cậu, tớ là ${name} đây! Hôm nay mình đi chơi nhé?`;

// ---- Sản xuất: the form → the request
/** the kind of a cartoon (ADR-0053 K4, libs/contracts/kids.py): Giải mã keeps the old behaviour */
export type AnimMode = 'facts' | 'story' | 'lesson' | 'values';
export type LessonKind = 'letters' | 'numbers' | 'math' | 'recognize';
export const ANIM_MODES: { value: AnimMode; label: string }[] = [
  { value: 'facts', label: '🔍 Giải mã' }, { value: 'story', label: '📖 Kể chuyện' },
  { value: 'lesson', label: '✏️ Dạy học' }, { value: 'values', label: '🌱 Đạo đức & an toàn' },
];
export const LESSON_KINDS: { value: LessonKind; label: string }[] = [
  { value: 'letters', label: 'Chữ cái' }, { value: 'numbers', label: 'Chữ số / đếm' },
  { value: 'math', label: 'Cộng trừ nhân chia' }, { value: 'recognize', label: 'Nhận biết (con vật, xe cộ, đồ vật, màu, hình)' },
];
/** the topic field says what to type for each kind */
export const TOPIC_LABEL: Record<AnimMode, string> = {
  facts: 'Chủ đề (một câu hỏi các nhân vật sẽ giải mã)',
  story: 'Ý tưởng truyện (vd: Thỏ con học cách chia bánh cho bạn)',
  lesson: 'Bài học (vd: Chữ A, Ă, Â · Đếm từ 1 đến 5 · Các con vật ở nông trại)',
  values: 'Bài học sống (vd: Qua đường phải nắm tay người lớn)',
};
export const KIDS_AUDIENCE = 'trẻ 3–8 tuổi và bố mẹ';
/** story / lesson / values: for young children; the audience box shows this when left empty */
export const forChildren = (m: AnimMode) => m !== 'facts';
/** ADR-0053 K5: a video for children into a channel not marked "Dành cho trẻ em" — said, never blocked */
export const kidsChannelNote = (m: AnimMode, channel: { made_for_kids?: boolean } | null | undefined) =>
  forChildren(m) && channel && !channel.made_for_kids
    ? 'Video cho trẻ em — kênh này chưa đánh dấu Dành cho trẻ em (bật ở Kênh → hồ sơ kênh nếu kênh làm cho trẻ em).' : null;

export interface NewAnim {
  topic: string; cast: string[]; kind: 'video' | 'series'; episodes: string; aspect: '9:16' | '16:9';
  duration: string; channel: string | null; auto: boolean; audience: string;
  mode: AnimMode; lessonKind: LessonKind;
  /** the video's language (ADR-0062): 1 video only — an English series is not made yet */
  language: 'vi' | 'en';
  /** Engine & model (EnginePicker, as on Tạo video / Series): '' = the default of Trạng thái & cấu hình */
  engine: string; model: string; claude_model: string;
  /** a series only: Local-AI models tried in order when the model fails (FallbackPicker) */
  fallbacks: string[];
}
export const NEW_ANIM: NewAnim = {
  topic: '', cast: [], kind: 'video', episodes: '3', aspect: '9:16', duration: '60', channel: null, auto: true, audience: '',
  mode: 'facts', lessonKind: 'letters', language: 'vi', engine: '', model: '', claude_model: '', fallbacks: [],
};

/** the engine fields of the body: none when nothing is picked (the body stays as before — the default engine) */
function engineFields(f: NewAnim, series: boolean) {
  const s = (x: string) => x.trim() || null;
  const fb = series && (f.engine || '') !== 'claude' && (f.engine || '') !== 'chat' ? cleanFallbacks(f.fallbacks) : [];
  if (!f.engine && !f.model.trim() && !f.claude_model.trim() && !fb.length) return {};
  return { engine: s(f.engine), model: s(f.model), claude_model: s(f.claude_model), ...(series ? { fallback_models: fb } : {}) };
}

/** null = fine, else what to fix first */
export function newAnimError(f: NewAnim): string | null {
  if (f.topic.trim().length < 3) return 'Nhập chủ đề (ít nhất 3 ký tự).';
  if (f.cast.length < 2 || f.cast.length > 4) return 'Chọn 2–4 nhân vật.';
  if (f.kind === 'series' && f.language === 'en') return 'Series hoạt hình tiếng Anh chưa làm — chọn “1 video” (hoặc tiếng Việt).';
  // say it, never change the number silently (2 used to become 3)
  if (f.kind === 'series' && !episodesOk(f.episodes)) return 'Series cần 3–10 tập (muốn ít hơn: chọn “1 video”).';
  return null;
}

/** 1 video → POST /api/jobs · series → POST /api/series (start: false — the series page asks the engine / model first) */
export function newAnimRequest(f: NewAnim) {
  const common = {
    audience: f.audience.trim() || null, duration: Number(f.duration) || 60, channel: f.channel || null,
    pipeline: 'animation' as const, cast: f.cast, aspect: f.aspect, auto_approve: f.auto,
  };
  // Giải mã sends no mode (the brief / series as before); the others say their kind (+ the group of a lesson)
  const kind = f.mode === 'facts' ? {} : { mode: f.mode, ...(f.mode === 'lesson' ? { lesson_kind: f.lessonKind } : {}) };
  if (f.kind === 'series') {                      // a series of each kind (ADR-0053 K6): a lesson course = N lessons in a row
    return { kind: 'series' as const, body: { theme: f.topic.trim(), episodes: Math.min(10, Math.max(3, Number(f.episodes) || 3)), review_plan: true, start: false, ...common, ...kind, ...engineFields(f, true) } };
  }
  const lang = f.language === 'en' ? { language: 'en' as const } : {};       // ADR-0062: not sent for Vietnamese
  return { kind: 'video' as const, body: { topic: f.topic.trim(), ...common, ...kind, ...lang, ...engineFields(f, false) } };
}

export const toggleCast = (cast: string[], id: string) => (cast.includes(id) ? cast.filter((x) => x !== id) : [...cast, id]);

// ---- Xem + sửa một tập
export const clock = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
export const episodeBusy = (ep: AnimEpisode) => !!ep.tasks?.length || ['running', 'queued', 'waiting_agent'].includes(ep.state ?? '');
export const staleVoices = (ep: AnimEpisode) => ep.lines.filter((l) => !l.voice_ok).length;
export const waitingStep = (ep: AnimEpisode) => ep.steps.find((s) => s.status === 'awaiting_human') ?? null;
export const castLine = (ep: AnimEpisode) => ep.cast.map((c) => `${c.name} (${c.voice || 'chưa có giọng'})`).join(' · ');
export const scenesLine = (ep: AnimEpisode) => ep.scenes.map((s, i) => `cảnh ${i + 1}: ${s.label || s.background || ''}`).join(' · ');
/** the lines of each scene, in order (job step panel "Phân cảnh"): lines without a scene go last */
export function linesByScene(ep: AnimEpisode): { label: string; lines: AnimLine[] }[] {
  const out = ep.scenes.map((s, i) => ({ label: `Cảnh ${i + 1}${s.label ? ` · ${s.label}` : s.background ? ` · ${BG_LABEL[s.background] ?? s.background}` : ''}`, lines: [] as AnimLine[] }));
  const loose: AnimLine[] = [];
  for (const l of ep.lines) ((l.scene != null ? out[l.scene]?.lines : undefined) ?? loose).push(l);
  return loose.length ? [...out, { label: 'Chưa xếp cảnh', lines: loose }] : out;
}
/** "mặt vui · tay chỉ · run" — how a line is acted */
export const actedAs = (l: AnimLine) =>
  [l.emotion && `mặt ${EXPR[l.emotion] ?? l.emotion}`, l.pose && `tay ${POSE[l.pose] ?? l.pose}`, l.action && (ACT[l.action] ?? l.action)]
    .filter(Boolean).join(' · ');
/** job step panel "Giọng đọc": total seconds of the voices there, lines still without a voice */
export const voiceSummary = (ep: AnimEpisode) => ({
  total: ep.lines.reduce((s, l) => s + (l.voice_ok ? l.voice_s ?? 0 : 0), 0),
  missing: staleVoices(ep),
});
export const voiceFile = (l: AnimLine) => `assets/voice/${l.id}.wav`;

export const speakerOf = (cast: AnimCast[], who: string | null): AnimCast =>
  cast.find((c) => c.puppet === who) ?? cast[0] ?? { puppet: '', name: '', poses: [], expressions: [] };

/** a line as the form edits it */
export type LineDraft = Pick<AnimLine, 'id'> & { who: string; narration: string; subtitle_text: string; emotion: string; pose: string; action: string };
export const lineDraft = (l: AnimLine): LineDraft => ({
  id: l.id, who: l.who ?? '', narration: l.narration, subtitle_text: l.subtitle_text, emotion: l.emotion ?? '', pose: l.pose ?? '', action: l.action ?? '',
});
/** the subtitles get their own box only when they differ from the words (numbers written as digits) */
export const ownSubtitle = (l: AnimLine) => l.subtitle_text !== l.narration;

/** the edited rows only, each with just the changed fields (changedLines of Episode.js) */
export function changedLines(lines: AnimLine[], drafts: Record<string, LineDraft>): AnimLineEdit[] {
  const out: AnimLineEdit[] = [];
  for (const ln of lines) {
    const d = drafts[ln.id];
    if (!d) continue;
    const now: Record<string, string> = { who: d.who, narration: d.narration.trim(), emotion: d.emotion, pose: d.pose, action: d.action };
    if (ownSubtitle(ln)) now.subtitle_text = d.subtitle_text.trim();
    const was: Record<string, string> = {
      who: ln.who ?? '', narration: ln.narration, emotion: ln.emotion ?? '', pose: ln.pose ?? '', action: ln.action ?? '', subtitle_text: ln.subtitle_text,
    };
    const diff = Object.entries(now).filter(([k, v]) => v !== was[k]);
    if (diff.length) out.push({ id: ln.id, ...Object.fromEntries(diff) });
  }
  return out;
}

/** the toast after Lưu câu đã sửa */
export function savedText(r: { changed: string[]; voices: string[]; page: boolean; qa?: { passed: boolean; score: number; issues: string[] } | null }) {
  const tail = r.page ? 'Trang đã dựng lại — xem ngay.' : r.voices.length ? `Cần đọc giọng ${r.voices.length} câu (${r.voices.join(', ')}) — bấm Đọc giọng.` : '';
  const qa = r.qa && !r.qa.passed ? ` · QA kịch bản ${r.qa.score}/100: ${r.qa.issues[0] || ''}` : '';
  return { text: `Đã lưu ${r.changed.length} câu. ${tail}${qa}`, warn: !!(r.qa && !r.qa.passed) };
}

/** a card edit (ADR-0053 K2) → the toast: what changed, then what comes next (page rebuilt / voices to read) */
export function cardSavedText(r: AnimCardReply) {
  const tail = r.page ? 'Trang đã dựng lại — xem ngay.' : r.voices.length ? `Còn ${r.voices.length} câu chưa có giọng — bấm Đọc giọng.` : '';
  const warn = r.warnings[0] ? ` · ${r.warnings[0]}` : '';
  return { text: `Đã ${r.changed}. ${tail}${warn}`.trim(), warn: r.warnings.length > 0 };
}

/** the body of a card edit: the words typed go to the search (another picture) or become the text (a text card) */
export function cardEdit(c: Pick<AnimCard, 'scene' | 'index'>, action: AnimCardEdit['action'], typed = ''): AnimCardEdit {
  const t = typed.split(/\s+/).filter(Boolean).join(' ');
  return {
    scene: c.scene, index: c.index, action,
    ...(t && action === 'other' ? { query: t.slice(0, 120) } : {}), ...(t && action === 'note' ? { text: t.slice(0, 80) } : {}),
  };
}

/** the agent's answer must hold the SVG: the chat draws SVG as a picture, selecting it to copy drops it */
export function answerProblem(text: string): string | null {
  const t = text.trim();
  if (t.length < 20) return 'Chưa có câu trả lời của agent — dán câu trả lời (puppet.json + art.svg) vào ô dưới rồi bấm Nộp.';
  if (!/<svg\b/i.test(t)) {
    return 'Câu trả lời không có SVG (art.svg). Khung chat hiển thị SVG thành hình nên bôi đen để chép sẽ mất — bảo agent trả lời trong một khối code (```) rồi bấm nút Copy của khối code.';
  }
  return null;
}

/** the note under the PROMPT folder (ADR-0035): .env wins / only on the studio machine */
export function promptDirNote(p: { path: string | null; source: string; editable: boolean }): string | null {
  if (p.source === 'env') return 'Đang dùng STUDIO_PROMPT_DIR trong .env — xoá dòng đó để chọn trên app.';
  if (!p.editable && !p.path) return 'Chỉ chọn được thư mục trên máy studio (bản chạy trên máy).';
  return null;
}
