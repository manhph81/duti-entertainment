// Bảng điều khiển (DashboardView): stat tiles (today, running, waiting for you, done, errors, GPU) + jobs waiting for
// you + recent jobs + recent events. Status / counts come from the shell's polls; jobs + events every 10 s.
import { useRouter } from 'expo-router';
import { CalendarCheck, CircleCheck, CircleX, Clapperboard, Cpu, Hand, LoaderCircle, Scroll } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { ScrollView, View } from 'react-native';

import type { JobView, StatusResponse } from '@/api/types';
import { EventList, JobTable } from '@/components/jobs/lists';
import { SkeletonTable, SkeletonText, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Card, PageHeader, StatCard, TextLink } from '@/components/ui';
import { quotaText, stageLabel } from '@/lib/format';
import { useEvents } from '@/queries/events';
import { POLL } from '@/queries/intervals';
import { useJobCounts, useJobs } from '@/queries/jobs';
import { useStatus } from '@/queries/system';

/** One block of the page: skeleton while its first answer is pending, then the content or the error. */
function Block<T>({ q, skeleton, children }: { q: { isPending: boolean; isError: boolean; error: Error | null; data: T | undefined; refetch: () => unknown }; skeleton: ReactNode; children: (d: T) => ReactNode }) {
  const shown = useSkeleton(q.isPending);
  if (q.data !== undefined) return <>{children(q.data)}</>;
  if (q.isError) return <ErrorCard error={q.error} onRetry={() => void q.refetch()} />;
  return shown ? <>{skeleton}</> : null;
}

export function Stats({ status, counts, go }: { status?: StatusResponse; counts?: Partial<Record<JobView, number>>; go: (path: string) => void }) {
  const c = counts ?? {};
  const r = status?.runner;
  const gpu = status?.gpu;
  const n = (v: number | undefined) => (v === undefined ? '…' : v);
  const tiles = [
    { icon: CalendarCheck, label: 'Hôm nay', value: status ? quotaText(status.quota) : '…', tone: 'indigo' as const, path: '/create',
      hint: status?.quota?.limit == null ? 'video chạy hôm nay (gồm job chờ chạy) · không giới hạn' : 'video chạy hôm nay (gồm job chờ chạy) / giới hạn' },
    { icon: LoaderCircle, label: 'Đang chạy', value: n(c.running), tone: 'sky' as const, path: '/videos?view=running',
      hint: r?.busy ? `#${r.job} · ${stageLabel(r.stage)}` : 'Runner rảnh' },
    { icon: Hand, label: 'Chờ bạn duyệt', value: n(c.review), tone: 'amber' as const, path: '/videos?view=review', hint: 'chọn góc, duyệt ảnh…' },
    { icon: CircleCheck, label: 'Hoàn tất', value: n(c.done), tone: 'emerald' as const, path: '/videos?view=done', hint: `trên ${n(c.all)} video` },
    { icon: CircleX, label: 'Lỗi · tạm dừng', value: c.failed === undefined ? '…' : (c.failed || 0) + (c.paused || 0), tone: 'red' as const,
      path: '/videos?view=failed', hint: 'cần chạy tiếp' },
    { icon: Cpu, label: 'GPU', value: gpu ? `${gpu.util_pct}%` : '—', tone: 'gray' as const, path: '/system',
      hint: gpu ? `${gpu.mem_used_mb}/${gpu.mem_total_mb} MB · ${gpu.name}` : 'không có NVIDIA' },
  ];
  return (
    <View testID="stats" className="-m-1.5 flex-row flex-wrap">
      {tiles.map((t) => (
        <View key={t.label} className="w-1/2 p-1.5 lg:w-1/3 2xl:w-1/6">
          <StatCard icon={t.icon} label={t.label} value={t.value} hint={t.hint} tone={t.tone} onPress={() => go(t.path)} />
        </View>
      ))}
    </View>
  );
}

export default function Dashboard() {
  const router = useRouter();
  const go = (path: string) => router.push(path as never);
  const status = useStatus();
  const counts = useJobCounts();
  const review = useJobs({ view: 'review', size: 8 }, { poll: POLL.dashboard });
  const recent = useJobs({ size: 8 }, { poll: POLL.dashboard });
  const events = useEvents({ limit: 15 }, POLL.dashboard);

  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6">
      <PageHeader title="Bảng điều khiển" subtitle="Toàn cảnh studio: video hôm nay, việc đang chờ bạn và runner." />
      <Stats status={status.data} counts={counts.data} go={go} />
      <View className="gap-5 xl:flex-row">
        <View className="min-w-0 xl:flex-1">
          <Card title="Chờ bạn duyệt" icon={Hand} right={<TextLink small label="xem tất cả" onPress={() => go('/videos?view=review')} />}>
            <Block q={review} skeleton={<SkeletonTable rows={3} columns={3} />}>
              {(d) => <JobTable compact jobs={d.items} empty="Không có gì chờ duyệt 🎉" />}
            </Block>
          </Card>
        </View>
        <View className="min-w-0 xl:flex-1">
          <Card title="Video gần đây" icon={Clapperboard} right={<TextLink small label="Video của tôi" onPress={() => go('/videos')} />}>
            <Block q={recent} skeleton={<SkeletonTable rows={5} columns={3} />}>
              {(d) => <JobTable compact jobs={d.items} empty="Chưa có video — bấm Tạo video." />}
            </Block>
          </Card>
        </View>
      </View>
      <Card title="Sự kiện gần đây" icon={Scroll} right={<TextLink small label="Hàng đợi & lịch sử" onPress={() => go('/queue')} />}>
        <Block q={events} skeleton={<SkeletonText lines={6} />}>
          {(d) => <EventList events={d} />}
        </Block>
      </Card>
    </ScrollView>
  );
}
