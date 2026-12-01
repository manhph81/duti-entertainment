// Top of a job page (DrawerHeader, JobActions, ReleaseBar, NextStep of the old UI): what the job is, the buttons on the
// whole job, the release / draft, and what it needs next.
import { useRouter } from 'expo-router';
import {
  BadgeCheck, Bot, CircleStop, Copy, Download, LayoutGrid, Pause, Play, RotateCcw, Scroll, Send, SendToBack, Trash2, Undo2,
} from 'lucide-react-native';
import { useState } from 'react';
import { Image, Text, View } from 'react-native';

import type { JobDetail } from '@/api/types';
import { fileUrl } from '@/api/files';
import { download, openFile } from '@/components/media/Media';
import { PublishDialog } from '@/components/publish/PublishDialog';
import { Button, StatusBadge, TextLink } from '@/components/ui';
import { copyText } from '@/lib/clipboard';
import { costLine, stageLabel } from '@/lib/format';
import { isLocal, nextDraft, nextStep } from '@/lib/job';

import { ChannelDialog } from './JobDialogs';
import type { JobOps } from './StepPanel';

export interface HeaderOps {
  onPlay: (src: string, title: string) => void;
  onLog: () => void;
  onAuto: () => void;
  onDelete: () => void;
  onRelease: (kind: 'publish' | 'discard') => void;
  onSeries: (sid: string, action: 'pause' | 'resume') => void;
  busy: boolean;
}

export function JobHeader({ d, ops, h }: { d: JobDetail; ops: JobOps; h: HeaderOps }) {
  const router = useRouter();
  const c = d.card;
  const f = d.files ?? {};
  const cost = costLine(c);
  const go = (path: string) => router.push(path as never);
  const [dialog, setDialog] = useState<'channel' | 'publish' | null>(null);
  return (
    <View testID="job-header" className="gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
      <View className="flex-row items-start gap-3">
        {c.thumbnail ? <Image source={{ uri: fileUrl(c.id, c.thumbnail, d.files_v) }} accessibilityLabel="" className="aspect-[9/16] w-12 rounded-md" /> : null}
        <View className="min-w-0 flex-1 gap-0.5">
          <View className="flex-row flex-wrap items-center gap-2">
            <StatusBadge view={c.view} />
            <Text className="font-mono text-xs text-slate-500">#{c.id}</Text>
            <Text className="text-xs text-slate-500">{c.via === 'line' ? 'giao qua LINE' : 'làm trên máy (stage.sh / chat)'}</Text>
          </View>
          <Text accessibilityRole="header" className="font-semibold leading-snug text-slate-900 dark:text-slate-100">{c.topic}</Text>
          <Text className="text-xs text-slate-500">{c.audience}{c.target_s ? ` · ${c.target_s}s` : ''} · {c.done}/{c.total} bước</Text>
          {cost ? <Text className="text-xs text-slate-500">{cost}</Text> : null}
          <View className="flex-row flex-wrap items-center gap-1">
            <Text className="text-xs text-slate-500">📺 {c.channel ? 'Kênh' : 'Kênh mặc định'}</Text>
            {c.channel ? <TextLink small label={c.channel} onPress={() => go(`/channels/${c.channel}`)} /> : null}
            <TextLink small label="đổi" onPress={() => setDialog('channel')} />
          </View>
          {c.series ? (
            <View className="flex-row flex-wrap items-center gap-1">
              <Text className="text-xs text-slate-500">🎞 Tập {c.series.n}/{c.series.total} của series</Text>
              <TextLink small label={c.series.title || c.series.id} onPress={() => go(`/videos?series=${c.series!.id}`)} />
              {c.series.prev_job ? <><Text className="text-xs text-slate-500">· trước</Text><TextLink small label={`#${c.series.prev_job}`} onPress={() => go(`/videos/${c.series!.prev_job}`)} /></> : null}
              {c.series.next_job ? <><Text className="text-xs text-slate-500">· sau</Text><TextLink small label={`#${c.series.next_job}`} onPress={() => go(`/videos/${c.series!.next_job}`)} /></> : null}
            </View>
          ) : null}
          {(c.series?.warnings ?? []).map((w) => <Text key={w} className="text-xs text-amber-600 dark:text-amber-400">⚠ {w}</Text>)}
        </View>
      </View>

      <View className="flex-row flex-wrap gap-2">
        {f.final ? (
          <>
            <Button kind="primary" icon={Play} label="Xem video" testID="play-final" onPress={() => h.onPlay(fileUrl(c.id, f.final!, d.files_v), c.topic)} />
            <Button icon={Download} label="Tải" onPress={() => download(fileUrl(c.id, f.final!, d.files_v), `video-${c.id}.mp4`)} />
          </>
        ) : null}
        {d.captions && f.final ? <Button icon={Send} label="Đăng bài" onPress={() => setDialog('publish')} testID="open-publish" /> : null}
        {d.captions ? <Button icon={Copy} label="Sao chép caption" onPress={() => void copyText(d.captions!, 'Đã sao chép caption.')} /> : null}
        {f.contact_sheet ? <Button icon={LayoutGrid} label="Contact sheet" onPress={() => openFile(fileUrl(c.id, f.contact_sheet!, d.files_v))} /> : null}
        <Button icon={Scroll} label={`Nhật ký${d.events.length ? ` · ${d.events.length}` : ''}`} onPress={h.onLog} testID="open-log" />
        <Button icon={Bot} label={c.auto_approve ? 'Tự duyệt: bật' : 'Tự duyệt: tắt'} busy={h.busy} testID="toggle-auto" onPress={h.onAuto}
          hint={c.auto_approve ? 'Đang tự duyệt: runner tự chọn góc đề xuất, tự qua các bước khi QA đạt. Bấm để tắt (dừng chờ duyệt như thường).'
            : 'Bật: runner tự chọn góc đề xuất và tự qua các bước khi QA đạt — đang chờ duyệt thì chạy tiếp ngay.'} />
      </View>
      <JobActions d={d} ops={ops} h={h} />
      <ReleaseBar d={d} h={h} />
      {dialog === 'channel' ? <ChannelDialog d={d} onClose={() => setDialog(null)} /> : null}
      {dialog === 'publish' ? <PublishDialog id={c.id} captions={d.captions ?? ''} onClose={() => setDialog(null)} /> : null}
    </View>
  );
}

/** job-level: resume / hand to the runner / pause / cancel / delete / series */
export function JobActions({ d, ops, h }: { d: JobDetail; ops: JobOps; h: HeaderOps }) {
  const c = d.card;
  const local = isLocal(d);
  const cancellable = !local && ['running', 'pending', 'review', 'paused'].includes(c.view);
  const pausable = !local && ['running', 'pending', 'review'].includes(c.view);
  return (
    <View className="flex-row flex-wrap items-center gap-2">
      {c.view === 'failed' || c.view === 'paused' || c.reason === 'native_step' ? <Button kind="primary" icon={Play} label="Chạy tiếp" busy={ops.acting} testID="resume" onPress={() => void ops.act({ action: 'resume' })} /> : null}
      {c.view === 'cancelled' && !local ? <Button icon={RotateCcw} label="Mở lại job" busy={ops.acting} testID="reopen" onPress={() => void ops.act({ action: 'reopen' })}
        hint="Runner làm tiếp từ bước chưa xong, bằng engine đã chọn cho job. Các bước đã xong giữ nguyên." /> : null}
      {c.view === 'draft' ? (
        <>
          <Button kind="primary" icon={SendToBack} label="Giao cho runner" busy={ops.acting} onPress={() => void ops.act({ action: 'resume' })} />
          <Text className="text-xs text-slate-500">Runner làm tiếp từ bước {stageLabel(c.stage)} — hoặc tự làm từng bước bên dưới.</Text>
        </>
      ) : null}
      {pausable ? <Button icon={Pause} label="Tạm dừng job" busy={ops.acting} testID="pause" onPress={() => void ops.act({ action: 'pause' })}
        hint="Dừng job này ngay (bước đang chạy bỏ dở) — runner làm job khác. Chạy tiếp thì làm lại bước đó." /> : null}
      {c.series && ['running', 'approved'].includes(c.series.state ?? '')
        ? <Button icon={Pause} label="Tạm dừng series" onPress={() => h.onSeries(c.series!.id, 'pause')}
            hint="Chỉ chặn tập sau: tập này vẫn chạy xong (muốn dừng cả tập này: Tạm dừng job)" /> : null}
      {c.series?.state === 'paused' ? <Button icon={Play} label="Chạy tiếp series" onPress={() => h.onSeries(c.series!.id, 'resume')} /> : null}
      {cancellable ? <Button kind="danger" icon={CircleStop} label="Huỷ job" busy={ops.acting} testID="cancel" onPress={() => void ops.act({ action: 'cancel' })} /> : null}
      <Button kind="danger" icon={Trash2} label="Xoá" disabled={c.view === 'running'} hint={c.view === 'running' ? 'Đang chạy — huỷ trước' : undefined}
        testID="delete" onPress={h.onDelete} />
    </View>
  );
}

/** Bản phát hành / bản nháp of the job (studio/releases.py) */
export function ReleaseBar({ d, h }: { d: JobDetail; h: HeaderOps }) {
  const r = d.release;
  if (!r || (!r.current && !r.all_done)) return null;
  if (!r.current) {
    return <Text className="text-[11px] text-slate-500">Job đã xong — sửa / làm lại một bước sẽ giữ bản này làm bản phát hành v1 và mở bản nháp v2.</Text>;
  }
  if (!r.draft) {
    return (
      <View className="flex-row flex-wrap items-center gap-2">
        <Text className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-xs font-semibold text-emerald-600 dark:text-emerald-300">Bản phát hành v{r.current}</Text>
        <Text className="text-xs text-slate-500">Sửa / làm lại một bước sẽ mở bản nháp v{nextDraft(r)}; v{r.current} vẫn giữ nguyên.</Text>
      </View>
    );
  }
  const left = (r.left ?? []).map((s) => stageLabel(s));
  return (
    <View testID="release-draft" className="flex-row flex-wrap items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2">
      <Text className="rounded-md bg-amber-500 px-2 py-0.5 text-xs font-semibold text-slate-900">Bản nháp v{r.draft.v}</Text>
      <Text className="text-xs text-slate-600 dark:text-slate-300">từ v{r.draft.from} · {left.length ? `còn ${left.length} bước: ${left.join(', ')}` : 'đã làm xong mọi bước'}</Text>
      {r.video ? <Button small icon={Play} label={`Xem v${r.current}`} onPress={() => h.onPlay(fileUrl(d.card.id, r.video!, d.files_v), `${d.card.topic} · bản phát hành v${r.current}`)} /> : null}
      <View className="flex-1" />
      <Button small kind="ok" icon={BadgeCheck} label={`Duyệt & phát hành v${r.draft.v}`} disabled={left.length > 0} busy={h.busy}
        hint={left.length ? 'Làm xong mọi bước trước' : undefined} onPress={() => h.onRelease('publish')} />
      <Button small kind="danger" icon={Undo2} label="Huỷ nháp" busy={h.busy} onPress={() => h.onRelease('discard')} />
    </View>
  );
}

const NEXT_TONE = {
  indigo: 'border-indigo-500/30 bg-indigo-500/10', amber: 'border-amber-500/40 bg-amber-500/10',
  red: 'border-red-500/40 bg-red-500/10', emerald: 'border-emerald-500/40 bg-emerald-500/10',
};

/** What the job needs next, in words + a button doing it; a failure in words with its ways out. */
export function NextStepBox({ d, ops }: { d: JobDetail; ops: JobOps }) {
  const n = nextStep(d);
  if (!n) return null;
  const f = d.failure;
  return (
    <View testID="next-step" className={`gap-2 rounded-xl border px-4 py-3 ${NEXT_TONE[n.tone]}`}>
      <View className="flex-row flex-wrap items-center gap-x-3 gap-y-2">
        <Text className="min-w-0 flex-1 text-sm text-slate-800 dark:text-slate-100">{n.text}{n.failure && f ? ` — ${f.label}${f.lines.length ? ':' : ' — xem Nhật ký.'}` : ''}</Text>
        {n.action ? <Button kind="primary" icon={RotateCcw} label={n.action.label} disabled={'kind' in n.action && n.action.disabled} busy={'act' in n.action ? ops.acting : ops.running} testID="next-action"
          onPress={() => { const a = n.action!; void ('act' in a ? ops.act({ action: a.act }) : ops.run(a.kind, a.params)); }} /> : null}
      </View>
      {n.failure && f ? (
        <View className="gap-1">
          {f.lines.map((x) => <Text key={x} className="text-sm text-slate-700 dark:text-slate-200">✘ {x}</Text>)}
          {f.hints.map((x) => <Text key={x} className="pt-1 text-sm text-slate-700 dark:text-slate-200">💡 {x}</Text>)}
          {f.fixes.length ? (
            <View className="gap-1.5 pt-2">
              <Text className="text-xs font-semibold text-slate-700 dark:text-slate-200">Cách sửa</Text>
              {f.fixes.map((o) => (
                <View key={o.id} className={`flex-row flex-wrap items-center gap-2 rounded-lg border p-2.5 ${o.recommended ? 'border-indigo-500/50 bg-indigo-500/10' : 'border-slate-200 dark:border-slate-800'}`}>
                  <View className="min-w-56 flex-1 gap-0.5">
                    <Text className="text-sm font-medium text-slate-900 dark:text-slate-100">
                      {o.recommended ? '⭐ ' : ''}{o.label}
                      <Text className={`text-[11px] ${o.cost === '0 token' ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'}`}>  {o.cost}</Text>
                      <Text className="text-[11px] text-slate-500">  ⏱ {o.time}</Text>
                      {o.recommended ? <Text className="text-[11px] text-indigo-600 dark:text-indigo-300">  đề xuất · nhanh nhất</Text> : null}
                    </Text>
                    <Text className="text-xs text-slate-600 dark:text-slate-400">{o.effect}</Text>
                  </View>
                  <Button kind={o.recommended ? 'primary' : 'ghost'} label={o.button || 'Làm cách này'} busy={ops.acting} testID={`fix-${o.id}`}
                    onPress={() => void ops.act({ action: 'fix', fix: o.id })} />
                </View>
              ))}
            </View>
          ) : null}
        </View>
      ) : null}
      {n.cmd ? <Text selectable className="font-mono text-[11px] text-slate-500">lệnh tương đương: {n.cmd}</Text> : null}
    </View>
  );
}
