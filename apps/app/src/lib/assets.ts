// "Hiện tại" of bước Giọng · ảnh · nhạc (AssetStatus.js): what exists and is still valid, the job's voice choice, which AI
// pictures to draw this time, and what pressing the button will do — so nobody starts 55 minutes of pictures unknowingly.
import type { AssetStatus, SceneRow } from '@/api/types';

import { duration } from './format';

type Voice = NonNullable<AssetStatus['voice']>;
export type ItemState = 'ok' | 'stale' | 'missing' | '';

/** minutes for n AI pictures: seconds per picture measured on this machine (image_s), else the 5-minute guess */
export const imageMinutes = (n: number, st: AssetStatus | null | undefined) =>
  n ? Math.max(1, Math.round((n * (st?.image_s || (st?.image_min || 5) * 60)) / 60)) : 0;
export const perImage = (st: AssetStatus | null | undefined) =>
  st?.image_s ? (st.image_s < 90 ? `~${Math.round(st.image_s)} giây/ảnh` : `~${Math.round(st.image_s / 60)} phút/ảnh`) : '~5 phút/ảnh';

export const listShort = (ids: string[], max = 6) => (ids.length > max ? `${ids.slice(0, max).join(', ')} +${ids.length - max}` : ids.join(', '));

export const voiceSource = (v: Voice) =>
  ({ job: 'giọng riêng job này', character: `giọng của nhân vật ${v.character ?? ''}`.trim(), channel: 'giọng của kênh', config: 'giọng mặc định (config)' } as Record<string, string>)[v.source ?? ''] ?? '';

/** the voice that would read the job after the choice ('' = keep, '@default' = drop the job's own voice) */
export const targetVoice = (v: Voice, choice: string) => (choice === '@default' ? (v.character_voice || v.config_voice || v.voice) : choice || v.voice);

export function sceneState(st: AssetStatus | null | undefined, id: string): ItemState {
  const im = st?.images;
  if (!im) return '';
  return im.stale.includes(id) ? 'stale' : im.missing.includes(id) ? 'missing' : im.ok.includes(id) ? 'ok' : '';
}

/** ADR-0050: a scene that shows an earlier picture again (same_image_as) is a copy — not a picture to draw or count */
export function ownImages<T extends { ok: string[]; stale: string[]; missing: string[]; reused?: string[] }>(im: T): T {
  const copies = new Set(im.reused ?? []);
  const own = (xs: string[]) => xs.filter((x) => !copies.has(x));
  return { ...im, ok: own(im.ok), stale: own(im.stale), missing: own(im.missing) };
}

/** AI-image scenes of the plan that have a state, and the ones to draw by default (missing / stale) */
export function imageChoices(st: AssetStatus | null | undefined, scenes: SceneRow[] | undefined) {
  const ai = (scenes ?? []).filter((x) => x.visual_type === 'ai_image' && sceneState(st, x.id));
  return { ai, todo: ai.filter((x) => sceneState(st, x.id) !== 'ok').map((x) => x.id) };
}

/** ticks → task params: scenes = missing / stale ticked, redo = matching ones ticked, no_images = none ticked */
export function imageParams(st: AssetStatus | null | undefined, ticked: string[]) {
  const todo = ticked.filter((id) => sceneState(st, id) !== 'ok');
  const redo = ticked.filter((id) => sceneState(st, id) === 'ok');
  return { scenes: todo.join(','), redo: redo.join(','), no_images: ticked.length ? '' : '1', pick: { todo: todo.length, redo: redo.length } };
}

export interface PlanChoice { only?: string; force?: boolean; music?: string; voice?: string; released?: boolean; pick?: { todo: number; redo: number } | null }

/** "Bấm nút sẽ: đọc 3 đoạn giọng · vẽ 5 ảnh (~25 phút) · giữ nhạc." */
export function assetPlan(st: AssetStatus | null | undefined, { only = '', force = false, music = '', voice = '', released = false, pick = null }: PlanChoice = {}): string {
  if (!st || st.error) return '';
  const parts: string[] = [];
  const v = st.voice;
  const im = st.images ? ownImages(st.images) : st.images;
  if ((only === '' || only === 'tts') && v) {
    const target = targetVoice(v, voice);
    const changed = target !== v.voice;
    const n = force || changed ? v.total : v.missing.length + v.stale.length;
    const made = v.ok.length + v.stale.length > 0;
    parts.push(changed ? `đọc lại ${n} đoạn bằng giọng ${target}${made ? ` (Dựng · Render · Caption thành chưa làm${released ? ', mở bản nháp' : ''})` : ''}`
      : n ? `đọc ${n} đoạn giọng` : 'giữ giọng đọc');
  }
  if ((only === '' || only === 'images') && im) {
    const n = pick ? pick.todo + pick.redo : force ? im.total : im.missing.length + im.stale.length;
    const left = pick ? im.missing.length + im.stale.length - pick.todo : 0;
    parts.push(n ? `vẽ ${n} ảnh (~${imageMinutes(n, st)} phút)${left > 0 ? ` · ${left} ảnh còn thiếu để lần sau` : ''}`
      : pick && im.missing.length + im.stale.length ? 'chưa vẽ ảnh nào' : 'giữ ảnh');
  }
  if (only === '' || only === 'music') {
    if (music === 'skip') parts.push('bỏ qua nhạc');
    else if (st.music?.file && !force && music !== 'ai') parts.push('giữ nhạc');
    else parts.push(`tạo nhạc: ${music === 'ai' ? 'AI tạo (ACE-Step)' : st.music?.default_source === 'file' ? 'nhạc có sẵn (theo config)' : 'AI tạo (theo config)'}`);
  }
  return `Bấm nút sẽ: ${parts.join(' · ')}${only === '' || only === 'music' ? '' : ' · nhạc giữ nguyên'}.`;
}

/** a voice change that redoes finished steps → the confirm text, else '' */
export function voiceConfirm(v: Voice | null | undefined, choice: string, released: boolean): string {
  if (!v || !choice) return '';
  const target = targetVoice(v, choice);
  if (target === v.voice || v.ok.length + v.stale.length === 0) return '';
  return [`Đổi giọng ${v.voice} → ${target} cho job này: đọc lại cả ${v.total} đoạn.`,
    'Các bước Dựng, Render, Caption thành “chưa làm”; giọng cũ được giữ trong lịch sử bước Giọng · ảnh · nhạc.',
    released ? 'Job đã phát hành → mở bản nháp; bản phát hành vẫn xem / tải được.' : ''].filter(Boolean).join('\n');
}

/** the rows of "Hiện tại": [title, tone, main, sub] */
export function assetNow(st: AssetStatus | null | undefined): { key: string; title: string; ok: boolean | null; main: string; sub: string }[] {
  if (!st || st.error) return [];
  const v = st.voice;
  const im = st.images ? ownImages(st.images) : st.images;
  const mu = st.music ?? {};
  const counts = (x: { stale: string[]; missing: string[] }, redo: string) =>
    `${x.stale.length ? ` · ${x.stale.length} cần ${redo} (${listShort(x.stale)})` : ''}${x.missing.length ? ` · ${x.missing.length} chưa có (${listShort(x.missing)})` : ''}`;
  const ch = im?.character;
  return [
    !v ? { key: 'voice', title: 'Giọng đọc', ok: null, main: 'chưa có kịch bản', sub: '' } : {
      key: 'voice', title: 'Giọng đọc', ok: !v.missing.length && !v.stale.length, main: `${v.ok.length}/${v.total} đoạn có giọng${counts(v, 'đọc lại')}`,
      sub: `${v.provider} · ${v.voice}${v.source ? ` — ${voiceSource(v)}` : ''}${v.made_with && (v.made_with.voice !== v.voice || v.made_with.provider !== v.provider)
        ? ` (giọng đã đọc: ${v.made_with.voice} → đoạn nào đọc lại sẽ dùng giọng mới)` : ''}${v.seconds ? ` · tổng ${duration(v.seconds)}` : ''}`,
    },
    !im ? { key: 'images', title: 'Ảnh AI', ok: null, main: 'chưa có kế hoạch cảnh', sub: '' } : {
      key: 'images', title: 'Ảnh AI', ok: !im.missing.length && !im.stale.length, main: `${im.ok.length}/${im.total} cảnh có ảnh${im.reused?.length ? ` · ${im.reused.length} cảnh dùng lại ảnh` : ''}${counts(im, 'vẽ lại')}`,
      sub: `Z-Image (mflux)${ch ? ` · nhân vật ${ch.name} ở ${ch.scenes.length} cảnh, seed ${ch.seed}${ch.lora ? ', có LoRA' : ', chưa LoRA (mặt chỉ na ná)'}` : ''} · ${im.text_cards ?? 0} thẻ chữ (vẽ lúc render)`,
    },
    {
      key: 'music', title: 'Nhạc', ok: !!mu.file,
      main: mu.file ? `có — ${mu.label || 'không rõ nguồn'}${mu.cut ? ` · cắt ${duration(mu.cut.from_s)} → ${duration(mu.cut.from_s + mu.cut.length_s)}` : ''}${mu.duration_s ? ` · ${duration(mu.duration_s)}` : ''}` : 'chưa có',
      sub: mu.file ? '' : `Tạo lúc này sẽ theo config: ${mu.default_source === 'file' ? 'nhạc có sẵn (thư viện)' : 'AI tạo (ACE-Step, rất lâu lần đầu)'}`,
    },
  ];
}
