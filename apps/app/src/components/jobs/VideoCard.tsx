// One job as a 9:16 card (VideoCard.js): thumbnail, status, ▶, title, chips, progress, "Tạo … trước" and
// Đăng · Tải · Xoá. The screen gives the handlers.
import { Check, Clapperboard, Download, Film, Play, Send, Trash2 } from 'lucide-react-native';
import { Image, Pressable, Text, View } from 'react-native';

import type { JobCard } from '@/api/types';
import { fileUrl } from '@/api/files';
import { StatusBadge } from '@/components/ui';
import { costLine, duration, stageLabel, timeAgo } from '@/lib/format';
import { progressLine } from '@/lib/progress';

const chip = 'rounded px-1.5 py-0.5';
const chipText = 'text-[10px] font-semibold';

export interface VideoCardActions {
  onOpen: (j: JobCard) => void;
  onPlay: (j: JobCard) => void;
  onPublish: (j: JobCard) => void;
  onDownload: (j: JobCard) => void;
  onDelete: (j: JobCard) => void;
  onSelect: (j: JobCard) => void;
}

function Progress({ job }: { job: JobCard }) {
  if (job.view === 'done') return null;
  const pct = job.total ? Math.round((job.done / job.total) * 100) : 0;
  const extra = job.progress ? progressLine(job.progress) : job.who ?? '';
  return (
    <View className="gap-1">
      <View className="h-1 overflow-hidden rounded-full bg-white/15"><View className="h-full bg-indigo-400" style={{ width: `${pct}%` }} /></View>
      <Text numberOfLines={1} className="text-[10px] text-slate-300">{job.done}/{job.total} · {stageLabel(job.stage)}{extra ? ` · ${extra}` : ''}</Text>
    </View>
  );
}

export function VideoCard({ job, selecting = false, selected = false, actions }: {
  job: JobCard; selecting?: boolean; selected?: boolean; actions: VideoCardActions;
}) {
  const cost = costLine(job);
  return (
    <View testID={`card-${job.id}`}
      className={`overflow-hidden rounded-xl border bg-white dark:bg-slate-900 ${selected ? 'border-brand-500' : 'border-slate-200 hover:border-brand-500/40 dark:border-slate-800'}`}>
      <Pressable accessibilityRole="button" accessibilityLabel={`Job ${job.id}: ${job.topic}`}
        accessibilityState={selecting ? { checked: selected } : undefined}
        onPress={() => (selecting ? actions.onSelect(job) : actions.onOpen(job))} className="relative aspect-[9/16] overflow-hidden bg-slate-900">
        {job.thumbnail ? (
          <Image source={{ uri: fileUrl(job.id, job.thumbnail, job.files_v) }} accessibilityIgnoresInvertColors
            className="absolute inset-0 h-full w-full" resizeMode="cover" />
        ) : (
          <View className="absolute inset-0 items-center justify-center bg-indigo-950">
            {job.view === 'done' ? <Film size={40} color="#a5b4fc80" /> : <Clapperboard size={40} color="#a5b4fc80" />}
          </View>
        )}
        <View className="absolute left-2 top-2 flex-row items-center gap-1">
          <StatusBadge view={job.view} />
          {job.release?.draft ? <View className={`${chip} bg-amber-500`}><Text className={`${chipText} text-slate-900`}>Nháp v{job.release.draft}</Text></View>
            : job.release?.current ? <View className={`${chip} bg-emerald-600/80`}><Text className={`${chipText} text-white`}>v{job.release.current}</Text></View> : null}
        </View>
        <View className={`absolute right-2 top-2 ${chip} bg-black/50`}><Text className="font-mono text-[10px] text-slate-200">#{job.id}</Text></View>
        {selecting ? (
          <View className={`absolute right-2 top-9 h-5 w-5 items-center justify-center rounded border-2 ${selected ? 'border-brand-500 bg-brand-500' : 'border-white/80 bg-black/30'}`}>
            {selected ? <Check size={14} color="#fff" /> : null}
          </View>
        ) : null}
        {job.has_final && !selecting ? (
          <Pressable accessibilityRole="button" accessibilityLabel="Xem video" onPress={() => actions.onPlay(job)}
            className="absolute left-1/2 top-1/2 -ml-6 -mt-6 h-12 w-12 items-center justify-center rounded-full bg-white/90 hover:bg-white">
            <Play size={20} color="#0f172a" fill="#0f172a" />
          </Pressable>
        ) : null}
        <View className="absolute inset-x-0 bottom-0 gap-1.5 bg-black/70 p-3">
          <Text numberOfLines={2} className="text-[13px] font-semibold text-white">{job.topic}</Text>
          <View className="flex-row flex-wrap items-center gap-1.5">
            {job.character ? <View className={`${chip} bg-amber-400`}><Text className={`${chipText} text-slate-900`}>👤 {job.character}</Text></View> : null}
            {job.auto_approve ? <View className={`${chip} bg-indigo-500`}><Text className={`${chipText} text-white`}>🤖 Tự duyệt</Text></View> : null}
            {job.series ? <View className={`${chip} bg-fuchsia-500`}><Text className={`${chipText} text-white`}>🎞 {job.series.id} · {job.series.n}/{job.series.total}</Text></View> : null}
            {job.channel ? <View className={`${chip} bg-sky-500`}><Text className={`${chipText} text-white`}>📺 {job.channel}</Text></View> : null}
            <View className={`${chip} bg-white/15`}><Text className="text-[10px] text-slate-100">{job.via === 'line' ? 'LINE' : 'Local'}</Text></View>
            {job.duration_s || job.target_s ? <Text className="text-[10px] text-slate-200">{duration(job.duration_s || job.target_s)}</Text> : null}
            {job.qa_passed === false ? <View className={`${chip} bg-red-500/80`}><Text className="text-[10px] text-white">QA ✘</Text></View> : null}
            {job.state === 'waiting_agent' ? <View className={`${chip} bg-amber-400`}><Text className={`${chipText} text-slate-900`}>💬 Chờ agent chat</Text></View> : null}
          </View>
          <Progress job={job} />
          {cost ? <Text numberOfLines={1} className="text-[10px] text-slate-300">{cost}</Text> : null}
        </View>
      </Pressable>
      <View className="flex-row items-center gap-1 px-2.5 py-2">
        <Text numberOfLines={1} className="min-w-0 flex-1 text-[11px] text-slate-500">{timeAgo(job.created)}</Text>
        <Pressable accessibilityRole="button" accessibilityLabel="Đăng lên YouTube / Facebook / TikTok" disabled={job.view !== 'done'}
          onPress={() => actions.onPublish(job)} className={`rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800 ${job.view === 'done' ? '' : 'opacity-40'}`}>
          <Send size={14} color="#64748b" />
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel={job.has_final ? 'Tải final.mp4' : 'Chưa có video'} disabled={!job.has_final}
          onPress={() => actions.onDownload(job)} className={`rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800 ${job.has_final ? '' : 'opacity-40'}`}>
          <Download size={14} color="#64748b" />
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="Xoá (chuyển vào projects/_trash/)" onPress={() => actions.onDelete(job)}
          className="rounded p-1 hover:bg-red-500/10">
          <Trash2 size={14} color="#64748b" />
        </Pressable>
      </View>
    </View>
  );
}
