// Lồng tiếng truyện (ADR-0059, docs/STORY-DUB-PLAN.md D6) as data: the form → POST /api/jobs body (pipeline story-dub),
// the story's spoken length (same rule as libs/contracts/dub.py estimate_s), the Tách beat songs that can be the video,
// the jobs of the list, the lines table of the job page. Pure: tested in lib/__tests__/dub.test.ts.
import type {
  BeatItem, DubJobBody, DubLines, DubLicence, DubMusicBody, JobCard, LyricPosId, LyricStyleId, MusicLyricAudioKind,
  MusicLyricBgKind, MusicLyricJobBody, MusicTrack, ScriptSection,
} from '@/api/types';

import { syllables } from './editors';
import { duration } from './format';
import { autoPublishBody, type AutoPublishDraft } from './publishAuto';

export const DUB_PIPELINE = 'story-dub';
export const MUSIC_LYRIC_PIPELINE = 'music-lyric';
/** libs/contracts/dub.py STORY_MAX (characters after cleaning) · NewJob.story max_length (raw) */
export const STORY_MAX = 40000;
export const STORY_RAW_MAX = 80000;
export const SENTENCE_PAUSE_S = 0.25;
export const PARAGRAPH_PAUSE_S = 0.7;
export const SYLLABLES_PER_S = 4.75;
/** tts.en.words_per_s (config/studio.yaml): an English story is counted in words (ADR-0062) */
export const EN_WORDS_PER_S = 2.5;
/** same rule as libs/common/script_timing.count_words: "don't" = 1 word */
export const englishWords = (t: string) => (t.match(/[0-9A-Za-zÀ-ỹĐđ]+(?:['’][A-Za-z]+)*/gu) ?? []).length;
export const MUSIC_DB = { min: -24, max: 0, default: -12 } as const;
/** more loops of the video than this gets dull (ADR-0059 consequences): the form warns */
export const MAX_LOOPS = 3;

export const DUB_TABS = [
  { id: 'tao', label: 'Tạo' },
  { id: 'danh-sach', label: 'Danh sách' },
] as const;
export type DubTab = (typeof DUB_TABS)[number]['id'];
export const dubTab = (t: unknown): DubTab => (DUB_TABS.some((x) => x.id === t) ? (t as DubTab) : 'tao');

export const LICENCES: { value: DubLicence; label: string; hint: string }[] = [
  { value: 'mine', label: 'Video của tôi', hint: 'Bạn quay / làm video này — đăng được.' },
  { value: 'licensed', label: 'Có giấy phép', hint: 'Creative Commons, mua bản quyền, được tác giả cho phép — đăng được, caption ghi nguồn.' },
  { value: 'private', label: 'Chỉ dùng riêng (không đăng)', hint: 'Video của người khác, chưa có phép: làm để xem riêng, studio không bao giờ đăng.' },
];

export const FIT_MODES: { value: 'blur' | 'crop'; label: string; hint: string }[] = [
  { value: 'blur', label: 'Phông mờ', hint: 'Giữ trọn hình gốc ở giữa, nền là chính video đó phóng to + làm mờ.' },
  { value: 'crop', label: 'Cắt giữa', hint: 'Phóng to cho kín khung, cắt bớt hai bên (hoặc trên dưới).' },
];

/** nhạc nền (ADR-0061): the video's own sound without its voice · a track of the project's music library */
export type DubMusicKind = 'video' | 'library';
export const MUSIC_KINDS: { value: DubMusicKind; label: string; hint: string }[] = [
  { value: 'video', label: 'Tiếng của video', hint: 'Bỏ lời gốc (Tách beat), giữ nhạc + tiếng động của video.' },
  { value: 'library', label: 'Nhạc thư viện', hint: 'Một bài trong Thư viện nhạc của dự án; tiếng gốc của video bỏ hẳn, không cần tách lời (nhanh hơn).' },
];
/** the Select of the library tracks: '' = the studio picks the track the other jobs used least */
export const musicTrackOptions = (tracks: MusicTrack[] | undefined) => [
  { value: '', label: 'Studio tự chọn (bài ít job dùng nhất)' },
  ...(tracks ?? []).map((t) => ({ value: t.name, label: `${t.name}${t.duration_s ? ` · ${duration(t.duration_s)}` : ''}` })),
];

/** brief.dub → "tiếng của video" / "nhạc thư viện · <bài>" */
export function musicText(dub: { music?: string | null; music_track?: string | null; music_db?: number | null } | null | undefined): string {
  const lib = dub?.music === 'library';
  const what = lib ? `nhạc thư viện · ${dub?.music_track || 'studio tự chọn'}` : 'tiếng của video';
  return `${what} · ${dub?.music_db ?? MUSIC_DB.default} dB`;
}

/** PUT /api/jobs/{id}/dub/music (ADR-0061) */
export function toMusicBody(music: DubMusicKind, track: string, db: number): DubMusicBody {
  return { music, ...(music === 'library' && track ? { music_track: track } : {}), music_db: db };
}

export interface DubValues {
  /** the story's language (ADR-0062): an English story is read by a Kokoro voice, counted in words */
  language: 'vi' | 'en';
  topic: string;
  story: string;
  source: 'link' | 'beat';
  link: string;
  beat_id: string;
  licence: DubLicence | '';
  aspect: '9:16' | '16:9';
  fit_mode: 'blur' | 'crop';
  voice: string;
  subtitles: boolean;
  music_db: number;
  music: DubMusicKind;
  /** a file of library/music ('' = the studio picks) — only with music = library */
  music_track: string;
  /** seconds as typed ('' = not set) */
  start_s: string;
  end_s: string;
  channel: string;
  auto_approve: boolean;
}

export const DUB_EMPTY: DubValues = {
  language: 'vi', topic: '', story: '', source: 'link', link: '', beat_id: '', licence: '', aspect: '9:16', fit_mode: 'blur', voice: '',
  subtitles: true, music_db: MUSIC_DB.default, music: 'video', music_track: '', start_s: '', end_s: '', channel: '', auto_approve: false,
};

// ------------------------------------------------------------------------------------------- the story
const MD_LINE = /^\s{0,3}(#{1,6}\s+|>\s?|[-*+]\s+(?=\S))/;
const EMPH = /(\*\*|__|\*|_|`)(\S(?:.*?\S)?)\1/g;            // **bold** _italic_ `code` → the words (no lookbehind: Hermes)
const SENT = /[.!?…]+["”’)]*(?=\s|$)/g;

/** the story as the studio reads it (libs/contracts/dub.py clean_story): LF, no markdown markers, ≤ 1 empty line */
export function cleanStory(text: string): string {
  const lines = text.replace(/\r\n?/g, '\n').split('\n').map((l) => l.replace(MD_LINE, '').replace(EMPH, '$2').trim());
  return lines.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

export const paragraphs = (story: string) => story.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
const sentencesIn = (p: string) => Math.max(1, (p.match(SENT) ?? []).length);

/** syllables: what the voice's rate counts — syllables of a Vietnamese story, words of an English one (unit says which) */
export interface StoryStats { chars: number; syllables: number; unit: 'âm tiết' | 'từ'; sentences: number; paragraphs: number; seconds: number }

/** the spoken length: syllables (English: words, ADR-0062) at the voice's rate + 0.25 s after each sentence + 0.7 s
 * after each paragraph */
export function storyStats(raw: string, rate?: number, language: 'vi' | 'en' = 'vi'): StoryStats {
  const story = cleanStory(raw);
  const paras = paragraphs(story);
  const sent = paras.reduce((n, p) => n + sentencesIn(p), 0);
  const en = language === 'en';
  const units = en ? englishWords(story) : syllables(story);
  const r = rate || (en ? EN_WORDS_PER_S : SYLLABLES_PER_S);
  const seconds = story ? units / r + sent * SENTENCE_PAUSE_S + paras.length * PARAGRAPH_PAUSE_S : 0;
  return { chars: story.length, syllables: units, unit: en ? 'từ' : 'âm tiết', sentences: sent, paragraphs: paras.length, seconds };
}

/** "≈ 9 phút 36 giây" */
export function minutesText(seconds: number): string {
  const s = Math.round(seconds);
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `≈ ${m ? `${m} phút${r ? ` ${r} giây` : ''}` : `${r} giây`}`;
}

/** a "# Title" line on top of the story (a .md file) → the job's title */
export function titleOf(raw: string): string {
  const first = raw.replace(/\r\n?/g, '\n').split('\n').find((l) => l.trim());
  const m = first ? /^\s{0,3}#{1,6}\s+(.+)$/.exec(first) : null;
  return m ? m[1]!.replace(EMPH, '$2').trim().slice(0, 200) : '';
}

// ------------------------------------------------------------------------------------------- the video
export const isYoutubeLink = (u: string) => /^https?:\/\/((www|m|music)\.)?(youtube\.com|youtu\.be)\/\S+$/i.test(u.trim());
export const isFacebookReelLink = (u: string) => /^https?:\/\/((www|m)\.)?facebook\.com\/reels?\/\d{5,30}\/?(\?\S*)?$/i.test(u.trim());
export const isVideoLink = (u: string) => isYoutubeLink(u) || isFacebookReelLink(u);

/** a Tách beat song can be the video: it has one, or it came from YouTube / Facebook Reel (the studio downloads the video) */
export const beatUsable = (it: Pick<BeatItem, 'has_video' | 'source'>) =>
  !!it.has_video || it.source?.kind === 'youtube' || it.source?.kind === 'facebook';
export const dubBeats = (items: BeatItem[] | undefined) => (items ?? []).filter(beatUsable);
export const beatOption = (it: BeatItem) => ({
  value: it.id,
  label: `${it.title}${it.source?.duration_s ? ` · ${duration(it.source.duration_s)}` : ''}${it.has_video ? ' · có video' : ' · studio tải video'}`,
});

const num = (s: string): number | null => {
  const t = s.trim().replace(',', '.');
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) ? n : NaN;
};

/** how many times the video plays under the story (null = length of the video unknown) */
export function loopsFor(spokenS: number, videoS: number | null | undefined, v: Pick<DubValues, 'start_s' | 'end_s'>): number | null {
  if (!videoS || !spokenS) return null;
  const start = num(v.start_s) || 0;
  const end = Math.min(num(v.end_s) || videoS, videoS);
  const used = end - start;
  return used > 0 ? spokenS / used : null;
}

// ------------------------------------------------------------------------------------------- the request
/** what is wrong before sending ('' = fine) */
export function checkDub(v: DubValues, auto?: AutoPublishDraft): string {
  if (v.topic.trim().length < 3) return 'Tiêu đề truyện cần ít nhất 3 ký tự.';
  const story = cleanStory(v.story);
  if (!story) return 'Dán truyện vào ô Truyện.';
  if (story.length > STORY_MAX || v.story.length > STORY_RAW_MAX) return `Truyện dài ${story.length} ký tự — tối đa ${STORY_MAX}.`;
  if (v.source === 'link') {
    if (!v.link.trim()) return 'Dán link YouTube hoặc Facebook Reel của video nền (hoặc chọn một bài ở Tách beat).';
    if (!isVideoLink(v.link)) return 'Link phải là video YouTube (youtube.com / youtu.be) hoặc Facebook Reel (facebook.com/reel/…).';
  } else if (!v.beat_id) return 'Chọn một bài ở Tách beat.';
  if (!v.licence) return 'Chọn nguồn quyền dùng của video.';
  const start = num(v.start_s);
  const end = num(v.end_s);
  if (Number.isNaN(start) || (start !== null && start < 0)) return 'Bỏ đầu video: số giây ≥ 0.';
  if (Number.isNaN(end) || (end !== null && end <= (start ?? 0))) return 'Chỉ dùng tới: phải sau điểm bắt đầu.';
  if (auto?.on && v.licence === 'private') return 'Video “chỉ dùng riêng” không được tự đăng.';
  return '';
}

/** values → POST /api/jobs (NewJob + DubOptions of services/bff/api.py); no mode / outline / character / cast; music only
 * inside dub (ADR-0061) */
export function toDubBody(v: DubValues, auto?: AutoPublishDraft): DubJobBody {
  const start = num(v.start_s);
  const end = num(v.end_s);
  return {
    topic: v.topic.trim(),
    pipeline: 'story-dub',
    ...(v.language === 'en' ? { language: 'en' as const } : {}),     // ADR-0062: not sent for Vietnamese (body as before)
    story: v.story,
    aspect: v.aspect,
    voice: v.voice.trim() || null,
    channel: v.channel || null,
    auto_approve: v.auto_approve,
    dub: {
      ...(v.source === 'link' ? { link: v.link.trim() } : { beat_id: v.beat_id }),
      licence: v.licence as DubLicence,
      fit_mode: v.fit_mode,
      music_db: v.music_db,
      subtitles: v.subtitles,
      ...(v.music === 'library' ? { music: 'library', ...(v.music_track ? { music_track: v.music_track } : {}) } : {}),
      ...(start !== null && !Number.isNaN(start) && start > 0 ? { start_s: start } : {}),
      ...(end !== null && !Number.isNaN(end) ? { end_s: end } : {}),
    },
    publish_auto: v.licence === 'private' || !auto ? null : autoPublishBody(auto),
  };
}

export const clampDb = (db: number) => Math.min(MUSIC_DB.max, Math.max(MUSIC_DB.min, Math.round(db)));

// ------------------------------------------------------------------------------------------- the jobs
/** a card of GET /api/jobs that says its pipeline (job_card `pipeline`) — undefined = the API does not say it */
export const cardPipeline = (c: JobCard): string | undefined => (typeof c.pipeline === 'string' ? c.pipeline : undefined);
export const dubCards = (items: JobCard[] | undefined) =>
  (items ?? []).filter((c) => cardPipeline(c) === DUB_PIPELINE || cardPipeline(c) === MUSIC_LYRIC_PIPELINE);
/** false when no card of the list carries `pipeline` (older gateway): the list cannot be filtered here */
export const cardsKnowPipeline = (items: JobCard[] | undefined) => (items ?? []).some((c) => cardPipeline(c) !== undefined);

// ------------------------------------------------------------------------------------------- music-lyric (ADR-0065)
export const LYRIC_STYLES: { value: LyricStyleId; label: string; hint: string; preview: string }[] = [
  { value: 'typewriter_left', label: 'Đánh máy giữa-trái', hint: 'Chữ trắng mảnh hiện dần từng từ ở giữa-trái (giống video mẫu).', preview: 'man dem den...' },
  { value: 'karaoke_amber', label: 'Karaoke tô vàng', hint: 'Chữ ở đáy màn hình, tô màu vàng hổ phách theo nhịp hát.', preview: 'Màn đêm đến' },
  { value: 'scroll_3line', label: 'Cuộn 3 dòng', hint: 'Giữa màn hình (kiểu Apple Music): dòng đang hát sáng rõ, trên/dưới mờ.', preview: 'dòng trên\nDÒNG ĐANG HÁT\ndòng dưới' },
  { value: 'pop_center', label: 'Nhấn từng cụm', hint: 'Chữ đậm chính giữa, bật nhẹ khi vào câu và đổi màu từng từ.', preview: 'MÀN ĐÊM ĐẾN' },
  { value: 'minimal_box', label: 'Tối giản + hộp mờ', hint: 'Chữ mảnh vùng an toàn dưới kèm nền đen mờ nhẹ, dễ đọc trên ảnh sáng.', preview: '[ Màn đêm đến ]' },
];

export const LYRIC_POSITIONS: { value: LyricPosId; label: string }[] = [
  { value: 'auto', label: 'Mặc định theo mẫu' },
  { value: 'top', label: 'Phía trên' },
  { value: 'middle', label: 'Giữa màn hình' },
  { value: 'bottom', label: 'Phía dưới' },
];

export const ML_BG_KINDS: { value: MusicLyricBgKind; label: string; hint: string }[] = [
  { value: 'upload_image', label: '1 Ảnh nền tĩnh', hint: 'Tải lên 1 ảnh (.jpg, .png, .webp) — có thể bật chuyển động zoom chậm.' },
  { value: 'upload_video', label: 'Video từ máy', hint: 'Tải lên file video (.mp4, .mov, .webm) làm nền.' },
  { value: 'youtube', label: 'Link YouTube / Reel', hint: 'Studio tải video từ link để làm nền (và lấy nhạc nếu chọn).' },
  { value: 'beat', label: 'Một bài ở Tách beat', hint: 'Dùng video của bài đã có ở tab Tách beat.' },
];

export const ML_AUDIO_KINDS: { value: MusicLyricAudioKind; label: string; hint: string }[] = [
  { value: 'upload', label: 'Tải file nhạc lên', hint: 'File nhạc có lời (.mp3, .wav, .m4a, .flac, .ogg).' },
  { value: 'library', label: 'Nhạc thư viện', hint: 'Một bài trong Thư viện nhạc của dự án.' },
  { value: 'video', label: 'Tiếng gốc của video', hint: 'Giữ nguyên nhạc + lời hát từ video nền (không dùng cho nền ảnh).' },
];

export interface MusicLyricValues {
  topic: string;
  bg_kind: MusicLyricBgKind;
  link: string;
  beat_id: string;
  bg_file: string;
  bg_name: string;
  audio_kind: MusicLyricAudioKind;
  music_track: string;
  audio_file: string;
  audio_name: string;
  lyrics: string;
  lyric_style: LyricStyleId;
  lyric_pos: LyricPosId;
  strip_accents: boolean;
  overlay_dim: number;
  ken_burns: boolean;
  aspect: '9:16' | '16:9';
  fit_mode: 'blur' | 'crop';
  music_db: number;
  start_s: string;
  end_s: string;
  licence: DubLicence | '';
  channel: string;
  auto_approve: boolean;
}

export const MUSIC_LYRIC_EMPTY: MusicLyricValues = {
  topic: '', bg_kind: 'upload_image', link: '', beat_id: '', bg_file: '', bg_name: '',
  audio_kind: 'upload', music_track: '', audio_file: '', audio_name: '',
  lyrics: '', lyric_style: 'typewriter_left', lyric_pos: 'auto', strip_accents: false, overlay_dim: 0.35, ken_burns: true,
  aspect: '9:16', fit_mode: 'blur', music_db: 0, start_s: '', end_s: '', licence: '', channel: '', auto_approve: false,
};

export function checkMusicLyric(v: MusicLyricValues, auto?: AutoPublishDraft): string {
  if (v.topic.trim().length < 3) return 'Tiêu đề video cần ít nhất 3 ký tự.';
  if (v.bg_kind === 'youtube') {
    if (!v.link.trim()) return 'Dán link YouTube hoặc Facebook Reel cho nền video.';
    if (!isVideoLink(v.link)) return 'Link phải là YouTube hoặc Facebook Reel.';
  } else if (v.bg_kind === 'beat' && !v.beat_id) return 'Chọn một bài ở Tách beat.';
  else if ((v.bg_kind === 'upload_image' || v.bg_kind === 'upload_video') && !v.bg_file) {
    return v.bg_kind === 'upload_image' ? 'Tải lên 1 ảnh nền.' : 'Tải lên 1 video nền.';
  }
  if (v.bg_kind === 'upload_image' && v.audio_kind === 'video') {
    return 'Nền ảnh tĩnh không có tiếng gốc — chọn file nhạc hoặc nhạc thư viện.';
  }
  if (v.audio_kind === 'upload' && !v.audio_file) return 'Tải lên file nhạc (.mp3, .wav, .m4a…).';
  if (!v.licence) return 'Chọn nguồn quyền dùng của nền/nhạc.';
  if (auto?.on && v.licence === 'private') return 'Nguồn “chỉ dùng riêng” không được tự đăng.';
  return '';
}

export function toMusicLyricBody(v: MusicLyricValues, auto?: AutoPublishDraft): MusicLyricJobBody {
  const start = num(v.start_s);
  const end = num(v.end_s);
  return {
    topic: v.topic.trim(),
    pipeline: MUSIC_LYRIC_PIPELINE,
    aspect: v.aspect,
    lyrics: v.lyrics.trim() || null,
    channel: v.channel || null,
    auto_approve: v.auto_approve,
    music_lyric: {
      bg_kind: v.bg_kind,
      ...(v.bg_kind === 'youtube' ? { link: v.link.trim() } : {}),
      ...(v.bg_kind === 'beat' ? { beat_id: v.beat_id } : {}),
      ...(v.bg_kind === 'upload_image' || v.bg_kind === 'upload_video' ? { bg_file: v.bg_file } : {}),
      audio_kind: v.audio_kind,
      ...(v.audio_kind === 'library' && v.music_track ? { music_track: v.music_track } : {}),
      ...(v.audio_kind === 'upload' ? { audio_file: v.audio_file } : {}),
      lyric_style: v.lyric_style,
      lyric_pos: v.lyric_pos,
      strip_accents: v.strip_accents,
      overlay_dim: v.overlay_dim,
      ken_burns: v.ken_burns,
      fit_mode: v.fit_mode,
      music_db: v.music_db,
      ...(start !== null && !Number.isNaN(start) && start > 0 ? { start_s: start } : {}),
      ...(end !== null && !Number.isNaN(end) ? { end_s: end } : {}),
      licence: v.licence as DubLicence,
    },
    publish_auto: v.licence === 'private' || !auto ? null : autoPublishBody(auto),
  };
}

// ------------------------------------------------------------------------------------------- the job page
export interface LineRow { id: string; subtitle: string; narration: string; pause: number | null; para: number | null }

/** script.json sections + lines.json (pause, paragraph) → the table rows */
export function lineRows(sections: ScriptSection[] | undefined, lines: DubLines | null | undefined): LineRow[] {
  const meta = new Map((lines?.lines ?? []).map((l) => [l.id, l]));
  return (sections ?? []).map((s) => ({
    id: s.id, subtitle: s.subtitle_text ?? s.narration, narration: s.narration,
    pause: meta.get(s.id)?.pause_after_s ?? null, para: meta.get(s.id)?.para ?? null,
  }));
}

/** the script with the narrations typed in the table (only those changed; subtitle_text stays the story's words) */
export function withNarrations<T extends { sections: ScriptSection[] }>(script: T, edits: Record<string, string>): T {
  return { ...script, sections: script.sections.map((s) => (s.id in edits ? { ...s, narration: edits[s.id]!.trim() } : s)) };
}

/** ids whose typed narration differs from the saved one (an empty one is refused) */
export function changedLines(sections: ScriptSection[], edits: Record<string, string>): { changed: string[]; empty: string[] } {
  const changed: string[] = [];
  const empty: string[] = [];
  for (const s of sections) {
    const e = edits[s.id];
    if (e === undefined || e.trim() === s.narration) continue;
    if (!e.trim()) empty.push(s.id);
    else changed.push(s.id);
  }
  return { changed, empty };
}

export const LICENCE_SHORT: Record<string, string> = { mine: 'video của tôi', licensed: 'có giấy phép', private: 'chỉ dùng riêng (không đăng)' };
