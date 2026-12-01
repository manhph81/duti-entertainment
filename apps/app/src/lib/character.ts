// Nhân vật as data (CharacterCard.js, style.js, LoraPanel.js): the 4-step LoRA path, what runs for it, task params.
import type { CharacterSummary as Character } from '@/api/types';

export const CHARACTER_ID_RE = /^[a-z0-9][a-z0-9-]{1,39}$/;
export const IMAGE_ACCEPT = '.png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp';
export const IMAGE_MAX_MB = 20;
export const DESC_HINT = 'Tiếng Anh, bắt đầu bằng “<Tên>, …” — viết nguyên văn vào mọi cảnh có nhân vật (tuổi, gương mặt, tóc, kính, trang phục).';
export const TRAIN_CONFIRM = 'Train chạy hàng chục giờ trên GPU 6 GB. Trong lúc đó các tác vụ GPU khác (ảnh, render, model local) phải chờ. '
  + 'Gateway phải luôn bật — tắt gateway là dừng train (bấm Train lại sẽ chạy tiếp từ checkpoint gần nhất, mỗi 25 bước). '
  + 'Nên bấm Giải phóng VRAM trước.';

/** tasks that change dataset/ or lora/: while one runs, the others and deleting dataset pictures wait */
export const LOCK_DATASET = ['char_dataset', 'char_prepare', 'char_train', 'char_export'];

export const dir = (c: Character) => `library/characters/${c.id}`;

/** a task of these kinds is running / queued for the character */
export const running = (c: Character, ...kinds: string[]) => (c.tasks ?? []).some((t) => kinds.includes(t.kind));

export interface Step { label: string; done: boolean; hint: string }

/** ref → dataset → train → LoRA */
export function steps(c: Character): Step[] {
  const t = c.train ?? {};
  const min = t.min_images || 10;
  const n = c.dataset ?? 0;
  return [
    { label: 'Ảnh ref', done: !!c.ref, hint: c.ref || 'chọn 1 ảnh mẫu đã ưng' },
    { label: 'Dataset', done: n >= min, hint: `${n} ảnh${n < min ? ` (cần ≥ ${min})` : ''}` },
    { label: 'Train', done: !!t.last_step, hint: t.last_step ? `bước ${t.last_step}${t.steps_total ? `/${t.steps_total}` : ''}` : (t.prepared ? 'đã chuẩn bị' : 'chưa') },
    { label: 'LoRA', done: !!c.lora, hint: c.lora ? 'đang dùng trong cảnh' : 'chưa export' },
  ];
}

/** cover of a card: the ref, else the first picture */
export function coverOf(c: Character): { name: string; mtime?: number } | null {
  const name = c.ref || c.images?.[0]?.name;
  return name ? { name, mtime: c.images?.find((x) => x.name === name)?.mtime } : null;
}

export const trainPct = (c: Character) => {
  const t = c.train ?? {};
  return t.last_step && t.steps_total ? Math.min(100, Math.round((t.last_step / t.steps_total) * 100)) : 0;
};

export interface NewCharacterValues { id: string; name: string; description: string; identity: string; seed: string }

export function checkNewCharacter(v: NewCharacterValues): string | null {
  if (!CHARACTER_ID_RE.test(v.id)) return 'Mã thư mục: chữ thường a-z, số, dấu - (2–40 ký tự).';
  if (!v.name.trim()) return 'Nhập tên.';
  if (v.description.trim().length < 10) return 'Mô tả: ít nhất 10 ký tự.';
  return null;
}

export interface EditCharacterValues {
  name: string; seed: string; strength: string; lora_scale: string; voice: string; description: string; identity: string; prompt: string;
}

export const editValuesOf = (c: Character): EditCharacterValues => ({
  name: c.name ?? '', seed: String(c.seed ?? 4), strength: String(c.strength ?? 0), lora_scale: String(c.lora_scale ?? 1),
  voice: c.voice ?? '', description: c.description ?? '', identity: c.identity ?? '', prompt: c.prompt ?? '',
});

/** the edit form → PUT body (numbers as numbers; the API checks ranges) */
export const editBody = (v: EditCharacterValues) => ({
  name: v.name, description: v.description, identity: v.identity, prompt: v.prompt,
  seed: Number(v.seed), strength: Number(v.strength), lora_scale: Number(v.lora_scale), voice: v.voice ?? '',
});
