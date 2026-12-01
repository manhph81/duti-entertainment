// One channel (ChannelsView detail): its videos + series and buttons to make more, its own publish accounts, lessons
// from real numbers, the profile form, and what each creative step receives (prompt preview).
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Clapperboard, GraduationCap, ListVideo, Pencil, ScrollText, Star, WandSparkles } from 'lucide-react-native';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import type { ChannelSummary } from '@/api/types';
import { AccountsCard } from '@/components/library/AccountsCard';
import { ChannelProfileForm } from '@/components/library/ChannelForm';
import { SkeletonCard, SkeletonText, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, Card, PageHeader, TextLink } from '@/components/ui';
import { CHANNEL_STAGE, learningOf, ready } from '@/lib/channel';
import { useChannelLearnings, useChannelPreview, useDefaultChannel, useSeriesList } from '@/queries/channels';
import { useJobs } from '@/queries/jobs';
import { useChannels } from '@/queries/library';
import { toast } from '@/stores/feedback';

function Work({ c, isDefault }: { c: ChannelSummary; isDefault: boolean }) {
  const router = useRouter();
  const series = useSeriesList(c.id);
  const jobs = useJobs({ channel: c.id, size: 8 }, { poll: false });
  const setDefault = useDefaultChannel();
  const go = (path: string) => router.push(path as never);
  return (
    <View className="gap-4">
      <View className="flex-row flex-wrap items-center gap-2">
        {ready(c) ? (
          <>
            <Button kind="cta" icon={WandSparkles} label="Tạo video cho kênh này" onPress={() => go(`/create?channel=${c.id}`)} testID="ch-create" />
            <Button kind="primary" icon={ListVideo} label="Tạo series cho kênh này" onPress={() => go(`/series?channel=${c.id}&new=1`)} />
            {isDefault ? <Text className="text-xs text-slate-500">⭐ Kênh mặc định — video không chọn kênh cũng theo kênh này</Text> : (
              <Button icon={Star} label="Đặt làm mặc định" busy={setDefault.isPending} testID="ch-default"
                onPress={() => setDefault.mutate(c.id, {
                  onSuccess: () => toast(`⭐ Kênh mặc định: ${c.name || c.id}`, { type: 'success' }),
                  onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
                })} />
            )}
          </>
        ) : <Text className="text-sm text-amber-600">Kênh còn là nháp: sửa hồ sơ bên dưới rồi bấm Lưu để tạo video / series cho kênh.</Text>}
      </View>
      <View className="gap-4 lg:flex-row">
        <View className="gap-1.5 lg:flex-1">
          <Text className="text-xs font-semibold text-slate-600 dark:text-slate-300">Series của kênh {series.data ? `(${series.data.length})` : ''}</Text>
          {!series.data ? <Text className="text-xs text-slate-500">Đang tải…</Text> : series.data.length ? series.data.map((s) => (
            <View key={s.id} className="flex-row flex-wrap items-center gap-1">
              <TextLink small label={s.id} onPress={() => go(`/series/${s.id}`)} />
              <Text className="text-sm text-slate-700 dark:text-slate-300">{s.title || s.theme}</Text>
              <Text className="text-xs text-slate-500">· {s.done}/{s.episodes} tập · {s.state}</Text>
            </View>
          )) : <Text className="text-xs text-slate-500">Chưa có series nào của kênh.</Text>}
        </View>
        <View className="gap-1.5 lg:flex-1">
          <View className="flex-row items-center gap-2">
            <Text className="text-xs font-semibold text-slate-600 dark:text-slate-300">Video của kênh {jobs.data ? `(${jobs.data.total})` : ''}</Text>
            {jobs.data?.total ? <TextLink small label="xem tất cả" onPress={() => go(`/videos?channel=${c.id}`)} /> : null}
          </View>
          {!jobs.data ? <Text className="text-xs text-slate-500">Đang tải…</Text> : jobs.data.items.length ? jobs.data.items.map((j) => (
            <View key={j.id} className="flex-row flex-wrap items-center gap-1">
              <TextLink small label={`#${j.id}`} onPress={() => go(`/videos/${j.id}`)} />
              <Text numberOfLines={1} className="min-w-0 flex-shrink text-sm text-slate-700 dark:text-slate-300">{j.topic}</Text>
              <Text className="text-xs text-slate-500">· {j.done}/{j.total} bước</Text>
            </View>
          )) : <Text className="text-xs text-slate-500">Chưa có video nào của kênh. Video cũ (tạo trước khi có kênh) đổi kênh ở trang chi tiết video → “đổi”.</Text>}
        </View>
      </View>
    </View>
  );
}

function Learnings({ cid }: { cid: string }) {
  const q = useChannelLearnings(cid);
  if (!q.data) return q.isError ? <ErrorCard error={q.error} /> : <SkeletonText lines={2} />;
  const l = q.data;
  return (
    <View className="gap-2">
      {l.entries.length ? l.entries.map((e, i) => {
        const { head, items } = learningOf(e);
        return (
          <View key={`${head}-${i}`} className="rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
            <Text className="text-xs font-semibold text-slate-700 dark:text-slate-200">{head}</Text>
            {items.map((x, k) => <Text key={k} className="text-xs text-slate-600 dark:text-slate-400">• {x}</Text>)}
          </View>
        );
      }) : (
        <Text className="text-xs text-slate-500">
          Chưa có bài học. Sau khi video của kênh đăng được vài ngày: tải file retention (YouTube Studio → Analytics) rồi chạy
          {' '}<Text className="font-mono">uv run python -m services.catalog.retention &lt;job&gt; retention.csv</Text> — bài học ghi vào {l.file}.
        </Text>
      )}
      <Text className="text-[11px] text-slate-500">Bước Góc · Kịch bản · Caption của video thuộc kênh đọc bài học của kênh trước, rồi {l.shared} bài học chung (library/learnings.md).</Text>
    </View>
  );
}

function Preview({ cid }: { cid: string }) {
  const [on, setOn] = useState(false);
  const q = useChannelPreview(cid, on);
  return (
    <Card title="Mỗi bước sáng tạo nhận được" icon={ScrollText}
      right={<TextLink small label={on ? 'Tải lại' : 'Xem prompt'} onPress={() => (on ? void q.refetch() : setOn(true))} />}>
      {!on ? <Text className="text-xs text-slate-500">Bấm “Xem prompt” để thấy đúng đoạn mỗi bước sáng tạo nhận được.</Text>
        : q.data ? Object.entries(q.data).map(([st, text]) => (
          <View key={st} className="gap-1">
            <Text className="text-xs font-semibold text-slate-600 dark:text-slate-300">{CHANNEL_STAGE[st] ?? st}</Text>
            <Text selectable className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] text-slate-700 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">{text || '(không dùng)'}</Text>
          </View>
        )) : q.isError ? <ErrorCard error={q.error} /> : <SkeletonText lines={6} />}
    </Card>
  );
}

export default function ChannelDetail() {
  const router = useRouter();
  const { cid = '' } = useLocalSearchParams<{ cid: string }>();
  const q = useChannels();
  const skeleton = useSkeleton(q.isPending);
  const c = q.data?.channels.find((x) => x.id === cid);
  const isDefault = cid === q.data?.default;
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      {q.data ? (c ? (
        <>
          <PageHeader title={`📺 ${c.name || c.id}`} subtitle={`library/channels/${c.id}/channel.json${isDefault ? ' · kênh mặc định' : ''}`}
            right={<TextLink label="← Tất cả kênh" onPress={() => router.push('/channels' as never)} />} />
          {c.error ? <Text className="text-sm text-red-500">⚠ File hồ sơ lỗi: {c.error} — sửa trực tiếp file rồi tải lại.</Text> : null}
          {c.draft ? (
            <Text className="rounded-lg border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-sm text-amber-700 dark:text-amber-400">
              Nháp: đây là nội dung mẫu, chưa áp dụng cho job nào. Sửa cho đúng kênh rồi bấm “Lưu & áp dụng cho các job”.
            </Text>
          ) : null}
          {c.error ? null : (
            <>
              <Card title="Video & series của kênh" icon={Clapperboard}><Work c={c} isDefault={isDefault} /></Card>
              <AccountsCard channel={c.id} />
              <Card title="Bài học từ số liệu thật" icon={GraduationCap}><Learnings cid={c.id} /></Card>
            </>
          )}
          <Card title="Hồ sơ kênh" icon={Pencil}><ChannelProfileForm key={c.id} c={c} /></Card>
          <Preview cid={c.id} />
        </>
      ) : <EmptyState title={`Không có kênh ${cid}`} hint="Quay lại trang Kênh." />)
        : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <View className="gap-5"><SkeletonCard /><SkeletonCard /></View> : null}
    </ScrollView>
  );
}
