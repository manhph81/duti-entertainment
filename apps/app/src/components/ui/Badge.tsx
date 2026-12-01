import { Text, View } from 'react-native';

import type { JobView } from '@/api/types';
import { TONE_CLASS, VIEWS, type Tone } from '@/lib/format';

/** Small coloured chip. */
export function Chip({ label, tone = 'gray', solid }: { label: string; tone?: Tone; solid?: string }) {
  const t = TONE_CLASS[tone];
  return (
    <View className={`flex-row items-center self-start rounded-md border px-2 py-0.5 ${solid ?? t.box}`}>
      <Text className={`text-[11px] font-semibold ${solid ? 'text-white' : t.text}`}>{label}</Text>
    </View>
  );
}

/** Status of a job view (running, review, done…) — StatusBadge of the old UI. */
export function StatusBadge({ view }: { view: string }) {
  const v = VIEWS[view as JobView] ?? { label: view || '?', tone: 'gray' as Tone };
  const t = TONE_CLASS[v.tone];
  return (
    <View testID={`status-${view}`} className={`flex-row items-center gap-1 self-start rounded-md border px-2 py-0.5 ${t.box}`}>
      {view === 'running' ? <View className="h-1.5 w-1.5 rounded-full bg-indigo-400" /> : null}
      <Text className={`text-[11px] font-semibold ${t.text}`}>{v.label}</Text>
    </View>
  );
}

const TASK_STATE: Record<string, [string, Tone]> = {
  queued: ['Đang chờ', 'sky'],
  running: ['Đang chạy', 'indigo'],
  done: ['Xong', 'emerald'],
  failed: ['Lỗi', 'red'],
  cancelled: ['Đã huỷ', 'gray'],
  interrupted: ['Bị ngắt', 'amber'],
};

/** State of a background task (TaskBadge of TaskLog.js). */
export function TaskBadge({ state }: { state: string }) {
  const [label, tone] = TASK_STATE[state] ?? [state, 'gray'];
  return <Chip label={label} tone={tone} />;
}
