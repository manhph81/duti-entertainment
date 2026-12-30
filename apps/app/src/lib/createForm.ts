// The "Tạo video" form as data (CreateVideoForm.js + ChannelForm.js prefill of the old UI): values → POST /api/jobs body,
// and what a channel pre-fills (except the fields the person changed by hand).
import type { ChannelsResponse, ChannelSummary, NewJobBody, VoicesResponse } from '@/api/types';
import type { AnimMode, LessonKind } from '@/lib/anim';
import { OUTLINE_MAX } from '@/lib/series';

/** Loại video (ADR-0043): kiến thức có nguồn · truyện ngắn hư cấu (brief.mode story) · hoạt hình 2D (pipeline animation) */
export type VideoKind = 'facts' | 'story' | 'animation';
export const VIDEO_KINDS: { value: VideoKind; label: string; hint: string }[] = [
  { value: 'facts', label: '📚 Kiến thức có nguồn', hint: 'Research có nguồn → 3 góc video → kịch bản: mọi con số có nguồn.' },
  { value: 'story', label: '📖 Truyện ngắn hư cấu', hint: 'Nhân vật + tình huống + twist + kết trong 1 video — không số liệu, không nguồn.' },
  { value: 'animation', label: '🎬 Hoạt hình 2D', hint: 'Nhân vật hoạt hình (đã duyệt) diễn và nói thoại — như trang Làm hoạt hình 2D.' },
];

/** Ngôn ngữ của video: 📖 truyện lẻ (ADR-0049), 🎭 hoạt hình 2D + 🎙 lồng tiếng (ADR-0062) — app / LINE vẫn tiếng Việt */
export type VideoLanguage = 'vi' | 'en';
export const LANGUAGES: { value: VideoLanguage; label: string; hint: string }[] = [
  { value: 'vi', label: '🇻🇳 Tiếng Việt', hint: 'Lời đọc, phụ đề, caption tiếng Việt (giọng VieNeu).' },
  { value: 'en', label: '🇬🇧 English', hint: 'Lời đọc, phụ đề, chữ trên cảnh, caption tiếng Anh (giọng Kokoro). Ý tưởng / sườn nhập tiếng Anh hay tiếng Việt đều được.' },
];
const KOKORO_LIBRARY = 'Kokoro · English';
export const VOICE_LIBRARY_NAMES: Record<string, string> = {
  vieneu: 'VieNeu-TTS',
  zerotts: 'ZeroTTS',
  kokoro: KOKORO_LIBRARY,
};

export interface VoiceChoice {
  id: string;
  label: string;
  group: string;
  provider: string;
}

/** Kokoro-82M voices for an English video (libs/contracts/tasks.py KOKORO_VOICES): a… American, b… British */
export const KOKORO_VOICES: { id: string; label: string }[] = [
  { id: 'af_heart', label: 'af_heart · nữ, Mỹ (mặc định)' },
  { id: 'af_bella', label: 'af_bella · nữ, Mỹ' },
  { id: 'am_michael', label: 'am_michael · nam, Mỹ' },
  { id: 'am_adam', label: 'am_adam · nam, Mỹ' },
  { id: 'bf_emma', label: 'bf_emma · nữ, Anh' },
  { id: 'bm_george', label: 'bm_george · nam, Anh' },
  // ADR-0062: one voice per cartoon character (puppet voice_en)
  { id: 'af_nicole', label: 'af_nicole · nữ, Mỹ, thì thầm' },
  { id: 'af_sarah', label: 'af_sarah · nữ, Mỹ' },
  { id: 'af_sky', label: 'af_sky · nữ, Mỹ, trẻ' },
  { id: 'af_nova', label: 'af_nova · nữ, Mỹ' },
  { id: 'am_eric', label: 'am_eric · nam, Mỹ' },
  { id: 'am_liam', label: 'am_liam · nam, Mỹ, trẻ' },
  { id: 'am_puck', label: 'am_puck · nam, Mỹ, tinh nghịch' },
  { id: 'bf_isabella', label: 'bf_isabella · nữ, Anh' },
  { id: 'bm_lewis', label: 'bm_lewis · nam, Anh, trầm' },
];
/** tts.en.words_per_s (config/studio.yaml) — the English estimate counts words */
export const EN_WORDS_PER_S = 2.5;

/** music: '' = ask at the music step · 'track' = a library track · 'ai' = AI music */
export interface CreateValues {
  channel: string;
  kind: VideoKind;
  /** ngôn ngữ của video (ADR-0049); 'en' only counts for a story */
  language: VideoLanguage;
  cast: string[];
  aspect: '9:16' | '16:9';
  topic: string;
  /** sườn kịch bản & nhân vật (ADR-0048), not for animation */
  outline: string;
  audience: string;
  duration: string;
  character: string;
  voice: string;
  music: '' | 'track' | 'ai';
  music_track: string;
  engine: string;
  model: string;
  claude_model: string;
  auto_approve: boolean;
  /** hoạt hình: Giải mã · Kể chuyện · Dạy học · Đạo đức & an toàn (ADR-0053 K4) */
  anim_mode: AnimMode;
  lesson_kind: LessonKind;
}

export const EMPTY: CreateValues = {
  channel: '', kind: 'facts', language: 'vi', cast: [], aspect: '9:16', topic: '', outline: '', audience: '', duration: '60', character: '', voice: '', music: '', music_track: '',
  engine: '', model: '', claude_model: '', auto_approve: false, anim_mode: 'facts', lesson_kind: 'letters',
};

/** fields a channel fills in */
export const PREFILL = ['audience', 'duration', 'character', 'music', 'music_track', 'auto_approve'] as const;
type PrefillKey = (typeof PREFILL)[number];

const ready = (c: ChannelSummary | null | undefined): c is ChannelSummary => !!c && !c.error && !c.draft;

/** the channel picked on the form ('' = the default one) when it is usable, else null */
export function channelOf(data: ChannelsResponse | null | undefined, cid = ''): ChannelSummary | null {
  const id = cid || data?.default;
  return (data?.channels ?? []).find((c) => c.id === id && ready(c)) ?? null;
}

/** usable channels for the select + drafts shown disabled */
export function channelOptions(data: ChannelsResponse | null | undefined) {
  const all = (data?.channels ?? []).filter((c) => !c.error);
  const def = all.find((c) => c.id === data?.default && ready(c));
  return [
    { value: '', label: def ? `Mặc định (${def.name || def.id})` : 'Không theo kênh nào' },
    ...all.filter(ready).map((c) => ({ value: c.id, label: c.name || c.id })),
    ...all.filter((c) => c.draft).map((c) => ({ value: c.id, label: `${c.name || c.id} — nháp, chưa dùng được`, disabled: true })),
  ];
}

/**
 * What a channel pre-fills. Not the voice: the channel's tts_voice already applies to every job made for it.
 * The channel's music 'library' = for one video "ask at the step".
 */
export function channelPrefill(c: ChannelSummary | null): Partial<CreateValues> {
  if (!ready(c)) return {};
  const d = c.defaults ?? {};
  const out: Partial<CreateValues> = {};
  if (d.audience) out.audience = d.audience;
  if (d.duration_s) out.duration = String(d.duration_s);
  if (d.character) out.character = d.character;
  if (d.music_track) {
    out.music = 'track';
    out.music_track = d.music_track;
  } else if (d.music) out.music = d.music === 'ai' ? 'ai' : '';
  if (typeof d.auto_approve === 'boolean') out.auto_approve = d.auto_approve;
  return out;
}

/**
 * Pick a channel: its pre-fill goes in, except the fields changed by hand; what the previous channel filled and this
 * one does not goes back to the blank value.
 */
export function applyChannel(values: CreateValues, data: ChannelsResponse | null | undefined, cid: string,
  touched: ReadonlySet<string>, filled: ReadonlySet<string>): { values: CreateValues; filled: Set<string> } {
  const pf = channelPrefill(channelOf(data, cid));
  const out: CreateValues = { ...values, channel: cid };
  for (const k of filled) {
    if (!(k in pf) && !touched.has(k)) (out as unknown as Record<string, unknown>)[k] = EMPTY[k as PrefillKey];
  }
  for (const [k, v] of Object.entries(pf)) if (!touched.has(k)) (out as unknown as Record<string, unknown>)[k] = v;
  return { values: out, filled: new Set(Object.keys(pf)) };
}

/**
 * The channel's track is not in the music library (deleted, another machine): back to "ask at the music step", and
 * the name that is gone. The API answers 404 for a missing track and the "track" choice is not even shown when the
 * library is empty — the form would fail with "Not Found" for a choice the person cannot see. null = nothing to do.
 */
export function dropMissingTrack(v: CreateValues, library: readonly string[] | undefined): { values: CreateValues; gone: string } | null {
  if (!library || v.music !== 'track' || !v.music_track || library.includes(v.music_track)) return null;
  return { values: { ...v, music: '', music_track: '' }, gone: v.music_track };
}

/** an English video: a 📖 story (ADR-0049) or a 🎭 cartoon (ADR-0062) — a language picked then the kind changed to
 * another = Vietnamese */
export const englishVideo = (v: Pick<CreateValues, 'kind' | 'language'>) =>
  v.language === 'en' && (v.kind === 'story' || v.kind === 'animation');

/** values → POST /api/jobs (readForm of the old form) */
export function toBody(v: CreateValues): NewJobBody {
  const duration = Number(v.duration);
  const s = (x: string) => x.trim() || null;
  if (v.kind === 'animation') {        // the cartoon's puppets speak with their own voices: no character / voice / music here
    return {
      topic: v.topic.trim(), audience: s(v.audience), duration: Number.isFinite(duration) && duration ? duration : null,
      channel: s(v.channel), engine: s(v.engine), model: s(v.model), claude_model: s(v.claude_model), auto_approve: v.auto_approve,
      pipeline: 'animation', cast: v.cast, aspect: v.aspect,
      ...(englishVideo(v) ? { language: 'en' } : {}),     // each character's Kokoro voice reads it (ADR-0062)
      // Giải mã sends no mode (the body as before); the kinds for children say theirs (ADR-0053 K4)
      ...(v.anim_mode !== 'facts' ? { mode: v.anim_mode, ...(v.anim_mode === 'lesson' ? { lesson_kind: v.lesson_kind } : {}) } : {}),
    };
  }
  return {
    ...(v.kind === 'story' ? { mode: 'story' } : {}),
    ...(englishVideo(v) ? { language: 'en' } : {}),       // not sent for Vietnamese: the body stays as before (golden P-2)
    topic: v.topic.trim(),
    ...(v.outline.trim() ? { outline: v.outline } : {}),
    audience: s(v.audience),
    duration: Number.isFinite(duration) && duration ? duration : null,
    character: s(v.character),
    channel: s(v.channel),
    music: v.music === 'ai' ? 'ai' : null,
    music_track: v.music === 'track' ? s(v.music_track) : null,
    engine: s(v.engine),
    model: s(v.model),
    claude_model: s(v.claude_model),
    voice: voiceFor(v),
    auto_approve: v.auto_approve,
  };
}

/** the picked voice when it belongs to the video's language (a Kokoro voice for English, any other for Vietnamese) */
function voiceFor(v: CreateValues): string | null {
  const id = v.voice.trim();
  const kokoro = KOKORO_VOICES.some((x) => x.id === id);
  return id && kokoro === englishVideo(v) ? id : null;
}

/** what is wrong with the values before sending ('' = fine) */
export function checkValues(v: CreateValues): string {
  if (v.topic.trim().length < 3) return v.kind === 'story' ? 'Ý tưởng truyện cần ít nhất 3 ký tự.' : 'Chủ đề cần ít nhất 3 ký tự.';
  if (v.kind !== 'animation' && v.outline.trim().length > OUTLINE_MAX) return `Sườn kịch bản tối đa ${OUTLINE_MAX} ký tự (đang có ${v.outline.trim().length}).`;
  if (v.kind === 'animation' && (v.cast.length < 2 || v.cast.length > 4)) return 'Hoạt hình 2D: chọn 2–4 nhân vật.';
  const d = Number(v.duration);
  const max = maxDuration(v.kind);
  if (v.duration.trim() && (!Number.isFinite(d) || d < 15 || d > max)) {
    return max > SHORT_MAX_S ? `Độ dài 15–${max} giây (truyện dài tối đa ${max / 60} phút).` : `Độ dài 15–${SHORT_MAX_S} giây.`;
  }
  return '';
}

/** ADR-0050: only a single 📖 story runs longer than a Short — up to 12 minutes */
export const SHORT_MAX_S = 180;
export const LONG_STORY_MAX_S = 720;
export const LONG_PRESETS = [300, 480, 600, 720] as const;
export const maxDuration = (kind: VideoKind) => (kind === 'story' ? LONG_STORY_MAX_S : SHORT_MAX_S);

/**
 * what a long story costs on the machine (ADR-0050 §2, §6): ≈ 1 AI picture / 18 s (≤ 40) at 5–7 min each; '' = a Short.
 * language 'en' (ADR-0049): the narration is counted in words at tts.en.words_per_s instead of syllables.
 */
export function longEstimate(seconds: number, syllablesPerS = 4.75, language: VideoLanguage = 'vi'): string {
  if (!Number.isFinite(seconds) || seconds <= SHORT_MAX_S) return '';
  const images = Math.min(40, Math.ceil(seconds / 18));
  const h = (min: number) => Math.round((images * min) / 6) / 10;
  const said = language === 'en' ? `≈ ${Math.round(seconds * EN_WORDS_PER_S)} từ tiếng Anh lời đọc`
    : `≈ ${Math.round(seconds * syllablesPerS)} âm tiết lời đọc`;
  const out = [`≈ ${images} ảnh AI · ≈ ${h(5)}–${h(7)} giờ tạo ảnh`, said,
    'đăng YouTube / Facebook dạng video thường (không phải Shorts / Reels)'];
  if (seconds > 600) out.push('TikTok chỉ nhận ≤ 10 phút');
  return out.join(' · ');
}

/** TTS voices grouped by library (VieNeu-TTS, ZeroTTS, Kokoro · English); English video uses Kokoro only (ADR-0049) */
export const voicesOf = (data: VoicesResponse | null | undefined, language: VideoLanguage = 'vi'): VoiceChoice[] => {
  const kokoro = KOKORO_VOICES.map((v) => ({ ...v, group: KOKORO_LIBRARY, provider: 'kokoro' }));
  if (language === 'en') return kokoro;
  const lists = data?.lists ?? {};
  const active = data?.tts?.provider || 'vieneu';
  const providers = [active, ...Object.keys(lists).filter((p) => p !== active)];
  const out: VoiceChoice[] = [];
  for (const prov of providers) {
    const group = VOICE_LIBRARY_NAMES[prov] || prov;
    for (const v of lists[prov]?.voices ?? []) {
      out.push({ id: v.id, label: v.label || v.id, group, provider: prov });
    }
  }
  return [...out, ...kokoro];
};
