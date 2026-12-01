// One job (#/videos/<id>[?step=script] of the old UI — JobDrawer.js, here a page): header + job buttons · release ·
// what it needs next · the 9 steps · the selected step (approve / pick / feedback, content, tools). Polls while the job
// or a task of it runs (useJob). One page rendered at build time serves every id; the id is read in the client.
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ArrowLeft } from 'lucide-react-native';
import { useState } from 'react';
import { Modal, ScrollView, Text, View } from 'react-native';

import type { JobActionBody, JobDetail } from '@/api/types';
import { JobHeader, NextStepBox, type HeaderOps } from '@/components/jobs/JobHeader';
import { AgentWait, LogPanel } from '@/components/jobs/JobPanels';
import { JobEngineCard } from '@/components/jobs/JobTools';
import { PipelineSteps, StepPanel, type JobOps } from '@/components/jobs/StepPanel';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { PlayerModal, type PlayerTarget } from '@/components/media/PlayerModal';
import { AutoPublishCard } from '@/components/publish/AutoPublishCard';
import { Skeleton, SkeletonCard, SkeletonText, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Button, TextLink } from '@/components/ui';
import { stageLabel } from '@/lib/format';
import { defaultStep, pickStep, STEP_ORDER, TAB_TO_STEP } from '@/lib/job';
import { useDeleteJob, useJob, useJobAction, useRelease, useSeriesAction, useSetAuto } from '@/queries/jobs';
import { useStatus } from '@/queries/system';
import { confirm, toast } from '@/stores/feedback';

/** Confirm text before an action on the job (runAction of JobDrawer.js); null = no confirm needed. */
export function actionConfirm(d: JobDetail, body: JobActionBody): { title: string; text: string; confirmLabel: string; danger?: boolean } | null {
  const id = d.card.id;
  if (body.action === 'fix') {
    const o = d.failure?.fixes.find((x) => x.id === body.fix);
    const risk = body.fix === 'accept';
    if (body.fix === 'accept_qa') {                // ADR-0064: a step written by a model of this machine, QA still blocking
      return {
        title: 'Chấp nhận rủi ro QA?',
        text: `${o?.effect ?? ''}\nCác lỗi chặn:\n${(d.failure?.lines ?? []).map((x) => `• ${x}`).join('\n')}\nVideo có thể sai / lệch như các lỗi trên — bạn tự xem lại trước khi đăng.`,
        confirmLabel: 'Tôi chấp nhận, làm tiếp', danger: true,
      };
    }
    return {
      title: risk ? 'Chấp nhận rủi ro về độ dài?' : `${o?.label ?? 'Cách sửa'}?`,
      text: risk ? `${o?.effect ?? ''} Video giữ nguyên độ dài này khi đăng — bạn tự kiểm tra nền tảng trước khi đăng.` : o?.effect ?? '',
      confirmLabel: risk ? 'Tôi chấp nhận, dùng bản này' : 'Làm cách này', danger: risk,
    };
  }
  if (body.action === 'pause' && d.card.view === 'running') {
    return { title: `Tạm dừng job #${id}?`, confirmLabel: 'Tạm dừng',
      text: `Bước ${stageLabel(d.card.stage)} đang chạy sẽ bỏ dở (lượt gọi model đang chờ bị bỏ). Runner chuyển sang job khác; bấm Chạy tiếp thì làm lại bước này.` };
  }
  if (body.action === 'music_switch') {             // stop the AI music → library track (or the best fit)
    return { title: 'Dừng nhạc AI?', confirmLabel: 'Dừng & đổi nhạc',
      text: `Nhạc AI đang tạo sẽ bỏ, dùng ${body.track || 'bài hợp nhất trong thư viện'}. Giọng đọc + ảnh giữ nguyên.` };
  }
  if (body.action === 'music' && body.pick === 'track' && d.files?.music) {
    return { title: `Đổi nhạc sang ${body.track}?`, confirmLabel: 'Đổi nhạc', text: 'Chỉ làm lại phần nhạc (giọng + ảnh giữ nguyên), rồi dựng + render lại video.' };
  }
  if (body.action === 'cancel') return { title: `Huỷ job #${id}?`, text: 'Bước đang chạy dừng ngay, runner không làm tiếp. Các bước đã xong được giữ; muốn làm tiếp thì bấm Mở lại job.', confirmLabel: 'Huỷ job', danger: true };
  if (body.action === 'reopen') return { title: `Mở lại job #${id}?`, confirmLabel: 'Mở lại',
    text: `Runner làm tiếp từ bước ${stageLabel(d.card.stage)}, bằng engine đã chọn cho job. Các bước đã xong giữ nguyên.` };
  return null;
}

function PageSkeleton() {
  return (
    <View className="gap-5">
      <View className="gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <Skeleton className="h-5 w-2/3" />
        <SkeletonText lines={3} />
        <View className="flex-row gap-2"><Skeleton className="h-8 w-24" /><Skeleton className="h-8 w-24" /><Skeleton className="h-8 w-24" /></View>
      </View>
      <View className="flex-row flex-wrap gap-2">{STEP_ORDER.map((s) => <Skeleton key={s} className="h-16 w-[31%] md:w-[18%] lg:w-[10%]" />)}</View>
      <SkeletonCard />
    </View>
  );
}

export default function VideoDetail() {
  const params = useLocalSearchParams<{ id: string; step?: string; tab?: string }>();
  const id = params.id ?? '';
  const router = useRouter();
  const job = useJob(id);
  const status = useStatus();
  const action = useJobAction(id);
  const del = useDeleteJob();
  const auto = useSetAuto(id);
  const release = useRelease(id);
  const series = useSeriesAction();
  const task = useRunTask();
  const [player, setPlayer] = useState<PlayerTarget | null>(null);
  const [log, setLog] = useState(false);
  const skeleton = useSkeleton(job.isPending);
  const d = job.data;

  const runnerBusy = status.data?.runner?.job === id;
  const mode = d && d.card.via === 'line' ? status.data?.creative_mode || 'claude' : 'local';
  const step = d ? pickStep(d, params.step) ?? TAB_TO_STEP[params.tab ?? ''] ?? defaultStep(d) : '';

  const ops: JobOps = {
    acting: action.isPending,
    running: task.pending,
    run: (kind, p, ask) => task.run(kind, p, ask),
    act: async (body, opts) => {
      if (!d) return;
      if (body.action === 'feedback' && !body.text) {
        toast('Ghi góp ý trước đã.', { type: 'warn' });
        return;
      }
      const ask = actionConfirm(d, body);
      if (ask && !(await confirm(ask))) return;
      try {
        const r = await action.mutateAsync(body);
        toast(r.reply, { type: 'success', ms: 6000 });
        const fresh = (await job.refetch()).data;
        const q = fresh?.queue;                     // e.g. an angle picked: say what runs next and why it waits
        if (q && !q.agent && (q.busy || q.blocked || (q.ahead ?? []).length)) {
          toast(`Bước tiếp theo: ${stageLabel(q.next)} — ${q.busy ? `chờ runner xong #${q.busy.job} (${stageLabel(q.busy.stage) || '…'})` : 'đang xếp hàng'}, tới lượt tự chạy.`, { type: 'info', ms: 8000 });
        }
        // job made on this machine: no runner goes on by itself → "Duyệt → render" starts the render task too
        if (opts?.then === 'render') await task.run('render', { job: id });
      } catch (e) {
        toast((e as Error).message, { type: 'error', ms: 8000 });
      }
    },
  };

  const h: HeaderOps = {
    busy: auto.isPending || release.isPending || series.isPending,
    onPlay: (src, title) => setPlayer({ id, title, src, duration_s: d?.card.duration_s }),
    onLog: () => setLog(true),
    onAuto: async () => {
      if (!d) return;
      const on = !d.card.auto_approve;
      if (on && !(await confirm({ title: 'Bật tự duyệt?', confirmLabel: 'Bật',
        text: 'Runner sẽ tự chọn góc video đề xuất, tự qua Kịch bản / Cảnh / Giọng · ảnh · nhạc / Render khi QA đạt và chạy tới khi ra video. Bước đang chờ duyệt (nếu có) chạy tiếp ngay.' }))) return;
      auto.mutate(on, { onSuccess: (r) => toast(r.reply, { type: 'success' }), onError: (e) => toast(e.message, { type: 'error' }) });
    },
    onDelete: async () => {
      if (!d) return;
      if (!(await confirm({ title: `Xoá job #${id}?`, danger: true, confirmLabel: 'Xoá',
        text: `“${d.card.topic}”\nThư mục job được chuyển vào projects/_trash/ (khôi phục được bằng tay), số job không dùng lại.` }))) return;
      del.mutate(id, {
        onSuccess: (r) => { toast(`Đã chuyển #${id} vào ${r.trashed}`, { type: 'success' }); router.replace('/videos' as never); },
        onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
      });
    },
    onRelease: async (kind) => {
      const r = d?.release;
      if (!r?.draft) return;
      const ok = await confirm(kind === 'publish'
        ? { title: `Phát hành bản nháp v${r.draft.v}?`, confirmLabel: 'Phát hành', text: `Bản nháp thành bản phát hành v${r.draft.v} (video, caption, mọi bước). v${r.current} vẫn được giữ trong releases/.` }
        : { title: `Huỷ bản nháp v${r.draft.v}?`, confirmLabel: 'Huỷ nháp', danger: true,
            text: `Job trở về đúng bản phát hành v${r.current}. Những gì làm trong nháp được chuyển vào versions/_draft (không xoá).` });
      if (!ok) return;
      release.mutate(kind, {
        onSuccess: (out) => toast(kind === 'publish' ? `✅ Đã phát hành v${out.current}.` : `Đã huỷ nháp — job về bản phát hành v${out.current}.`, { type: 'success' }),
        onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
      });
    },
    onSeries: async (sid, act) => {
      if (act === 'pause' && !(await confirm({ title: `Tạm dừng series ${sid}?`, confirmLabel: 'Tạm dừng',
        text: 'Tập đang làm vẫn chạy xong; tập sau chưa được tạo cho tới khi bấm “Chạy tiếp series”. Muốn dừng hẳn tập này thì dùng “Huỷ job”.' }))) return;
      series.mutate({ sid, action: act }, { onSuccess: (r) => toast(r.reply, { type: 'success' }), onError: (e) => toast(e.message, { type: 'error' }) });
    },
  };

  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <View className="flex-row items-center gap-2">
        <Button small icon={ArrowLeft} label="Video của tôi" onPress={() => (router.canGoBack() ? router.back() : router.replace('/videos' as never))} />
        {d ? <TextLink small label="Hàng đợi của job" onPress={() => router.push(`/queue?job=${id}` as never)} /> : null}
      </View>
      {d ? (
        <>
          <JobHeader d={d} ops={ops} h={h} />
          <AutoPublishCard job={id} />
          <AgentWait d={d} />
          <NextStepBox d={d} ops={ops} />
          <View className="gap-2">
            <Text className="text-xs font-semibold uppercase tracking-wide text-slate-500">Tiến trình <Text className="font-normal normal-case">— bấm một bước để xem chi tiết</Text></Text>
            <PipelineSteps d={d} selected={step} runnerBusy={runnerBusy} mode={mode} onSelect={(s) => router.setParams({ step: s })} />
          </View>
          <StepPanel d={d} ops={ops} stage={step} runnerBusy={runnerBusy} mode={mode} onSelect={(s) => router.setParams({ step: s })} />
          <JobEngineCard d={d} ops={ops} />
        </>
      ) : job.isError ? <ErrorCard error={job.error} onRetry={() => void job.refetch()} />
        : skeleton ? <PageSkeleton /> : null}

      <PlayerModal target={player} onClose={() => setPlayer(null)} />
      <Modal visible={log && !!d} transparent animationType="fade" onRequestClose={() => setLog(false)}>
        <View className="flex-1 items-center justify-center bg-black/50 p-3">
          <View testID="job-log" className="max-h-full w-full max-w-3xl gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950">
            <Text className="text-base font-semibold text-slate-900 dark:text-slate-100">Nhật ký · #{id}</Text>
            <ScrollView className="max-h-[70vh]">{d ? <LogPanel d={d} /> : null}</ScrollView>
            <View className="items-end"><Button label="Đóng" onPress={() => setLog(false)} /></View>
          </View>
        </View>
      </Modal>
    </ScrollView>
  );
}
