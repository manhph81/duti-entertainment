// Steps of a cartoon job (pipeline animation) in the job's step panel, from the episode (GET /api/anim/jobs/<id>):
//   Phân cảnh   = every line by scene with who says it and how it is acted
//   Giọng đọc   = each line's voice (length, listen) + each character's voice (đổi giọng) + Đọc lại giọng (task anim_voices)
//   Dựng trang  = the HTML page built from puppets + backgrounds + voices, played in place (not a video yet)
//   Render video = final.mp4 recorded from that page + QA, Render lại (task anim_render)
// The old ui/ shows them on the episode page (#/anim/job/<id>, Episode.js); a link there edits lines.
import { useRouter } from 'expo-router';
import { Clapperboard, Film, Mic } from 'lucide-react-native';
import { useRef } from 'react';
import { Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import type { AnimEpisode, AnimLine, JobDetail } from '@/api/types';
import { EpisodeStage } from '@/components/anim/EpisodeStage';
import { AudioView } from '@/components/media/Media';
import { SkeletonCard } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, CapOff, Card, Select } from '@/components/ui';
import { actedAs, castLine, episodeBusy, linesByScene, scenesLine, speakerOf, staleVoices, voiceFile, voiceSummary } from '@/lib/anim';
import { useAnimEpisode, useSetPuppet } from '@/queries/anim';
import { useTaskOff } from '@/queries/system';
import { toast } from '@/stores/feedback';

import { RenderPanel } from './JobPanels';
import type { JobOps } from './StepPanel';

export const ANIM_STEPS = ['animation_plan', 'voices', 'compose', 'render'];

function PlanView({ ep }: { ep: AnimEpisode }) {
  return (
    <View className="gap-3" testID="anim-plan">
      {linesByScene(ep).map((sc) => (
        <View key={sc.label} className="gap-1.5 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
          <Text className="text-sm font-semibold text-slate-800 dark:text-slate-200">{sc.label}</Text>
          {sc.lines.map((l) => (
            <View key={l.id} className="gap-0.5">
              <Text className="text-sm text-slate-700 dark:text-slate-300">
                <Text className="text-xs text-slate-500">{l.id} · </Text>
                <Text className="font-medium">{speakerOf(ep.cast, l.who).name || l.who}</Text>: “{l.narration}”
              </Text>
              {actedAs(l) ? <Text className="pl-4 text-xs text-slate-500">{actedAs(l)}</Text> : null}
            </View>
          ))}
        </View>
      ))}
    </View>
  );
}

/** each character's voice (puppet.json: the same character in every episode) + read the changed lines again */
function VoiceTool({ d, ep, ops }: { d: JobDetail; ep: AnimEpisode; ops: JobOps }) {
  const set = useSetPuppet();
  const voicesOff = useTaskOff('anim_voices');              // VieNeu: the voice models of this machine
  const busy = episodeBusy(ep);
  const stale = staleVoices(ep);
  const options = d.voice_options ?? [];
  const change = (pid: string, name: string, voice: string) => set.mutate({ pid, voice }, {
    onSuccess: () => toast(`Đã đổi giọng ${name} → ${voice}. Bấm “Đọc lại giọng” để đọc lại câu của ${name}.`, { type: 'success', ms: 8000 }),
    onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
  });
  return (
    <Card title="Đổi giọng nhân vật" testID="anim-voice-tool">
      {ep.cast.map((c) => (
        <View key={c.puppet} className="min-w-64 gap-1">
          <Text className="text-sm font-semibold text-slate-800 dark:text-slate-200" testID={`anim-voice-name-${c.puppet}`}>
            {c.name}{c.role ? <Text className="text-xs font-normal text-slate-500"> · {c.role}</Text> : null}
          </Text>
          <Select label={`Giọng ${c.name}`} value={c.voice ?? ''} disabled={busy || set.isPending} testID={`anim-voice-${c.puppet}`}
            options={[...(c.voice && !options.some((o) => o.id === c.voice) ? [{ value: c.voice, label: c.voice }] : []),
              ...(c.voice ? [] : [{ value: '', label: 'Chưa có giọng' }]),
              ...options.map((o) => ({ value: o.id, label: o.label }))]}
            onChange={(v) => { if (v && v !== c.voice) change(c.puppet, c.name, v); }} />
        </View>
      ))}
      <Text className="text-[11px] text-slate-500">Giọng gắn với nhân vật: đổi ở đây là đổi cho mọi tập có nhân vật đó (tập đã render giữ video cũ tới khi render lại).</Text>
      <CapOff reason={voicesOff} what="Đọc giọng" />
      <View className={voicesOff ? 'hidden' : 'flex-row flex-wrap gap-2'}>
        <Button icon={Mic} label={stale ? `Đọc lại giọng (${stale} câu)` : 'Đọc lại giọng'} disabled={busy} busy={ops.running} testID="anim-run-voices"
          hint="Chỉ đọc câu mới / đổi lời / đổi giọng (VieNeu); các bước sau về “chưa làm”" onPress={() => void ops.run('anim_voices', { job: ep.job })} />
      </View>
      {busy ? <Text className="text-xs text-amber-600 dark:text-amber-400">⏳ Runner / tác vụ đang làm job này — đổi giọng được khi xong.</Text> : null}
    </Card>
  );
}

function VoicesView({ ep }: { ep: AnimEpisode }) {
  const v = voiceSummary(ep);
  return (
    <View className="gap-2" testID="anim-voices">
      <Text className="text-xs text-slate-500">
        {castLine(ep)} · tổng {v.total.toFixed(1)} s{v.missing ? ` · ${v.missing} câu chưa có giọng` : ''}
      </Text>
      {ep.lines.map((l) => (
        <View key={l.id} className="gap-1 border-b border-slate-100 pb-2 dark:border-slate-800">
          <Text className="text-sm text-slate-700 dark:text-slate-300">
            <Text className="text-xs text-slate-500">{l.id} · {speakerOf(ep.cast, l.who).name || l.who}
              {l.voice_ok && l.voice_s ? ` · ${l.voice_s.toFixed(1)} s` : ''} · </Text>
            {l.narration}
            {l.voice_ok ? null : <Text className="text-xs font-semibold text-amber-600"> · chưa có giọng</Text>}
          </Text>
          {l.voice_ok ? <AudioView src={fileUrl(ep.job, voiceFile(l))} testID={`voice-${l.id}`} /> : null}
        </View>
      ))}
    </View>
  );
}

function RenderButton({ ep, ops, label }: { ep: AnimEpisode; ops: JobOps; label: string }) {
  const stale = staleVoices(ep);
  return (
    <Button kind="primary" icon={Film} label={label} disabled={episodeBusy(ep) || stale > 0} busy={ops.running} testID="anim-run-render"
      hint={stale ? `Còn ${stale} câu chưa có giọng — đọc giọng trước (bước Giọng đọc)` : 'Dựng trang + HyperFrames quay video + nhạc nền → final.mp4 (vài phút)'}
      onPress={() => void ops.run('anim_render', { job: ep.job })} />
  );
}

/** Dựng trang: the page itself, played with its voices (web) — the step before the video */
function ComposeView({ ep, ops }: { ep: AnimEpisode; ops: JobOps }) {
  const seekRef = useRef<((ln: AnimLine) => void) | null>(null);
  return (
    <View className="gap-3" testID="anim-compose">
      <Text className="text-xs text-slate-500">{ep.lines.length} câu · {scenesLine(ep)} · khổ {ep.width}×{ep.height}</Text>
      {ep.page ? <View className={ep.width > ep.height ? '' : 'max-w-sm'}><EpisodeStage ep={ep} seekRef={seekRef} /></View>
        : <EmptyState title="Chưa có trang dựng" hint={staleVoices(ep) ? `Còn ${staleVoices(ep)} câu chưa có giọng — đọc giọng trước.` : 'Bấm Dựng + render.'} />}
      <Text className="text-[11px] text-slate-500">Trang dựng = bản xem thử chạy trong trình duyệt (nhân vật, phông, giọng, phụ đề), chưa có nhạc nền. Bước Render video quay trang này thành final.mp4.</Text>
      <View className="flex-row flex-wrap gap-2"><RenderButton ep={ep} ops={ops} label="Dựng + render" /></View>
    </View>
  );
}

export function AnimStepPanel({ d, ops, stage }: { d: JobDetail; ops: JobOps; stage: string }) {
  const id = d.card.id;
  const q = useAnimEpisode(id);
  const router = useRouter();
  if (q.isPending) return <SkeletonCard />;
  if (q.error) return <ErrorCard error={q.error} onRetry={() => void q.refetch()} />;
  const ep = q.data;
  if (!ep) return null;
  return (
    <View className="gap-3">
      {stage === 'voices' ? <><VoicesView ep={ep} /><VoiceTool d={d} ep={ep} ops={ops} /></>
        : stage === 'compose' ? <ComposeView ep={ep} ops={ops} />
          : stage === 'render' ? <><RenderPanel d={d} /><View className="flex-row flex-wrap gap-2">
            <RenderButton ep={ep} ops={ops} label={d.files?.final ? 'Render lại' : 'Render'} /></View></>
            : <PlanView ep={ep} />}
      <View className="flex-row">
        <Button icon={Clapperboard} label="Xem + sửa tập" testID="open-episode"
          hint="Xem trang hoạt hình, sửa người nói / lời / mặt / tay / hành động" onPress={() => router.push(`/anim/job/${id}` as never)} />
      </View>
    </View>
  );
}
