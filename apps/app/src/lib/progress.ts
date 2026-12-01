// Progress of the asset step (studio/asset_status.py → progress): the card line + the panel rows (AssetStatus.js).

export interface AssetProgress {
  running?: boolean;
  started?: string | null;
  step?: string | null;
  steps?: Record<string, string>;
  voice?: { done: number; total: number } | null;
  images?: { done: number; todo?: number | null; total?: number; kept?: number; current?: string | null; avg_s?: number | null; left_s?: number | null } | null;
}

export const STEP_LABEL: Record<string, string> = { tts: 'Giọng đọc', images: 'Ảnh AI', stock: 'Video stock', music: 'Nhạc nền' };
export const STEP_ICON: Record<string, string> = { done: '✔', running: '⏳', failed: '✘', skipped: '–', pending: '·' };
export const secs = (s: number) => (s >= 90 ? `${Math.round(s / 60)} phút` : `${Math.round(s)} giây`);

/** "ảnh 3/12 · còn ~20 phút" · "giọng 4/9" · "Nhạc nền" */
export function progressLine(p: AssetProgress | null | undefined): string {
  if (!p) return '';
  const im = p.images ?? null;
  if (p.step === 'images' && im?.todo != null) return `ảnh ${im.done}/${im.todo}${im.left_s ? ` · còn ~${secs(im.left_s)}` : ''}`;
  if (p.step === 'tts' && p.voice?.total) return `giọng ${p.voice.done}/${p.voice.total}`;
  return p.step ? STEP_LABEL[p.step] ?? p.step : '';
}

/** One row per sub-step of a running asset step: icon, name, detail. */
export function progressRows(p: AssetProgress | null | undefined): { key: string; icon: string; label: string; detail: string; state: string }[] {
  if (!p?.running) return [];
  const im = p.images ?? null;
  return Object.entries(p.steps ?? {}).filter(([, st]) => st !== 'skipped').map(([k, st]) => ({
    key: k,
    state: st,
    icon: STEP_ICON[st] ?? '·',
    label: STEP_LABEL[k] ?? k,
    detail: k === 'tts' && p.voice?.total ? `${p.voice.done}/${p.voice.total} đoạn`
      : k === 'images' && im?.todo != null
        ? `${im.done}/${im.todo} ảnh${im.kept ? ` (giữ ${im.kept} ảnh cũ)` : ''}${im.current ? ` · đang vẽ ${im.current}` : ''}${im.avg_s ? ` · ~${secs(im.avg_s)}/ảnh` : ''}${im.left_s ? ` · còn ~${secs(im.left_s)}` : ''}`
        : '',
  }));
}
