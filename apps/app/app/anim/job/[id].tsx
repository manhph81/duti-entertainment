// Làm hoạt hình 2D · Xem + sửa một tập (Episode.js, docs/ANIMATION-PLAN.md A7). The page plays in the stage with its
// voices (web); every line can change speaker, words, face, arms, move → PUT /api/anim/jobs/<id>/lines: the steps after
// them "chưa làm"; same words → the page is rebuilt at once, new words → Đọc giọng (task anim_voices) then Dựng + render
// (task anim_render). The cards: another picture / a text card / none (ADR-0053 K2). One page rendered at build time serves every id; the id is read in the client.
import { useQueryClient } from '@tanstack/react-query';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ArrowLeft, Check, Clapperboard, Mic, PlayCircle, Save } from 'lucide-react-native';
import { useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import type { AnimLine } from '@/api/types';
import { CardsPanel } from '@/components/anim/Cards';
import { canPreview, EpisodeStage } from '@/components/anim/EpisodeStage';
import { LinesTable } from '@/components/anim/Lines';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { VideoView } from '@/components/media/Media';
import { AutoPublishCard } from '@/components/publish/AutoPublishCard';
import { SkeletonCard, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, TextLink } from '@/components/ui';
import {
  castLine, changedLines, episodeBusy, savedText, scenesLine, staleVoices, STEP_ICON, STEP_LABEL, waitingStep, type LineDraft,
} from '@/lib/anim';
import { useAnimEpisode, useSaveAnimLines } from '@/queries/anim';
import { useJobAction } from '@/queries/jobs';
import { keys } from '@/queries/keys';
import { useTaskOff } from '@/queries/system';
import { toast } from '@/stores/feedback';

export default function AnimEpisodePage() {
  const { id: raw } = useLocalSearchParams<{ id: string }>();
  const job = String(raw ?? '');
  const router = useRouter();
  const q = useAnimEpisode(job);
  const skeleton = useSkeleton(q.isPending);
  const save = useSaveAnimLines(job);
  const act = useJobAction(job);
  const task = useRunTask();
  const voicesOff = useTaskOff('anim_voices');
  const qc = useQueryClient();
  const seekRef = useRef<((ln: AnimLine) => void) | null>(null);
  const [drafts, setDrafts] = useState<Record<string, LineDraft>>({});
  const [video, setVideo] = useState(false);
  const ep = q.data;

  const back = <View className="self-start"><Button small icon={ArrowLeft} label="Tập hoạt hình" onPress={() => router.push('/anim?tab=san-xuat')} /></View>;
  if (!ep) {
    return (
      <ScrollView className="flex-1" contentContainerClassName="gap-4 p-3 md:p-6">
        {back}
        {q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} /> : skeleton ? <SkeletonCard /> : null}
      </ScrollView>
    );
  }

  const wide = ep.width > ep.height;
  const busy = episodeBusy(ep);
  const stale = staleVoices(ep);
  const waiting = waitingStep(ep);

  const onSave = () => {
    const lines = changedLines(ep.lines, drafts);
    if (!lines.length) { toast('Chưa sửa câu nào.', { type: 'info' }); return; }
    save.mutate(lines, {
      onSuccess: (r) => {
        const m = savedText(r);
        toast(m.text, { type: m.warn ? 'warn' : 'success', ms: 9000 });
        setDrafts({});
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 9000 }),
    });
  };
  const runAct = (action: 'resume' | 'approve') => act.mutate({ action }, {
    onSuccess: (r) => { toast(r.reply || 'Đã gửi cho runner.', { type: 'success', ms: 6000 }); void qc.invalidateQueries({ queryKey: keys.anim.all }); },
    onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
  });

  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-4 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <View className="flex-row flex-wrap items-center gap-2">
        {back}
        <Text accessibilityRole="header" className="font-semibold text-slate-900 dark:text-slate-100">#{ep.job} · {ep.title || ''}</Text>
        <Text className="text-xs text-slate-500">{castLine(ep)}</Text>
      </View>
      <View className="flex-row flex-wrap gap-1.5" testID="anim-steps">
        {ep.steps.map((s) => (
          <View key={s.stage} className={`rounded-full border px-2 py-0.5 ${s.status === 'awaiting_human' ? 'border-amber-500/40 bg-amber-500/10' : 'border-slate-200 dark:border-slate-800'}`}>
            <Text className={`text-xs ${s.status === 'completed' || s.status === 'awaiting_human' ? 'text-slate-700 dark:text-slate-200' : 'text-slate-500'}`}>
              {STEP_ICON[s.status] || '⬜'} {STEP_LABEL[s.stage] || s.stage}
            </Text>
          </View>
        ))}
      </View>
      <AutoPublishCard job={ep.job} />
      {busy ? <Text className="text-xs text-amber-600 dark:text-amber-400">⏳ Runner / tác vụ đang làm job này — sửa câu được sau khi xong.</Text> : null}
      <View className={`gap-4 ${wide ? '' : 'lg:flex-row'}`}>
        <View className={`gap-2 ${wide ? '' : 'lg:w-[22rem]'}`}>
          {ep.page ? <EpisodeStage ep={ep} seekRef={seekRef} />
            : <EmptyState title="Chưa có trang dựng" hint={stale ? `Còn ${stale} câu chưa có giọng — bấm Đọc giọng.` : 'Bấm Dựng + render, hoặc chạy tiếp job.'} />}
          {ep.final ? (
            <View className="gap-2">
              <TextLink label={`${video ? '▾' : '▸'} 🎬 Video đã render (final.mp4)`} onPress={() => setVideo(!video)} />
              {video ? <VideoView src={fileUrl(ep.job, 'final.mp4', ep.page_v)} landscape={wide} testID="anim-final" /> : null}
            </View>
          ) : null}
          <View className="flex-row flex-wrap gap-2">
            {voicesOff ? null : <Button small icon={Mic} label={stale ? `Đọc giọng (${stale} câu)` : 'Đọc giọng'} disabled={busy} busy={task.pending}
              hint="Chỉ đọc câu mới / đổi lời / đổi người nói (VieNeu, dùng GPU)" onPress={() => void task.run('anim_voices', { job: ep.job })} testID="anim-voices" />}
            <Button small kind="primary" icon={Clapperboard} label="Dựng + render" disabled={busy || stale > 0} busy={task.pending}
              hint={stale ? 'Đọc giọng trước' : 'HyperFrames → video + nhạc nền → final.mp4 (vài phút)'} onPress={() => void task.run('anim_render', { job: ep.job })} testID="anim-render" />
            <Button small icon={PlayCircle} label="Chạy tiếp job" disabled={busy} busy={act.isPending}
              hint="Runner làm các bước còn lại (giọng, dựng, render, caption)" onPress={() => runAct('resume')} />
            {waiting ? <Button small kind="ok" icon={Check} label={`Duyệt ${STEP_LABEL[waiting.stage] || waiting.stage}`} disabled={busy} busy={act.isPending} onPress={() => runAct('approve')} /> : null}
          </View>
        </View>
        <View className="min-w-0 flex-1 gap-2">
          <View className="flex-row flex-wrap items-center justify-between gap-2">
            <Text className="text-sm font-semibold text-slate-800 dark:text-slate-200">{ep.lines.length} câu · {scenesLine(ep)}</Text>
            <Button kind="primary" icon={Save} label="Lưu câu đã sửa" disabled={busy} busy={save.isPending} onPress={onSave} testID="anim-save" />
          </View>
          <LinesTable lines={ep.lines} cast={ep.cast} drafts={drafts} disabled={busy}
            onChange={(d) => setDrafts((x) => ({ ...x, [d.id]: d }))} onSeek={canPreview && ep.page ? (ln) => seekRef.current?.(ln) : undefined} />
          <Text className="text-[11px] text-slate-500">
            Sửa xong bấm Lưu: các bước sau (giọng, dựng, render, caption) về “chưa làm”, bản cũ giữ trong versions/.
            Chỉ đổi mặt / tay / hành động thì trang dựng lại ngay; đổi lời hoặc người nói thì đọc lại giọng câu đó trước.
          </Text>
          <CardsPanel ep={ep} disabled={busy} />
        </View>
      </View>
    </ScrollView>
  );
}
