// Hướng dẫn tạo app đăng bài (PublishSetupView.js): the doc's links, the values to paste, what this machine lacks.
import { siteFileUrl, siteZipUrl } from '@/api/files';
import type { PublishAccount, PublishGuide } from '@/api/types';

export const STEP: Record<string, string> = { youtube: 'mục 1', facebook: 'mục 2', tiktok: 'mục 3' };
export const SITE = 'https://manhph81.github.io/ai-film-studio-site/';
/** the doc's heading of each platform (the "mục n ↓" button jumps there) */
export const PLATFORM_HEADING: Record<string, RegExp> = { youtube: /^md-1-youtube/, facebook: /^md-2-facebook/, tiktok: /^md-3-tiktok/ };

/** ../site/x → download from the gateway; ../site/ → the whole folder as a zip; other docs → plain text */
export function guideLink(href: string): { href: string; download: true } | null {
  if (href === '../site/' || href === '../site') return { href: siteZipUrl(), download: true };
  if (href.startsWith('../site/')) return { href: siteFileUrl(href.slice(8)), download: true };
  return null;
}

/** where "mục n ↓" / a TOC line jumps: a platform → the first heading matching it; else the heading id itself */
export function anchorOf(target: string, ids: string[]): string | null {
  const re = PLATFORM_HEADING[target];
  return re ? (ids.find((id) => re.test(id)) ?? null) : target;
}

export const allReady = (g: PublishGuide) => Object.values(g.status ?? {}).every((a) => a.app && a.connected);

/** the lines of one platform in "Máy này": [text, ok | bad | muted] */
export function platformLines(p: string, a: PublishAccount, g: PublishGuide): { text: string; tone: 'ok' | 'bad' | 'muted'; system?: boolean }[] {
  const out: { text: string; tone: 'ok' | 'bad' | 'muted'; system?: boolean }[] = [
    a.app ? { text: '✓ đủ mã app trong .env', tone: 'ok' } : { text: `✘ thiếu ${(a.missing ?? []).join(', ')}`, tone: 'bad' },
    a.connected ? { text: `✓ đã kết nối · ${a.account?.name ?? ''}`, tone: 'ok' } : { text: '○ chưa kết nối', tone: 'muted', system: a.app },
  ];
  if (p === 'tiktok') {
    out.push(g.public_url ? { text: '✓ có địa chỉ public', tone: 'ok' }
      : { text: '✘ chưa có địa chỉ public (TikTok cần HTTPS)', tone: 'bad', system: true });
  }
  return out;
}

/** "Giá trị cần dán": [label, value, note?] */
export function pasteValues(g: PublishGuide): { label: string; value: string; note?: string }[] {
  return [
    { label: 'Trang chủ (Google Branding · TikTok Website URL)', value: SITE },
    { label: 'Chính sách bảo mật', value: `${SITE}privacy.html` },
    { label: 'Điều khoản', value: `${SITE}terms.html` },
    { label: 'Hướng dẫn xoá dữ liệu (Facebook)', value: `${SITE}data-deletion.html` },
    { label: 'Authorized domain (Google)', value: 'manhph81.github.io' },
    { label: 'Facebook — URI chuyển hướng OAuth hợp lệ', value: g.redirects?.facebook ?? '' },
    { label: 'TikTok — Redirect URI (Login Kit)', value: g.redirects?.tiktok ?? '', note: g.public_url
      ? 'Địa chỉ public hiện tại (VS Code → Ports). Địa chỉ đổi → thêm Redirect URI mới ở Login Kit trước khi bấm Kết nối TikTok.'
      : `Chưa có địa chỉ public: VS Code → Ports → cổng ${g.public_port ?? 8081} → Public, dán ở Trạng thái → Địa chỉ public, rồi quay lại đây chép.` },
    { label: 'Quyền YouTube (Data access)', value: 'https://www.googleapis.com/auth/youtube' },
  ];
}
