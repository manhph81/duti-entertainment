// Tài khoản đăng bài (AccountsCard.js + accountsFlow.js): app keys present? which channel / Page / TikTok account is
// connected? Kết nối = the platform's login in a new tab; the gateway receives the redirect, this polls the accounts every
// 2 s (5 min at most) until the platform's state changes. channel = that channel's own accounts (CHANNEL-PLAN P3).
// Only names and states come from the API — never a key or a token.
import { useRouter } from 'expo-router';
import { BookOpen, Link, Share2, Unlink } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { Text, View } from 'react-native';

import { SkeletonText, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Button, Card, Input, TextLink } from '@/components/ui';
import { ACCOUNT_NOTE, accountState, deadline, envSuffix, loginOver, PAGE_ID_RE, type Waiting } from '@/lib/accounts';
import { openPendingTab } from '@/lib/openTab';
import { usePublishAccounts, usePublishConnect, usePublishDisconnect } from '@/queries/channels';
import { confirm, toast } from '@/stores/feedback';

const WAIT_MS = 5 * 60 * 1000;
const TONE = { ok: 'text-emerald-600 dark:text-emerald-400', muted: 'text-slate-500', warn: 'text-amber-600' };

export function AccountsCard({ channel = '' }: { channel?: string }) {
  const router = useRouter();
  const [waiting, setWaiting] = useState<Waiting | null>(null);
  // poll every 2 s while a login runs in the other tab and has not finished (nor timed out)
  const q = usePublishAccounts(channel, (data, at) => (waiting && !loginOver(waiting, data, at) ? 2000 : false));
  const connect = usePublishConnect();
  const disconnect = usePublishDisconnect(channel);
  const skeleton = useSkeleton(q.isPending);
  const [pageId, setPageId] = useState<string | null>(null);
  const over = waiting ? loginOver(waiting, q.data, q.dataUpdatedAt) : null;
  const waitingFor = waiting && !over ? waiting.p : '';

  // the login finished: say how it went (once per login)
  const told = useRef<Waiting | null>(null);
  useEffect(() => {
    if (over !== 'changed' || !waiting || told.current === waiting) return;
    told.current = waiting;
    const a = q.data?.platforms[waiting.p];
    if (a?.last && !a.last.ok) toast(`${a.label}: ${a.last.message ?? ''}`, { type: 'error', ms: 10000 });
    else toast(`✓ Đã kết nối ${a?.label ?? waiting.p}${a?.account?.name ? `: ${a.account.name}` : ''}`, { type: 'success' });
  }, [over, waiting, q.data]);

  const start = async (p: string) => {
    const page = p === 'facebook' && channel ? (pageId ?? q.data?.platforms[p]?.page_id ?? '').trim() : '';
    if (page && !PAGE_ID_RE.test(page)) { toast('Page ID là dãy số (Facebook → Page → Giới thiệu → Page ID).', { type: 'warn' }); return; }
    const tab = openPendingTab();                                   // opened on the press itself: no popup blocker
    try {
      const before = q.data ?? (await q.refetch()).data;
      const { url } = await connect.mutateAsync({ platform: p, channel, page_id: page });
      tab.go(url);
      if (before) setWaiting({ p, before, until: deadline(WAIT_MS) });
    } catch (e) {
      tab.close();
      toast((e as Error).message, { type: 'error', ms: 10000 });
    }
  };
  const stop = async (p: string, label: string) => {
    const whose = channel ? ` của kênh ${channel}` : '';
    if (!(await confirm({ title: `Ngắt ${label}${whose}?`, confirmLabel: 'Ngắt', danger: true,
      text: `Xoá token khỏi .env (và gỡ quyền ở nền tảng nếu được). Bài đã đăng vẫn giữ nguyên.${channel ? ' Video của kênh sẽ đăng bằng tài khoản chung của studio.' : ' Muốn đăng lại thì Kết nối lại.'}` }))) return;
    disconnect.mutate(p, {
      onSuccess: (r) => toast(r.revoked ? 'Đã ngắt và gỡ quyền.' : 'Đã xoá token. Gỡ quyền app ở trang cài đặt của nền tảng nếu muốn (site/data-deletion.html).', { type: 'success', ms: 8000 }),
      onError: (e) => toast(e.message, { type: 'error' }),
    });
  };

  const guide = <TextLink small label="Hướng dẫn tạo app" onPress={() => router.push('/publish-setup' as never)} />;
  const data = q.data;
  return (
    <Card title={channel ? 'Tài khoản đăng bài của kênh' : 'Tài khoản đăng bài'} icon={Share2} right={guide} testID="accounts">
      {data ? (
        <>
          {Object.entries(data.platforms).map(([p, a]) => {
            const [state, tone] = accountState(p, a, data, channel);
            return (
              <View key={p} testID={`account-${p}`} className="flex-row flex-wrap items-start gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <View className="min-w-56 flex-1 gap-1">
                  <Text className="text-sm font-medium text-slate-900 dark:text-slate-100">
                    {a.label} <Text className={TONE[tone]}>{state}</Text>
                  </Text>
                  {channel && p === 'facebook' ? (
                    <View className="flex-row flex-wrap items-center gap-2">
                      <Text className="text-xs text-slate-600 dark:text-slate-300">Page ID của kênh</Text>
                      <Input value={pageId ?? a.page_id ?? ''} onChangeText={setPageId} keyboardType="number-pad" className="w-64 py-1 text-xs"
                        placeholder="trống = Page của studio (FACEBOOK_PAGE_ID)" testID="page-id" />
                    </View>
                  ) : null}
                  {a.app ? null : (
                    <View className="flex-row flex-wrap items-center gap-1">
                      <Text className="text-xs text-red-500">Thiếu {a.missing.join(', ')} trong .env —</Text>
                      <TextLink small label="xem hướng dẫn tạo app" onPress={() => router.push('/publish-setup' as never)} />
                    </View>
                  )}
                  {a.last && !a.last.ok ? <Text className="text-xs text-red-500">Lần kết nối trước: {a.last.message}</Text> : null}
                  {p === 'tiktok' && data.tiktok_mode === 'inbox'
                    ? <Text className="text-xs text-slate-500">Chế độ hộp nháp: video vào TikTok inbox, anh/chị bấm đăng trong app.</Text> : null}
                  <Text className="text-[11px] text-slate-500">{ACCOUNT_NOTE[p] ?? ''}</Text>
                  {waitingFor === p ? <Text className="text-xs text-brand-500">Đang chờ đăng nhập ở tab mới…</Text> : null}
                </View>
                <View className="flex-row gap-2">
                  <Button kind="primary" icon={Link} label={a.connected ? 'Kết nối lại' : 'Kết nối'} testID={`connect-${p}`}
                    disabled={!a.app || waitingFor === p} busy={connect.isPending && connect.variables?.platform === p} onPress={() => void start(p)} />
                  {a.connected ? <Button kind="danger" icon={Unlink} label="Ngắt" testID={`disconnect-${p}`} onPress={() => void stop(p, a.label)} /> : null}
                </View>
              </View>
            );
          })}
          <View className="flex-row flex-wrap items-center gap-1">
            <BookOpen size={12} color="#64748b" />
            <Text className="text-xs text-slate-500">
              {channel ? `Cùng app của studio, đăng nhập bằng tài khoản / Page của kênh. Token lưu trong .env (…__${envSuffix(channel)}), UI không đọc ra.`
                : 'Mã app + token nằm trong .env, UI không đọc ra. Kênh có tài khoản riêng: mở trang Kênh → Tài khoản đăng bài của kênh.'}
            </Text>
          </View>
        </>
      ) : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <SkeletonText lines={4} /> : null}
    </Card>
  );
}
