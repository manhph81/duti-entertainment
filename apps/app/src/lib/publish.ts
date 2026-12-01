// Đăng bài of one job (PublishDialog.js, docs/PUBLISH-PLAN.md §6) as data: labels, what is picked → the check body,
// when "Đăng" may be pressed, the confirm text. Nothing is posted by the dialog: the task "publish" checks it all again.
import type { PostCheck, PostCheckBody, PostRecord } from '@/api/types';

import type { Tone } from './format';
import { fmtWhen, relative } from './schedule';

export const PLATFORMS = ['youtube', 'facebook', 'tiktok'];
export const LABEL: Record<string, string> = { youtube: 'YouTube Shorts', facebook: 'Facebook Reels', tiktok: 'TikTok' };
export const YT_PRIVACY: Record<string, string> = { private: 'Riêng tư', unlisted: 'Không công khai', public: 'Công khai' };
export const TT_PRIVACY: Record<string, string> = {
  PUBLIC_TO_EVERYONE: 'Mọi người', MUTUAL_FOLLOW_FRIENDS: 'Bạn bè', FOLLOWER_OF_CREATOR: 'Người theo dõi', SELF_ONLY: 'Chỉ mình tôi',
};
export const STATE: Record<string, [string, Tone]> = {
  uploading: ['Đang tải / bị ngắt', 'amber'], processing: ['Đang xử lý', 'sky'], scheduled: ['Đã hẹn giờ', 'indigo'],
  inbox: ['Trong hộp nháp TikTok', 'indigo'], published: ['Đã đăng', 'emerald'], failed: ['Lỗi', 'red'], cancelled: ['Đã huỷ', 'gray'],
};
/** how the AI label is set, per platform: [text, warn] */
export const LABEL_HOW: Record<string, [string, boolean]> = {
  auto: ['studio tự bật khi đăng', false], app: ['bạn bật trong app TikTok lúc bấm đăng', true], manual: ['bạn bật tay ngay sau khi đăng', true],
};
export const NEW_PLAYLIST = '__new';

/** what the person picked in the dialog */
export interface PublishPick {
  to: string[];
  caption: number | null;
  privacy: Record<string, string>;
  edits: Record<string, Record<string, string>>;
  at: string;
  scheduling: boolean;
  again: boolean;
}

export function checkBody(p: PublishPick, confirmed: boolean): PostCheckBody {
  return { to: p.to, caption: p.caption, privacy: p.privacy, edits: p.edits, at: p.at || null, again: p.again, confirmed };
}

/** every item of the checklist is ticked (by index; an untouched / reset item is not) */
export const checklistDone = (res: PostCheck | null | undefined, ticks: boolean[]) => !!res && (res.checklist ?? []).every((_, i) => !!ticks[i]);

export function canPost(res: PostCheck | null | undefined, p: PublishPick): boolean {
  if (!res || !p.to.length || (res.blocks ?? []).length) return false;
  if (p.scheduling && !p.at) return false;                       // "Hẹn giờ" picked but no time yet
  return p.to.every((x) => res.posts?.[x]?.ok);
}

/** a post the platform still changes by itself (processing → published, a TikTok draft waiting in the inbox) */
export const waiting = (history: PostRecord[] | undefined) => (history ?? []).some((x) => ['processing', 'inbox'].includes(x.state));

/** another caption: hand-edited text goes, the YouTube thumbnail / playlist choice stays */
export function keepExtras(edits: PublishPick['edits']): PublishPick['edits'] {
  const { title: _t, text: _x, ...extras } = edits.youtube ?? {};
  return Object.keys(extras).length ? { youtube: extras } : {};
}

/** the playlist choice → the youtube edits (id + title, or the name of a new one typed later) */
export function playlistEdits(edits: PublishPick['edits'], value: string, lists: { id: string; title: string }[]): PublishPick['edits'] {
  const { playlist_id: _i, playlist_title: _t, playlist_new: _n, ...y } = edits.youtube ?? {};
  if (value && value !== NEW_PLAYLIST) Object.assign(y, { playlist_id: value, playlist_title: lists.find((x) => x.id === value)?.title ?? '' });
  if (value === NEW_PLAYLIST) Object.assign(y, { playlist_new: '' });
  return { ...edits, youtube: y };
}

export const playlistValue = (edits: PublishPick['edits']) =>
  edits.youtube?.playlist_new !== undefined ? NEW_PLAYLIST : edits.youtube?.playlist_id ?? '';

/** confirm text before posting */
export function postConfirm(id: string, res: PostCheck, p: PublishPick, now: Date = new Date()): { title: string; text: string; confirmLabel: string } {
  const lines = p.to.map((x) => `• ${LABEL[x]}${x === 'youtube' ? ` — ${YT_PRIVACY[res.posts.youtube?.post?.privacy ?? ''] ?? ''}` : ''}${x === 'tiktok' && res.defaults.tiktok_mode === 'inbox' ? ' — vào hộp nháp, bấm đăng trong app' : ''}`);
  return {
    title: `Đăng #${id}?`, confirmLabel: p.at ? 'Hẹn đăng' : 'Đăng',
    text: `${lines.join('\n')}\n${p.at ? `Hẹn: ${fmtWhen(p.at)} (${relative(p.at, now)})` : 'Đăng ngay'}\n\nBài đăng ra ngoài — studio không tự rút lại được.`,
  };
}

/** task params of "publish" (confirmed = the ticks, never forced) */
export function postParams(id: string, p: PublishPick): Record<string, string | Record<string, unknown>> {
  const out: Record<string, string | Record<string, unknown>> = { job: id, to: p.to.join(','), confirmed: '1' };
  if (p.caption) out.caption = String(p.caption);
  if (Object.keys(p.privacy).length) out.privacy = p.privacy;
  if (Object.keys(p.edits).length) out.edits = p.edits;
  if (p.at) out.at = p.at;                                    // local "YYYY-MM-DDTHH:mm", as the old dialog sent it
  if (p.again) out.again = '1';
  return out;
}

export const cancelText = (platform: string) => (platform === 'facebook' ? 'Facebook: xoá Reel đang hẹn giờ khỏi Page (chưa ai thấy).'
  : platform === 'youtube' ? 'YouTube: bỏ giờ hẹn, video ở lại chế độ riêng tư trên kênh.' : 'TikTok: bỏ khỏi hàng chờ, chưa gửi gì.');
