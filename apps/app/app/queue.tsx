// Hàng đợi & lịch sử (QueueView): active jobs in runner order (running → waiting → queued) + background tasks + every
// job + the runner's event log (filter by job). Refreshes every 5 s while a job or a task is active.
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Archive, Cog, ListOrdered, Scroll } from 'lucide-react-native';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import type { JobCard } from '@/api/types';
import { EventList, JobTable, TaskTable } from '@/components/jobs/lists';
import { SkeletonTable, SkeletonText, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Button, Card, Input, PageHeader, TextLink } from '@/components/ui';
import { jobIdOf } from '@/lib/format';
import { useEvents, useTasks } from '@/queries/events';
import { POLL } from '@/queries/intervals';
import { useJobs } from '@/queries/jobs';

export const ACTIVE_ORDER = ['running', 'review', 'pending', 'paused'];

/** Jobs the runner is busy with, in its order: running → waiting for you → queued → paused, then oldest first. */
export function activeJobs(jobs: JobCard[]): JobCard[] {
  return jobs.filter((j) => ACTIVE_ORDER.includes(j.view))
    .sort((a, b) => ACTIVE_ORDER.indexOf(a.view) - ACTIVE_ORDER.indexOf(b.view) || a.created - b.created);
}

export default function Queue() {
  const router = useRouter();
  const params = useLocalSearchParams<{ job?: string }>();
  const filter = jobIdOf(params.job ?? '') ?? '';
  const [typed, setTyped] = useState(filter);

  // poll every 5 s only while something is active (a job of the runner or a task)
  const [busy, setBusy] = useState(true);
  const poll = busy ? POLL.queue : false;
  const jobs = useJobs({ size: 200 }, { poll });
  const tasks = useTasks(20, poll);
  const events = useEvents({ limit: 200, job: filter || undefined }, poll);
  const active = activeJobs(jobs.data?.items ?? []);
  const nowBusy = active.length > 0 || (tasks.data?.items ?? []).some((t) => t.state === 'queued' || t.state === 'running');
  if (jobs.data && tasks.data && nowBusy !== busy) setBusy(nowBusy);

  const jobsSkeleton = useSkeleton(jobs.isPending);
  const tasksSkeleton = useSkeleton(tasks.isPending);
  const eventsSkeleton = useSkeleton(events.isPending);
  const setFilter = (v: string) => router.setParams({ job: jobIdOf(v) ?? '' });

  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <PageHeader title="Hàng đợi & lịch sử" subtitle="Runner làm 1 job một lúc, theo thứ tự tạo. Job chờ duyệt đứng yên tới khi bạn duyệt." />
      <Card title={`Đang xử lý${jobs.data ? ` · ${active.length}` : ''}`} icon={ListOrdered}>
        {jobs.data ? <JobTable jobs={active} empty="Không có job nào đang chạy hay chờ." />
          : jobs.isError ? <ErrorCard error={jobs.error} onRetry={() => void jobs.refetch()} />
          : jobsSkeleton ? <SkeletonTable rows={3} columns={3} /> : null}
      </Card>
      <Card title="Tác vụ nền" icon={Cog}>
        {tasks.data ? <TaskTable items={tasks.data.items} />
          : tasks.isError ? <ErrorCard error={tasks.error} onRetry={() => void tasks.refetch()} />
          : tasksSkeleton ? <SkeletonTable rows={3} columns={3} /> : null}
      </Card>
      <Card title={`Tất cả job${jobs.data ? ` · ${jobs.data.items.length}` : ''}`} icon={Archive}>
        {jobs.data ? <JobTable jobs={jobs.data.items} /> : jobsSkeleton ? <SkeletonTable rows={6} columns={3} /> : null}
      </Card>
      <Card title="Nhật ký runner" icon={Scroll}>
        <View className="flex-row flex-wrap items-center gap-2">
          <Input value={typed} onChangeText={setTyped} placeholder="Lọc theo số job, vd 0003" maxLength={5}
            onSubmitEditing={() => setFilter(typed)} className="w-48" accessibilityLabel="Lọc theo số job" />
          <Button label="Lọc" onPress={() => setFilter(typed)} small />
          {filter ? <TextLink small label="bỏ lọc" onPress={() => { setTyped(''); setFilter(''); }} /> : null}
        </View>
        {events.data ? <EventList events={events.data} empty={filter ? `Không có sự kiện cho #${filter}.` : 'Chưa có sự kiện.'} />
          : events.isError ? <ErrorCard error={events.error} onRetry={() => void events.refetch()} />
          : eventsSkeleton ? <SkeletonText lines={8} /> : <Text className="text-sm text-slate-500"> </Text>}
      </Card>
    </ScrollView>
  );
}
