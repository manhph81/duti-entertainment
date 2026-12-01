// Publish accounts as data (AccountsCard.js / accountsFlow.js): what a platform's row says, did a login finish.
import type { PublishAccount, PublishAccounts } from '@/api/types';

export const ACCOUNT_NOTE: Record<string, string> = {
  youtube: 'Đăng nhập Google của kênh. Gặp "Google hasn\'t verified this app" → Advanced → Go to AI Film Studio.',
  facebook: 'Đăng nhập Facebook là admin Page, tick đúng Page. Facebook quay về http://localhost:8080 (máy này).',
  tiktok: 'Cần địa chỉ public (Trạng thái → Địa chỉ public): TikTok quay về <địa chỉ>/publish/oauth/tiktok/callback — địa chỉ đổi thì thêm Redirect URI mới ở Login Kit. App sandbox: tài khoản phải nằm trong Target users.',
};

export const PAGE_ID_RE = /^\d{5,30}$/;

/** the state line of a platform: [text, tone] — a channel without its own account posts with the studio's */
export function accountState(p: string, a: PublishAccount, data: PublishAccounts, channel: string): [string, 'ok' | 'muted' | 'warn'] {
  if (a.connected) return [`✓ ${a.account?.name || 'đã kết nối'}`, 'ok'];
  if (!channel) return ['chưa kết nối', 'muted'];
  const studio = data.studio?.[p];
  return studio?.connected
    ? [`chưa kết nối riêng — đăng bằng tài khoản chung: ${studio.account?.name || 'đã kết nối'}`, 'muted']
    : ['chưa kết nối (tài khoản chung của studio cũng chưa)', 'warn'];
}

/** after a login in another tab: did the platform's state change? (connected, account or the last try) */
export function loginChanged(before: PublishAccount | undefined, now: PublishAccount | undefined): boolean {
  if (!before || !now) return false;
  return JSON.stringify(now.last ?? null) !== JSON.stringify(before.last ?? null) || now.connected !== before.connected
    || JSON.stringify(now.account ?? null) !== JSON.stringify(before.account ?? null);
}

/** the .env suffix of a channel's tokens: …__TRE_EM */
export const envSuffix = (channel: string) => channel.toUpperCase().replace(/-/g, '_');

export interface Waiting {
  p: string;
  before: PublishAccounts;
  /** ms since epoch: stop waiting after this */
  until: number;
}

/** 5 minutes from now (a login in another tab) */
export const deadline = (ms: number) => Date.now() + ms;

/** a login being waited for is over: 'changed' (the platform's state moved) · 'timeout' · null (still waiting) */
export function loginOver(w: Waiting, now: PublishAccounts | undefined, at: number): 'changed' | 'timeout' | null {
  if (now && loginChanged(w.before.platforms[w.p], now.platforms[w.p])) return 'changed';
  return at > w.until ? 'timeout' : null;
}
