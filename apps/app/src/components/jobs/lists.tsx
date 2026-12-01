// Job table, event list and task table of the overview pages (JobTable / EventList of common.js, TaskTable of
// TaskTray.js). Rows link to the job page.
import { useRouter } from 'expo-router';
import { Pressable, Text, View } from 'react-native';

import type { EventRow, JobCard, TaskRow } from '@/api/types';
import { DataTable, type Column } from '@/components/data';
import { StatusBadge, TaskBadge } from '@/components/ui';
import { stageLabel, timeAgo } from '@/lib/format';
import { useTaskLogWindow } from '@/stores/feedback';

const muted = 'text-xs text-slate-500';

const JOB_COLUMNS: Column<JobCard>[] = [
  { key: 'id', title: 'Job', className: 'w-16', render: (j) => <Text className="font-mono text-xs text-brand-600 dark:text-brand-500">#{j.id}</Text> },
  { key: 'topic', title: 'Chủ đề', render: (j) => <Text numberOfLines={1} className="text-sm text-slate-800 dark:text-slate-100">{j.topic}</Text> },
  { key: 'view', title: 'Trạng thái', className: 'w-28', render: (j) => <StatusBadge view={j.view} /> },
  { key: 'stage', title: 'Bước', className: 'w-32', secondary: true,
    render: (j) => <Text numberOfLines={1} className={muted}>{j.stage ? stageLabel(j.stage) : '—'}{j.who ? ` · ${j.who}` : ''}</Text> },
  { key: 'progress', title: 'Tiến độ', className: 'w-16', secondary: true, render: (j) => <Text className="text-xs text-slate-600 dark:text-slate-300">{j.done}/{j.total}</Text> },
  { key: 'updated', title: 'Cập nhật', className: 'w-24', secondary: true, render: (j) => <Text className={muted}>{timeAgo(j.updated)}</Text> },
];

// A half-width card (Bảng điều khiển ≥ xl: two cards side by side, ~440 px): the fixed columns alone (~576 px) left
// "Chủ đề" 0 px wide — the topic unreadable, its title one letter per line (found by the web E2E, 2026-12-07).
const COMPACT = new Set(['id', 'topic', 'view', 'progress']);
const JOB_COLUMNS_COMPACT = JOB_COLUMNS.filter((c) => COMPACT.has(c.key));

export function JobTable({ jobs, empty = 'Không có job nào.', compact = false }: { jobs: JobCard[]; empty?: string; compact?: boolean }) {
  const router = useRouter();
  if (!jobs.length) return <Text className="text-sm text-slate-500">{empty}</Text>;
  return <DataTable columns={compact ? JOB_COLUMNS_COMPACT : JOB_COLUMNS} rows={jobs} rowKey={(j) => j.id}
    onRowPress={(j) => router.push(`/videos/${j.id}` as never)} />;
}

export function EventList({ events, empty = 'Chưa có sự kiện.' }: { events: EventRow[]; empty?: string }) {
  const router = useRouter();
  if (!events.length) return <Text className="text-sm text-slate-500">{empty}</Text>;
  return (
    <View testID="event-list">
      {events.map((e) => (
        <View key={e.id} className="flex-row flex-wrap items-start gap-x-3 gap-y-0.5 border-b border-slate-100 py-2 dark:border-slate-800">
          <Text className="w-24 text-xs text-slate-400">{timeAgo(e.ts)}</Text>
          {e.job_id ? (
            <Pressable accessibilityRole="link" onPress={() => router.push(`/videos/${e.job_id}` as never)}>
              <Text className="font-mono text-xs text-brand-600 dark:text-brand-500">#{e.job_id}</Text>
            </Pressable>
          ) : <Text className="font-mono text-xs text-slate-400">—</Text>}
          <Text className="text-xs font-semibold text-slate-700 dark:text-slate-200">{e.kind}</Text>
          <Text className="min-w-0 flex-1 text-xs text-slate-500">{e.detail ?? ''}</Text>
        </View>
      ))}
    </View>
  );
}

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

export function TaskTable({ items, empty = 'Chưa có tác vụ nào.' }: { items: TaskRow[]; empty?: string }) {
  const router = useRouter();
  const show = useTaskLogWindow((s) => s.show);
  if (!items.length) return <Text className="text-sm text-slate-500">{empty}</Text>;
  const columns: Column<TaskRow>[] = [
    { key: 'id', title: '#', className: 'w-10', render: (t) => <Text className="font-mono text-xs text-slate-500">{t.id}</Text> },
    { key: 'title', title: 'Tác vụ', render: (t) => <Text numberOfLines={1} className="text-sm text-slate-800 dark:text-slate-100">{t.title}{t.gpu ? ' · GPU' : ''}</Text> },
    { key: 'state', title: 'Trạng thái', className: 'w-24', render: (t) => <TaskBadge state={t.state} /> },
    { key: 'job', title: 'Job', className: 'w-16', secondary: true, render: (t) => (t.job_id ? (
      <Pressable accessibilityRole="link" onPress={() => router.push(`/videos/${t.job_id}` as never)}>
        <Text className="text-xs text-brand-600">#{t.job_id}</Text>
      </Pressable>) : <Text className={muted}>—</Text>) },
    { key: 'time', title: 'Thời gian', className: 'w-32', secondary: true, render: (t) => {
      const dur = t.started ? Math.round((t.ended ?? Date.now() / 1000) - t.started) : null;
      return <Text className={muted}>{timeAgo(t.created)}{dur !== null ? ` · ${mmss(dur)}` : ''}</Text>;
    } },
  ];
  return <DataTable columns={columns} rows={items} rowKey={(t) => String(t.id)} onRowPress={(t) => show(t.id)} />;
}
