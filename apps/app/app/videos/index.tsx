// "Video của tôi" (VideosView): status tabs + toolbar (chọn nhiều, kênh, tìm) + grid of cards + pagination. Filter /
// page live in the URL (?view=&q=&page=&size=&series=&channel=) like the old #/videos?…, so a reload keeps them.
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Download, Search, SquareCheckBig, Trash2 } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import { JOB_VIEWS, type JobCard, type JobListParams, type JobView } from '@/api/types';
import { Pagination, pageSizeOf } from '@/components/data';
import { VideoCard, type VideoCardActions } from '@/components/jobs/VideoCard';
import { download } from '@/components/media/Media';
import { PlayerModal, type PlayerTarget } from '@/components/media/PlayerModal';
import { PublishDialog } from '@/components/publish/PublishDialog';
import { SkeletonCard, SkeletonBlock, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, Input, Select, TextLink } from '@/components/ui';
import { VIEWS } from '@/lib/format';
import { useHydrated } from '@/lib/hydrated';
import { useJobs, useDeleteJob } from '@/queries/jobs';
import { useChannels } from '@/queries/library';
import { confirm, toast } from '@/stores/feedback';

export const TAB_ORDER: JobView[] = ['all', 'running', 'pending', 'review', 'paused', 'done', 'failed', 'draft', 'cancelled'];
const HIDE_WHEN_EMPTY = new Set<JobView>(['draft', 'cancelled']);

/** URL params → a valid filter (VideosView readQuery). */
export function readQuery(q: Record<string, string | undefined>): Required<Pick<JobListParams, 'view' | 'q' | 'page' | 'size'>> & { series: string; channel: string } {
  return {
    view: (JOB_VIEWS as readonly string[]).includes(q.view ?? '') ? (q.view as JobView) : 'all',
    q: q.q ?? '',
    page: Math.max(1, Number(q.page) || 1),
    size: pageSizeOf(q.size),
    series: /^S\d{2,3}$/.test(q.series ?? '') ? (q.series as string) : '',
    channel: /^[a-z0-9][a-z0-9_-]{0,39}$/.test(q.channel ?? '') ? (q.channel as string) : '',
  };
}

const cell = 'w-1/2 p-2 sm:w-1/3 lg:w-1/4 xl:w-1/5 2xl:w-1/6';

function StatusTabs({ counts, active, onTab }: { counts: Partial<Record<JobView, number>>; active: JobView; onTab: (v: JobView) => void }) {
  const tabs = TAB_ORDER.filter((t) => !HIDE_WHEN_EMPTY.has(t) || counts[t] || t === active);
  return (
    <View accessibilityRole="tablist" className="max-w-full flex-row flex-wrap gap-1 self-start rounded-xl border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-900">
      {tabs.map((t) => (
        <Pressable key={t} accessibilityRole="tab" accessibilityState={{ selected: t === active }} onPress={() => onTab(t)}
          className={`flex-row items-center gap-1.5 rounded-lg px-3 py-1.5 ${t === active ? 'bg-brand-600' : 'hover:bg-white dark:hover:bg-slate-800'}`}>
          <Text className={`text-sm ${t === active ? 'text-white' : 'text-slate-600 dark:text-slate-400'}`}>{VIEWS[t].label}</Text>
          <View className={`rounded-md px-1.5 py-0.5 ${t === active ? 'bg-white/20' : 'bg-slate-200 dark:bg-slate-800'}`}>
            <Text className={`text-[10px] ${t === active ? 'text-white' : 'text-slate-500 dark:text-slate-400'}`}>{counts[t] ?? 0}</Text>
          </View>
        </Pressable>
      ))}
    </View>
  );
}

export default function Videos() {
  const router = useRouter();
  const params = useLocalSearchParams<Record<string, string>>();
  const query = readQuery(useHydrated() ? params : {});        // the static page has no URL params: match it first
  const jobs = useJobs(query);
  const channels = useChannels();
  const remove = useDeleteJob();
  const skeleton = useSkeleton(jobs.isPending);
  const [draft, setTyped] = useState<string | null>(null);   // null = not typed: the box shows ?q=
  const typed = draft ?? query.q;
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [player, setPlayer] = useState<PlayerTarget | null>(null);
  const [publish, setPublish] = useState<string | null>(null);
  const items = jobs.data?.items ?? [];

  // a new filter state ("all" and defaults are left out to keep the URL short), back to page 1
  const go = (patch: Partial<ReturnType<typeof readQuery>>) => {
    const s = { ...query, page: 1, ...patch };
    router.setParams({ view: s.view === 'all' ? '' : s.view, q: s.q, page: s.page > 1 ? String(s.page) : '',
      size: s.size === 50 ? '' : String(s.size), series: s.series, channel: s.channel });
  };

  async function removeJobs(ids: string[]) {
    const list = ids.map((id) => items.find((j) => j.id === id)).filter((j): j is JobCard => !!j);
    const running = list.filter((j) => j.view === 'running');
    if (running.length) { toast(`#${running.map((j) => j.id).join(', #')} đang chạy — huỷ trước rồi xoá.`, { type: 'warn' }); return; }
    const ok = await confirm({
      title: ids.length === 1 ? `Xoá job #${ids[0]}?` : `Xoá ${ids.length} job?`, danger: true, confirmLabel: 'Xoá',
      text: `${list.slice(0, 5).map((j) => `#${j.id} · ${j.topic}`).join('\n')}${list.length > 5 ? `\n… và ${list.length - 5} job khác` : ''}\n\nThư mục được chuyển vào projects/_trash/ (khôi phục được bằng tay).`,
    });
    if (!ok) return;
    let done = 0;
    for (const id of ids) {
      try {
        await remove.mutateAsync(id);
        done += 1;
        setSelected((s) => { const n = new Set(s); n.delete(id); return n; });
      } catch (e) { toast(`#${id}: ${(e as Error).message}`, { type: 'error' }); }
    }
    if (done) toast(`Đã xoá ${done} job (vào projects/_trash/).`, { type: 'success' });
  }

  function downloadSelected() {
    const list = [...selected].map((id) => items.find((j) => j.id === id)).filter((j): j is JobCard => !!j?.has_final);
    if (!list.length) { toast('Các video đã chọn chưa có final.mp4.', { type: 'warn' }); return; }
    list.forEach((j, i) => setTimeout(() => download(fileUrl(j.id, 'final.mp4', j.files_v), `video-${j.id}.mp4`), i * 400));   // browsers drop rapid-fire downloads
    toast(`Đang tải ${list.length} video${list.length < selected.size ? ` (${selected.size - list.length} chưa có video, bỏ qua)` : ''}.`);
  }

  const actions: VideoCardActions = {
    onOpen: (j) => router.push(`/videos/${j.id}` as never),
    onPlay: (j) => setPlayer({ id: j.id, title: `#${j.id} · ${j.topic}`, src: fileUrl(j.id, 'final.mp4', j.files_v), duration_s: j.duration_s }),
    onPublish: (j) => setPublish(j.id),
    onDownload: (j) => download(fileUrl(j.id, 'final.mp4', j.files_v), `video-${j.id}.mp4`),
    onDelete: (j) => void removeJobs([j.id]),
    onSelect: (j) => setSelected((s) => { const n = new Set(s); if (n.has(j.id)) n.delete(j.id); else n.add(j.id); return n; }),
  };

  const channelList = (channels.data?.channels ?? []).filter((c) => !c.error);
  const filtered = query.q || query.view !== 'all' || query.series || query.channel;

  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-4 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <View className="flex-row flex-wrap items-center justify-between gap-3">
        <StatusTabs counts={jobs.data?.counts ?? {}} active={query.view} onTab={(view) => go({ view })} />
        {selecting ? (
          <View className="max-w-full flex-row flex-wrap items-center gap-2">
            <Text className="text-sm text-slate-600 dark:text-slate-300">Đã chọn <Text className="font-bold">{selected.size}</Text></Text>
            <Button small label="Chọn cả trang" onPress={() => setSelected(new Set(items.map((j) => j.id)))} />
            <Button small kind="primary" icon={Download} label="Tải video" disabled={!selected.size} onPress={downloadSelected} />
            <Button small kind="danger" icon={Trash2} label="Xoá" disabled={!selected.size} onPress={() => void removeJobs([...selected])} />
            <Button small label="Xong" onPress={() => { setSelecting(false); setSelected(new Set()); }} />
          </View>
        ) : (
          <View className="max-w-full flex-row flex-wrap items-center gap-2">
            <Button small icon={SquareCheckBig} label="Chọn nhiều" onPress={() => { setSelecting(true); setSelected(new Set()); }} />
            {channelList.length ? (
              <View className="w-44">
                <Select label="Lọc theo kênh" value={query.channel} onChange={(channel) => go({ channel })}
                  options={[{ value: '', label: '📺 Mọi kênh' }, ...channelList.map((c) => ({ value: c.id, label: c.name || c.id }))]} />
              </View>
            ) : null}
            <View className="w-56 flex-row items-center gap-1">
              <Search size={16} color="#94a3b8" />
              <Input value={typed} onChangeText={setTyped} onSubmitEditing={() => go({ q: typed.trim() })} placeholder="Tìm video…"
                accessibilityLabel="Tìm video" returnKeyType="search" className="flex-1 py-1.5" />
            </View>
          </View>
        )}
      </View>

      {query.channel || query.series ? (
        <View className={`flex-row flex-wrap items-center gap-3 rounded-lg border px-3 py-2 ${query.channel ? 'border-sky-500/30 bg-sky-500/5' : 'border-fuchsia-500/30 bg-fuchsia-500/5'}`}>
          <Text className="flex-1 text-sm text-slate-700 dark:text-slate-200">
            {query.channel ? `📺 Video của kênh ${query.channel}` : `🎞 Đang xem các tập của series ${query.series} (theo thứ tự)`}
          </Text>
          <TextLink small label="✕ Bỏ lọc" onPress={() => router.setParams({ channel: '', series: '', page: '' })} />
        </View>
      ) : null}

      {jobs.isPending ? (
        skeleton ? (
          <SkeletonBlock>
            <View className="-m-2 flex-row flex-wrap">
              {Array.from({ length: 10 }, (_, i) => <View key={i} className={cell}><SkeletonCard /></View>)}
            </View>
          </SkeletonBlock>
        ) : null
      ) : jobs.isError && !jobs.data ? (
        <ErrorCard error={jobs.error} onRetry={() => void jobs.refetch()} />
      ) : !items.length ? (
        filtered ? (
          <EmptyState title="Không có video nào khớp"
            hint={query.q ? `Không tìm thấy “${query.q}” trong tab ${VIEWS[query.view].label}.` : `Tab ${VIEWS[query.view].label} đang trống.`} />
        ) : (
          <EmptyState title="Chưa có video nào" hint="Tạo video đầu tiên, hoặc nhắn LINE: video <chủ đề>." />
        )
      ) : (
        <>
          <View testID="video-grid" className={`-m-2 flex-row flex-wrap ${jobs.isPlaceholderData ? 'opacity-60' : ''}`}>
            {items.map((j) => (
              <View key={j.id} className={cell}>
                <VideoCard job={j} selecting={selecting} selected={selected.has(j.id)} actions={actions} />
              </View>
            ))}
          </View>
          {jobs.data ? (
            <Pagination page={jobs.data.page} pages={jobs.data.pages} size={jobs.data.size} total={jobs.data.total} busy={jobs.isPlaceholderData}
              onPage={(page) => router.setParams({ page: page > 1 ? String(page) : '' })} onSize={(size) => go({ size })} />
          ) : null}
        </>
      )}
      <PlayerModal target={player} onClose={() => setPlayer(null)} onDetail={(id) => router.push(`/videos/${id}` as never)} />
      {publish ? <PublishDialog id={publish} onClose={() => setPublish(null)} /> : null}
    </ScrollView>
  );
}
