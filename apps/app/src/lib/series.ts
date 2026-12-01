// Series as data (SeriesParts.js + SeriesView.js of the old UI): state labels, the estimate / totals lines, when the page
// polls, the plan editor's moves and body, the create form → POST body (+ the channel's pre-fill), model dự phòng.
import type {
  ChannelsResponse, EngineCatalog, NewSeriesBody, SeriesData, SeriesDetail, SeriesEpisode, SeriesEstimate, SeriesPlanBody,
  SeriesSettings, SeriesTotals,
} from '@/api/types';
import { POLL } from '@/queries/intervals';

import { channelOf, channelPrefill } from './createForm';
import { ENGINE_LABEL } from './engines';
import { span, tokens, type Tone } from './format';

export const SERIES_STATE: Record<string, [string, Tone]> = {
  draft: ['Mới tạo', 'gray'],
  planning: ['Đang lập kế hoạch', 'indigo'],
  plan_failed: ['Kế hoạch chưa đạt', 'red'],
  review: ['Chờ duyệt kế hoạch', 'amber'],
  approved: ['Đã duyệt — chờ chạy', 'emerald'],
  running: ['Đang chạy', 'sky'],
  paused: ['Tạm dừng', 'amber'],
  done: ['Hoàn tất', 'emerald'],
  cancelled: ['Đã huỷ', 'gray'],
};
export const seriesState = (s: string): [string, Tone] => SERIES_STATE[s] ?? [s, 'gray'];

export const EP_STATE: Record<string, [string, Tone]> = {
  planned: ['chưa tạo', 'gray'], created: ['đã tạo', 'sky'], running: ['đang làm', 'indigo'], done: ['xong', 'emerald'],
  failed: ['lỗi / bị huỷ', 'red'], skipped: ['bỏ qua', 'gray'],
};
export const epState = (status: string | undefined): [string, Tone] => EP_STATE[status || 'planned'] ?? EP_STATE.planned!;

export const MODE_LABEL: Record<string, string> = {
  facts: 'kiến thức có nguồn', story: 'truyện nhiều tập',
  lesson: 'dạy học (giáo trình nhiều bài)', values: 'đạo đức & an toàn',      // a cartoon series for children (ADR-0053 K6)
};
export const OUTLINE_MAX = 12000;   // owner 2026-12-09 (SPEC; was 6000)

/**
 * How long the voice takes to read a text out (owner 2026-12-09): shown under the outline when it is typed, pasted or
 * read from a file. A Vietnamese syllable = a word between spaces (libs/common/script_timing.count_units), read at
 * tts.syllables_per_s (config/studio.yaml, 4.75 — the same default as createForm.longEstimate). '' for no text.
 */
export function readingEstimate(text: string, syllablesPerS = 4.75): string {
  const n = (text.match(/[\p{L}\p{N}]+/gu) ?? []).length;
  if (!n) return '';
  const s = n / syllablesPerS;
  const time = s < 60 ? `${Math.max(1, Math.round(s))} giây` : `${(Math.round(s / 6) / 10).toString().replace('.', ',')} phút`;
  return `≈ ${n} âm tiết · đọc ≈ ${time}`;
}
export const OUTLINE_ACCEPT = '.txt,.md,.docx,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document';
// Placeholders modelled on the owner's story prompt (docs/prompts/story_en.md, 2026-12-07): the original story, characters
// with what they want / fear / look like, the 3-second opening, escalation, a planted clue, the twist, a full ending.
// tests/creative/test_job_outline.py: story.outline_names() reads exactly the characters listed here.
export const OUTLINE_EXAMPLE = `Truyện gốc (tóm tắt hoặc dán nguyên văn): Vy, tiểu thư nhà họ Phạm, chọn Tùng — chàng bán bánh mì đầu hẻm — làm bạn trai giả để thoát hôn ước với Khôi.
Nhân vật:
- Tùng (24 tuổi): bán bánh mì đầu hẻm, thật thà, hay hiểu sai ý người khác. Muốn giữ tiệm của mẹ; sợ bị coi thường. Tóc rối, nốt ruồi dưới mắt trái, áo polo xanh bạc màu.
- Vy (22 tuổi): tiểu thư, lanh lợi, bướng, nói nhanh. Muốn tự chọn người mình yêu; sợ làm mẹ thất vọng. Tóc dài gợn sóng, áo lụa kem.
- Bà Phạm: mẹ Vy, khó tính, giấu một bí mật về tiệm bánh mì.
- Khôi: con nhà giàu, lịch sự bề ngoài, tính toán.
Bối cảnh: Sài Gòn bây giờ, biệt thự nhà họ Phạm và con hẻm nhỏ.
Mở đầu tập 1 (3 giây đầu): Vy kéo tay Tùng vào biệt thự: "Từ giờ anh là bạn trai em. Đừng nói gì hết."
Tập 1: Tùng bị kéo vào bữa tiệc → suýt lộ khi phải kể "chuyện tình" → treo cuối tập: bà Phạm nhìn chằm chằm tấm bảng tên tiệm trên áo Tùng.
Tập 2: Bữa cơm ra mắt — Tùng làm đổ ly rượu lên váy bà Phạm → treo cuối tập: Khôi bí mật chụp ảnh tiệm bánh mì.
…
Manh mối cài sẵn: bà Phạm luôn đeo chiếc nhẫn cũ giống hệt nhẫn trong ảnh cưới của mẹ Tùng.
Cú twist (tập áp chót): bà Phạm và mẹ Tùng từng là bạn thân; tiệm bánh mì là của chung hai người trước khi họ cạch mặt.
Kết: hai bà mẹ làm lành; Tùng giữ được tiệm, Vy chọn anh thật.`;

/** sườn kịch bản & nhân vật of a single video on Tạo video (ADR-0048) */
export const OUTLINE_EXAMPLE_STORY = `Truyện gốc (tóm tắt hoặc dán nguyên văn): Tùng, shipper, giao nhầm bánh cưới tới biệt thự nhà họ Phạm đúng lúc cô dâu Vy định bỏ trốn.
Nhân vật:
- Tùng (24 tuổi): shipper, thật thà, hay hiểu sai ý người khác. Muốn giữ việc; sợ bị đền tiền bánh. Tóc rối, áo khoác xanh.
- Vy (22 tuổi): tiểu thư sắp cưới, lanh lợi, bướng. Muốn thoát hôn ước; sợ làm mẹ thất vọng. Tóc dài gợn sóng, váy trắng.
- Bà Phạm: mẹ Vy, khó tính, giấu một bí mật.
Mở đầu (3 giây đầu): Vy giật hộp bánh khỏi tay Tùng: "Anh là chú rể. Đừng nói gì hết."
Diễn biến: Tùng bị kéo vào tiệc → suýt lộ khi phải phát biểu → bà Phạm nhìn Tùng như đã quen từ trước.
Manh mối cài sẵn: chiếc nhẫn cũ bà Phạm luôn đeo giống hệt nhẫn của mẹ Tùng.
Cú twist: bà Phạm từng là bạn thân của mẹ Tùng — hôn ước được sắp đặt để Vy không bao giờ gặp lại nhà ấy.
Kết: Vy huỷ hôn ước; hai bà mẹ gặp lại nhau sau hai mươi năm.`;
export const OUTLINE_EXAMPLE_FACTS = `Ý 1: Khi ngủ, não dọn "rác" (hệ glymphatic).
Ý 2: Thức trắng 1 đêm → trí nhớ ngắn hạn giảm thế nào.
Ý 3: Ngủ bù cuối tuần có đủ không?
Kết: 1 mẹo dễ làm tối nay.`;
export const outlineHint = (story: boolean) => story
  ? 'Truyện gốc, nhân vật (tên, tuổi, tính cách, muốn gì, sợ gì, ngoại hình), khoảnh khắc mở đầu 3 giây, diễn biến, manh mối cài sẵn, cú twist, kết — viết tự do hoặc chọn file (như ví dụ trong ô). Model GIỮ ĐÚNG những gì bạn viết, chỉ tự nghĩ phần còn trống. Liệt kê nhân vật mỗi người 1 dòng “Tên: …” để studio kiểm tên.'
  : 'Các ý muốn nói và thứ tự, câu muốn giữ, kết… — viết tự do hoặc chọn file. Model bám theo; số liệu vẫn phải có nguồn thật.';

/** "5 tập × ~11 phút ≈ 55 phút máy · ~285k token · chạy liền (không giới hạn video/ngày)" */
export function estimateLine(n: number, est: SeriesEstimate | null | undefined): string {
  if (!est || !n) return '';
  const days = est.limit ? Math.ceil(n / est.limit) : 1;
  return `${n} tập × ~${span(est.work_s)} ≈ ${span(n * est.work_s)} máy · ~${tokens(n * est.tokens)} token · `
    + (est.limit ? `${est.limit} video/ngày → ~${days} ngày` : 'chạy liền (không giới hạn video/ngày)')
    + (est.jobs ? ` · trung bình ${est.jobs} video đã làm` : ' · ước tính mặc định');
}

/** whole series: machine time, tokens (episodes + planning), minutes left */
export function totalsLine(t: SeriesTotals | null | undefined): string {
  if (!t) return '';
  const parts = [`${t.done}/${t.episodes} tập xong`];
  if (t.work_s) parts.push(`⏱ máy ${span(t.work_s)}${t.total_s > t.work_s + 60 ? ` (tính cả chờ: ${span(t.total_s)})` : ''}`);
  if (t.tokens) parts.push(`🔤 ${tokens(t.tokens)} token${t.cost_usd ? ` · $${t.cost_usd.toFixed(2)}` : ''}`);
  if (t.left_s) parts.push(`còn ~${span(t.left_s)} (ước tính)`);
  return parts.join(' · ');
}

const lastPart = (m: string) => m.split(':').pop() ?? m;

/** "Local-AI · gemini-3.1-flash-lite · dự phòng: …", or the default the series falls back to */
export function engineLine(st: Partial<SeriesSettings> = {}): string {
  if (!st.engine) return 'theo mặc định (Trạng thái & cấu hình)';
  const model = st.engine === 'claude' ? st.claude_model : st.engine === 'local' ? st.model : '';
  const fb = st.engine === 'local' && (st.fallback_models ?? []).length ? ` · dự phòng: ${st.fallback_models!.map(lastPart).join(', ')}` : '';
  return `${ENGINE_LABEL[st.engine] ?? st.engine}${model ? ` · ${lastPart(String(model))}` : ''}${fb}`;
}

/** the plan failed because of the model / provider (503, timeout…), not QA → offer another model */
export const modelFailed = (s: Pick<SeriesData, 'plan_issues'>) => (s.plan_issues ?? []).some((i) => i.startsWith('Model lỗi'));

/** facts ⇄ story, plan again: only before any episode is made */
export const modeSwitchable = (s: Pick<SeriesData, 'state' | 'episodes'>, running = false) =>
  !running && ['draft', 'review', 'approved', 'plan_failed'].includes(s.state) && !(s.episodes ?? []).some((e) => e.job);

/** episodes already made (running / paused series keep them as they are) */
export const lockedCount = (eps: SeriesEpisode[] | null | undefined) => (eps ?? []).filter((e) => e.status && e.status !== 'planned').length;

/** the plan can be edited by hand */
export const planEditable = (d: Pick<SeriesDetail, 'series' | 'tasks'>) =>
  ['review', 'approved', 'plan_failed', 'running', 'paused'].includes(d.series.state) && !d.tasks.length && d.series.episodes.length > 0;

/** waiting on the agent chat (planning or making the episodes) */
export const waitingAgent = (d: Pick<SeriesDetail, 'plan_chat' | 'agent_chat' | 'series'>) =>
  (!!d.plan_chat && ['draft', 'plan_failed'].includes(d.series.state)) || !!d.agent_chat;

/** refetchInterval of the series page: 3 s planning / approved, 5 s running, 10 s waiting on the agent, else off */
export function seriesPoll(d: SeriesDetail | undefined): number | false {
  if (!d) return false;
  const agent = waitingAgent(d);
  const live = d.tasks.length > 0 || agent || ['planning', 'approved', 'running'].includes(d.series.state);
  if (!live) return false;
  return d.series.state === 'running' ? POLL.seriesRunning : agent ? POLL.seriesAgent : POLL.series;
}

// ---- plan editor
/** label + hint of an episode's fields, facts vs story */
export const EP_TEXT = {
  facts: {
    question: ['Câu hỏi chính của tập', 'Video trả lời đúng câu hỏi này.'],
    angle: ['Góc kể', 'vd bóc mẽ huyền thoại, thí nghiệm, mẹo áp dụng ngay'],
    recap: ['Câu nhắc tập trước (tuỳ chọn)', '1 câu ≤ 2 giây ngay sau câu mở đầu — không mở video bằng “ở phần trước”.'],
    loop: (k: number): [string, string] => [`Câu hỏi dẫn sang tập ${k}`, `Cuối video hỏi lại ý câu hỏi của tập ${k} để người xem mở tiếp.`],
  },
  story: {
    question: ['Điều người xem muốn biết (tuỳ chọn)', 'Giúp tập xoay quanh 1 xung đột — không hiện trên video.'],
    angle: ['Cách kể / cảm xúc', 'vd hài tình huống, kể qua mắt quản gia, căng thẳng nhịp nhanh'],
    recap: ['Câu nối tập trước (tuỳ chọn)', '1 câu ngắn ngay sau cảnh mở đầu để người mới xem bắt kịp. Trống = model tự viết từ cliffhanger tập trước.'],
    loop: (k: number): [string, string] => [`Cliffhanger → tập ${k}`, 'Tiết lộ, tình huống treo hoặc thoại bỏ lửng — không cần là câu hỏi.'],
  },
} as const;

/** an episode on the editor: text fields as typed (facts / beats joined) */
export interface EpDraft {
  n: number;
  title: string;
  question: string;
  angle: string;
  recap: string;
  open_loop: string;
  facts: string;
  beats: string;
  /** lesson course (ADR-0053 K6): goal + items (one per line) */
  goal?: string;
  items?: string;
  status?: string;
  job?: string | null;
  retries?: number;
}

export interface PlanDraft {
  title: string;
  hashtag: string;
  eps: EpDraft[];
}

export const draftOf = (s: Pick<SeriesData, 'title' | 'hashtag' | 'episodes'>): PlanDraft => ({
  title: s.title ?? '', hashtag: s.hashtag ?? '',
  eps: s.episodes.map((e) => ({
    n: e.n, title: e.title, question: e.question ?? '', angle: e.angle, recap: e.recap ?? '', open_loop: e.open_loop ?? '',
    facts: (e.fact_ids ?? []).join(', '), beats: (e.beats ?? []).join('\n'),
    ...(e.lesson ? { goal: e.lesson.goal, items: e.lesson.items.join('\n') } : {}), status: e.status, job: e.job, retries: e.retries,
  })),
});

/** what the saved plan says (not the episodes' progress): a new value = take a fresh draft */
export const planKey = (s: Pick<SeriesData, 'title' | 'hashtag' | 'episodes'>) =>
  JSON.stringify([s.title, s.hashtag, s.episodes.map((e) => [e.n, e.title, e.question, e.angle, e.recap, e.open_loop, e.fact_ids, e.beats, e.lesson])]);

export const blankEpisode =(n: number): EpDraft => ({
  n, title: 'Tập mới', question: 'Câu hỏi của tập?', angle: 'góc kể', recap: '', open_loop: '', facts: '', beats: '',
});

/** move / remove / add on the editor (made episodes, before `locked`, stay put) */
export function movePlan(eps: EpDraft[], op: 'up' | 'down' | 'remove' | 'add', i = 0): EpDraft[] {
  const out = [...eps];
  if (op === 'up' && i > 0) [out[i - 1], out[i]] = [out[i]!, out[i - 1]!];
  if (op === 'down' && i < out.length - 1) [out[i + 1], out[i]] = [out[i]!, out[i + 1]!];
  if (op === 'remove') out.splice(i, 1);
  if (op === 'add' && out.length < 10) out.push(blankEpisode(out.length + 1));
  return out;
}

/** draft → PUT /plan: from = first episode sent (running series: made ones are not sent) */
export function planBody(p: PlanDraft, from = 0): SeriesPlanBody {
  const t = (x: string) => x.trim();
  return {
    title: t(p.title), hashtag: t(p.hashtag),
    episodes: p.eps.slice(from).map((e) => ({
      title: t(e.title), question: t(e.question), angle: t(e.angle), recap: t(e.recap), open_loop: t(e.open_loop),
      fact_ids: e.facts.split(/[\s,;]+/).filter(Boolean),
      beats: e.beats.split('\n').map((x) => x.trim()).filter(Boolean),
      // a lesson course (ADR-0053 K6): what each lesson teaches — kept through an edit
      ...(e.items !== undefined ? { lesson: { goal: t(e.goal ?? ''), items: e.items.split('\n').map((x) => x.trim()).filter(Boolean) } } : {}),
    })),
  };
}

// ---- create form
/** music: '' = config · ai · library (each episode picks) · track:<name> (one track for all) */
export interface SeriesValues {
  channel: string;
  mode: 'facts' | 'story';
  theme: string;
  outline: string;
  episodes: string;
  duration: string;
  audience: string;
  character: string;
  voice: string;
  music: string;
  engine: string;
  model: string;
  claude_model: string;
  fallbacks: string[];
  auto_retry: string;
  on_fail: 'pause' | 'skip';
  max_tokens: string;
  auto_approve: boolean;
  review_plan: boolean;
}

export const EMPTY_SERIES: SeriesValues = {
  channel: '', mode: 'facts', theme: '', outline: '', episodes: '5', duration: '60', audience: '', character: '', voice: '',
  music: '', engine: '', model: '', claude_model: '', fallbacks: [], auto_retry: '2', on_fail: 'pause', max_tokens: '',
  auto_approve: true, review_plan: true,
};

export const SERIES_PREFILL = ['audience', 'duration', 'character', 'music', 'auto_approve'] as const;

/** what a channel fills in on the series form (its music 'library' = each episode picks a track) */
export function seriesPrefill(data: ChannelsResponse | null | undefined, cid: string): Partial<SeriesValues> {
  const c = channelOf(data, cid);
  const pf = channelPrefill(c);
  const out: Partial<SeriesValues> = {};
  if (pf.audience) out.audience = pf.audience;
  if (pf.duration) out.duration = pf.duration;
  if (pf.character) out.character = pf.character;
  if (typeof pf.auto_approve === 'boolean') out.auto_approve = pf.auto_approve;
  const d = c?.defaults ?? {};
  if (d.music_track) out.music = `track:${d.music_track}`;
  else if (d.music === 'ai' || d.music === 'library') out.music = d.music;
  return out;
}

/** pick a channel: its pre-fill goes in except fields changed by hand; what the last channel filled goes back to blank */
export function applySeriesChannel(v: SeriesValues, data: ChannelsResponse | null | undefined, cid: string,
  touched: ReadonlySet<string>, filled: ReadonlySet<string>): { values: SeriesValues; filled: Set<string> } {
  const pf = seriesPrefill(data, cid);
  const out: Record<string, unknown> = { ...v, channel: cid };
  for (const k of filled) if (!(k in pf) && !touched.has(k)) out[k] = EMPTY_SERIES[k as keyof SeriesValues];
  for (const [k, x] of Object.entries(pf)) if (!touched.has(k)) out[k] = x;
  return { values: out as unknown as SeriesValues, filled: new Set(Object.keys(pf)) };
}

/** engine chat: no model plans — each step waits on the agent */
export const isChat = (engine: string, cat: EngineCatalog | null | undefined) => (engine || cat?.default?.engine) === 'chat';

/** series episode count: 3–10 (docs/SERIES-PLAN.md, backend check_settings) — shown under the field while typing */
export const episodesOk = (v: string) => {
  const n = Number(v);
  return v.trim() !== '' && Number.isInteger(n) && n >= 3 && n <= 10;
};
export const EPISODES_HINT = 'Từ 3 đến 10 tập';

export function checkSeries(v: SeriesValues): string {
  if (v.theme.trim().length < 3) return 'Chủ đề cần ít nhất 3 ký tự.';
  if (!episodesOk(v.episodes)) return 'Số tập 3–10.';
  const d = Number(v.duration);
  if (!Number.isFinite(d) || d < 15 || d > 180) return 'Độ dài mỗi tập 15–180 giây.';
  if (v.outline.length > OUTLINE_MAX) return `Phác thảo tối đa ${OUTLINE_MAX} ký tự.`;
  const m = v.max_tokens.trim() ? Number(v.max_tokens) : null;
  if (m !== null && (!Number.isFinite(m) || m < 1000)) return 'Giới hạn token ≥ 1000 (trống = không giới hạn).';
  return '';
}

export function seriesBody(v: SeriesValues): NewSeriesBody {
  const s = (x: string) => x.trim() || null;
  const local = (v.engine || '') === 'local';
  return {
    theme: v.theme.trim(), outline: s(v.outline), mode: v.mode, episodes: Number(v.episodes) || 5, duration: Number(v.duration) || 60,
    audience: s(v.audience), character: s(v.character), channel: s(v.channel), voice: s(v.voice),
    music: v.music === 'ai' || v.music === 'library' ? v.music : null,
    music_track: v.music.startsWith('track:') ? v.music.slice(6) : null,
    engine: s(v.engine), model: s(v.model), claude_model: s(v.claude_model),
    fallback_models: local || !v.engine ? cleanFallbacks(v.fallbacks) : [],
    auto_approve: v.auto_approve, review_plan: v.review_plan,
    max_tokens: Number(v.max_tokens) || null, auto_retry: Number(v.auto_retry), on_fail: v.on_fail,
  };
}

/** a series' music setting → the select value; and back to the set_music body */
export const musicValue = (music: string | null | undefined) =>
  music === 'ai' || music === 'library' ? music : music ? `track:${music}` : '';
export const musicBody = (v: string) => (v.startsWith('track:') ? { music_track: v.slice(6) } : { music: v });

// ---- model dự phòng (studio/engine.py FALLBACK_KEY): local-ai models tried in order when the model fails
export const FALLBACK_SLOTS = 2;

/** the fallbacks only apply to Local-AI (the picked engine, or the default one) */
export const usesFallbacks = (engine: string | null | undefined, inherit: string | null | undefined) =>
  (engine || inherit || 'claude') === 'local';

/** blanks and repeats dropped, in order */
export const cleanFallbacks = (v: string[]) => v.map((x) => x.trim()).filter((x, i, a) => x && a.indexOf(x) === i).slice(0, FALLBACK_SLOTS);

/** what we propose when none is set: another strong model of the same account, then a strong one of another provider */
export function suggestFallbacks(cat: EngineCatalog | null | undefined, primary: string | null | undefined): string[] {
  const usable = (m: { blocked?: boolean; avoid?: string | null; tier?: string }) => !m.blocked && !m.avoid && m.tier === 'strong';
  const sources = (cat?.local?.sources ?? []).filter((s) => s.external);
  const home = sources.find((s) => s.models.some((m) => m.id === primary));
  const out: string[] = [];
  const same = home?.models.find((m) => usable(m) && m.id !== primary);
  if (same) out.push(same.id);
  const other = sources.filter((s) => s.provider !== home?.provider).flatMap((s) => s.models).find(usable);
  if (other) out.push(other.id);
  return out.slice(0, FALLBACK_SLOTS);
}
