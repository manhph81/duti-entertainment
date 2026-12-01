// Hướng dẫn tạo app đăng bài (PublishSetupView.js): docs/PUBLISH-SETUP.md shown in the app (one source — the doc), next
// to what THIS machine still lacks (app keys in .env, connected accounts, public address for TikTok) and the values to
// paste, with copy buttons. Only names, states and the public address come from the API — never a key or a token.
import { useRouter } from 'expo-router';
import { ClipboardCheck, ClipboardCopy, Download, Image as ImageIcon, List, RotateCw } from 'lucide-react-native';
import { useMemo } from 'react';
import { Linking, Pressable, ScrollView, Text, View } from 'react-native';

import { siteFileUrl, siteZipUrl } from '@/api/files';
import type { PublishGuide } from '@/api/types';
import { Blocks } from '@/components/markdown/Markdown';
import { SkeletonCard, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Button, Card, PageHeader, TextLink } from '@/components/ui';
import { scrollToAnchor } from '@/lib/anchor';
import { copyText } from '@/lib/clipboard';
import { headings, parseMarkdown } from '@/lib/markdown';
import { allReady, anchorOf, guideLink, pasteValues, platformLines, STEP } from '@/lib/publishSetup';
import { usePublishGuide } from '@/queries/channels';

const TONE = { ok: 'text-emerald-600 dark:text-emerald-400', bad: 'text-red-500', muted: 'text-slate-500' };

function SetupStatus({ g, ids, onReload, reloading }: { g: PublishGuide; ids: string[]; onReload: () => void; reloading: boolean }) {
  const router = useRouter();
  return (
    <Card title="Máy này" icon={ClipboardCheck} testID="setup-status">
      <View>
        {allReady(g) ? <Text className="mb-2 text-sm text-emerald-600 dark:text-emerald-400">✓ Đủ cả 3 nền tảng — đăng bài ở nút Đăng của video.</Text> : null}
        {Object.entries(g.status ?? {}).map(([p, a]) => (
          <View key={p} testID={`setup-${p}`} className="gap-0.5 border-b border-slate-200 py-2 last:border-b-0 dark:border-slate-800">
            <View className="flex-row items-center justify-between gap-2">
              <Text className="text-sm font-semibold text-slate-900 dark:text-slate-100">{a.label}</Text>
              <TextLink small label={`${STEP[p] ?? ''} ↓`} onPress={() => { const id = anchorOf(p, ids); if (id) scrollToAnchor(id); }} />
            </View>
            {platformLines(p, a, g).map((l, i) => (
              <View key={i} className="flex-row flex-wrap items-center gap-1">
                <Text className={`text-xs ${TONE[l.tone]}`}>{l.text}</Text>
                {l.system ? (
                  <>
                    <Text className="text-xs text-slate-500">—</Text>
                    <TextLink small label={p === 'tiktok' && i === 2 ? 'Trạng thái → Địa chỉ public' : 'Kết nối'} onPress={() => router.push('/system')} />
                  </>
                ) : null}
              </View>
            ))}
          </View>
        ))}
        <View className="mt-2 flex-row">
          <Button small icon={RotateCw} busy={reloading} label="kiểm tra lại (sau khi sửa .env thì khởi động lại ./run.sh)" onPress={onReload} testID="guide-reload" />
        </View>
      </View>
    </Card>
  );
}

function SetupValues({ g }: { g: PublishGuide }) {
  return (
    <Card title="Giá trị cần dán" icon={ClipboardCopy}>
      <View className="gap-2.5">
        {pasteValues(g).map((v) => (
          <View key={v.label} className="gap-0.5">
            <Text className="text-[11px] text-slate-500">{v.label}</Text>
            <View className="flex-row items-center gap-1.5">
              <Text selectable className="min-w-0 flex-1 rounded bg-slate-100 px-2 py-1 font-mono text-[11px] text-slate-800 dark:bg-slate-950 dark:text-slate-200">{v.value}</Text>
              <Button small label="Chép" onPress={() => void copyText(v.value, 'Đã chép.')} />
            </View>
            {v.note ? <Text className="text-[11px] text-amber-600 dark:text-amber-400">{v.note}</Text> : null}
          </View>
        ))}
        <View className="flex-row flex-wrap gap-2 pt-1">
          <Button small icon={Download} label="Tải bộ trang (site.zip)" onPress={() => void Linking.openURL(siteZipUrl())} />
          {(g.site_files ?? []).includes('app-icon-1024.png')
            ? <Button small icon={ImageIcon} label="Icon 1024×1024" onPress={() => void Linking.openURL(siteFileUrl('app-icon-1024.png'))} /> : null}
        </View>
        <Text className="text-[11px] text-slate-500">Mã app / token chỉ dán vào .env trên máy — không dán vào chat, LINE hay ảnh chụp gửi người khác.</Text>
      </View>
    </Card>
  );
}

function Toc({ md }: { md: string }) {
  const items = useMemo(() => headings(md), [md]);
  return (
    <Card title="Mục lục" icon={List}>
      <View className="gap-0.5">
        {items.map((h) => (
          <Pressable key={h.id} accessibilityRole="link" onPress={() => scrollToAnchor(h.id)}>
            <Text numberOfLines={1} className={`text-xs hover:text-indigo-500 ${h.level === 3 ? 'pl-3 text-slate-500' : 'font-medium text-slate-700 dark:text-slate-300'}`}>{h.text}</Text>
          </Pressable>
        ))}
      </View>
    </Card>
  );
}

export default function PublishSetup() {
  const q = usePublishGuide();
  const skeleton = useSkeleton(q.isPending);
  const g = q.data;
  const blocks = useMemo(() => parseMarkdown(g?.markdown, guideLink), [g?.markdown]);
  const ids = useMemo(() => blocks.flatMap((b) => (b.t === 'h' ? [b.id] : [])), [blocks]);
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6">
      <PageHeader title="Hướng dẫn tạo app đăng bài"
        subtitle="Làm 1 lần trên trình duyệt (khoảng 45 phút): YouTube · Facebook Page · TikTok. Xong thì Kết nối ở Trạng thái & cấu hình." />
      {g ? (
        <View className="gap-5 xl:flex-row xl:items-start">
          <View className="gap-5 xl:w-80">
            <SetupStatus g={g} ids={ids} onReload={() => void q.refetch()} reloading={q.isFetching} />
            <SetupValues g={g} />
            <Toc md={g.markdown} />
          </View>
          <View testID="guide-doc" className="min-w-0 rounded-xl border border-slate-200 bg-white p-5 xl:flex-1 dark:border-slate-800 dark:bg-slate-900">
            {g.markdown ? <Blocks blocks={blocks} /> : <Text className="text-red-500">Không thấy docs/PUBLISH-SETUP.md</Text>}
          </View>
        </View>
      ) : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <View className="gap-5 xl:flex-row"><View className="xl:w-80"><SkeletonCard /></View><View className="xl:flex-1"><SkeletonCard /></View></View> : null}
    </ScrollView>
  );
}
