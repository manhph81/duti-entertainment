// The 9 steps of a job as a clickable strip (PipelineSteps.js) and the detail of the selected step (StepPanel.js): its
// state, who made it, what it waits for (ApprovalPanel.js), its content and the tools acting on it (JobTools.js).
// "Sửa tay" swaps the content for the step editor; "Lịch sử" opens the versions (compare / restore).
import { CircleCheck, CircleDot, CirclePause, Film, Hand, History, LoaderCircle, Pencil, RotateCcw } from 'lucide-react-native';
import { useState, type ReactNode } from 'react';
import { Pressable, Text, View } from 'react-native';

import type { TaskParams } from '@/api/events';
import type { JobActionBody, JobDetail, StageRow } from '@/api/types';
import { Button, CapOff, Checkbox, Input } from '@/components/ui';
import { EDITABLE } from '@/lib/editors';
import { stageLabel, timeAgo } from '@/lib/format';
import { useTaskOff } from '@/queries/system';
import {
  LOCAL_ONLY_NOTE, plannedEngine,
  artifactOf, CREATIVE, isLocal, purposeOf, runnerOwns, stageEngine, stepState, taskParams, type StepTone,
} from '@/lib/job';

import { AnimStepPanel } from './AnimSteps';
import { DUB_STEPS, DubStepPanel } from './DubSteps';
import { MUSIC_LYRIC_STEPS, MusicLyricStepPanel } from './MusicLyricSteps';
import { StepEditor } from './editors/StepEditor';
import {
  AgentWait, AssetProgressView, BriefPanel, CaptionPanel, MediaPanel, ProposalPanel, RenderPanel, ResearchPanel, ScenesPanel, ScriptPanel,
} from './JobPanels';
import { AssetsTool, CharacterTool, Cmd, CreativeTool, Tool, VoiceLockedTool } from './JobTools';
import { VersionsDialog } from './VersionsDialog';

/** What the job page lets the step panels do (the page owns the confirms, toasts and reloads). */
export interface JobOps {
  act: (body: JobActionBody, opts?: { then?: 'render' }) => Promise<void>;
  run: (kind: string, params: TaskParams, ask?: { title: string; text: string }) => Promise<unknown>;
  acting: boolean;
  running: boolean;
}

const TONE_BOX: Record<StepTone, string> = {
  passed: 'border-emerald-500/40', waiting: 'border-amber-500/60 bg-amber-500/5', active: 'border-indigo-500/60 bg-indigo-500/5',
  failed: 'border-red-500/50 bg-red-500/5', next: 'border-slate-400 border-dashed dark:border-slate-600', todo: 'border-slate-200 dark:border-slate-800',
};
const TONE_ICON: Record<StepTone, [typeof CircleCheck, string]> = {
  passed: [CircleCheck, '#10b981'], waiting: [Hand, '#f59e0b'], active: [LoaderCircle, '#6366f1'],
  failed: [CirclePause, '#ef4444'], next: [CircleDot, '#64748b'], todo: [CircleDot, '#cbd5e1'],
};

function EngineChip({ s, local, mode }: { s: StageRow; local: boolean; mode: string }) {
  const e = stageEngine(s, local, mode);
  return (
    <Text numberOfLines={1} accessibilityHint={e.actual ? 'đã làm bằng' : 'sẽ làm bằng'}
      className={`self-center rounded border px-1 text-[9px] text-slate-500 ${e.actual ? 'border-slate-300 dark:border-slate-700' : 'border-dashed border-slate-300 opacity-80 dark:border-slate-700'}`}>
      {e.label}
    </Text>
  );
}

export function PipelineSteps({ d, selected, onSelect, runnerBusy, mode }: {
  d: JobDetail; selected: string; onSelect: (stage: string) => void; runnerBusy: boolean; mode: string;
}) {
  const local = isLocal(d);
  return (
    <View testID="pipeline-steps" className="flex-row flex-wrap gap-2">
      {d.stages.map((s, i) => {
        const [tone, label] = stepState(s, d.card.stage, runnerBusy);
        const [Icon, color] = TONE_ICON[tone];
        const on = s.stage === selected;
        return (
          <Pressable key={s.stage} accessibilityRole="button" accessibilityState={{ selected: on }} accessibilityLabel={`${i + 1}. ${stageLabel(s.stage, d.brief?.pipeline)}: ${label}`}
            onPress={() => onSelect(s.stage)} testID={`step-${s.stage}`}
            className={`w-[31%] gap-0.5 rounded-lg border bg-white px-2 py-2 hover:border-indigo-400 dark:bg-slate-900 md:w-[18%] lg:w-[10%] ${TONE_BOX[tone]} ${on ? 'ring-2 ring-indigo-500' : ''}`}>
            <View className="flex-row items-center justify-center gap-1"><Text className="text-[10px] text-slate-500">{i + 1}</Text><Icon size={13} color={color} /></View>
            <Text numberOfLines={1} className="text-center text-xs font-semibold text-slate-800 dark:text-slate-100">{stageLabel(s.stage, d.brief?.pipeline)}</Text>
            <Text numberOfLines={1} className="text-center text-[10px] text-slate-500">{label}{s.by === 'user' ? ' · bạn chạy' : ''}</Text>
            <EngineChip s={s} local={local} mode={mode} />
            {s.updated ? <Text numberOfLines={1} className="text-center text-[9px] text-slate-400">{timeAgo(Date.parse(s.updated) / 1000)}</Text> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

// ------------------------------------------------------------------------------------------- waiting for you
function Feedback({ ops, placeholder, label = 'Gửi góp ý · làm lại' }: { ops: JobOps; placeholder: string; label?: string }) {
  const [text, setText] = useState('');
  return (
    <View className="gap-2">
      <Input multiline numberOfLines={2} maxLength={2000} value={text} onChangeText={setText} placeholder={placeholder} testID="feedback-text" />
      <Button label={label} busy={ops.acting} testID="feedback-send" onPress={() => void ops.act({ action: 'feedback', text: text.trim() }).then(() => setText(''))} />
    </View>
  );
}

/** Job made on this machine: no runner to send feedback to — redo the step with the local model (task stage_run). */
function RedoLocal({ d, ops, stage, label, placeholder, confirmText = '' }: {
  d: JobDetail; ops: JobOps; stage: string; label: string; placeholder: string; confirmText?: string;
}) {
  const [text, setText] = useState('');
  const [auto, setAuto] = useState(false);
  const go = () => void ops.run('stage_run', taskParams({ job: d.card.id, stage, feedback: text, auto }),
    confirmText ? { title: 'Chạy tác vụ?', text: confirmText } : undefined);
  const off = useTaskOff('stage_run');
  if (off) return <CapOff reason={off} what={label} />;
  return (
    <View className="gap-2">
      <Input multiline numberOfLines={2} maxLength={2000} value={text} onChangeText={setText} placeholder={placeholder} />
      <View className="flex-row flex-wrap items-center gap-3">
        <Button icon={RotateCcw} label={label} busy={ops.running} onPress={go} testID={`redo-${stage}`} />
        <Checkbox checked={auto} onChange={setAuto}><Text className="text-xs text-slate-500">tự duyệt nếu QA đạt</Text></Checkbox>
      </View>
      {plannedEngine(d, stage) === 'claude' ? <Text testID="local-only" className="text-[11px] text-amber-600 dark:text-amber-400">{LOCAL_ONLY_NOTE}</Text> : null}
    </View>
  );
}

/** what the step waiting for you needs (pick an angle, approve, feedback) — shown inside that step */
export function ApprovalBlocks({ d, ops }: { d: JobDetail; ops: JobOps }) {
  const c = d.card;
  const local = isLocal(d);
  const stage = stageLabel(c.stage);
  if (c.view !== 'review') return null;
  if (c.stage === 'proposal' && d.proposal) {
    const rec = d.proposal.selected_concept;
    return (
      <View className="gap-3">
        <Text className="text-sm text-slate-800 dark:text-slate-100">Chọn <Text className="font-semibold">góc video</Text> để làm kịch bản:</Text>
        <View className="gap-2 md:flex-row">
          {d.proposal.concept_options.map((o) => (
            <Pressable key={o.id} accessibilityRole="button" disabled={ops.acting} onPress={() => void ops.act({ action: 'pick', angle: o.id })} testID={`pick-${o.id}`}
              className={`flex-1 gap-1 rounded-lg border p-3 hover:border-indigo-500 hover:bg-indigo-500/10 ${o.id === rec ? 'border-indigo-500/60' : 'border-slate-200 dark:border-slate-800'}`}>
              <Text className="text-xs font-semibold text-slate-800 dark:text-slate-100">{o.id} · {o.title}{o.id === rec ? ' ⭐ đề xuất' : ''}</Text>
              <Text className="text-xs text-slate-600 dark:text-slate-400">“{o.hook}”</Text>
            </Pressable>
          ))}
        </View>
        {local ? <RedoLocal d={d} ops={ops} stage="proposal" label="Viết lại 3 góc bằng model local" placeholder="Không ưng cả 3 góc? Ghi góp ý (tuỳ chọn), model local viết lại…" />
          : <Feedback ops={ops} placeholder="Không ưng cả 3 góc? Ghi góp ý, agent viết lại proposal…" />}
      </View>
    );
  }
  if (c.stage === 'assets') {
    return (
      <View className="gap-3">
        <Text className="text-sm text-slate-800 dark:text-slate-100">Xem <Text className="font-semibold">contact sheet</Text> và giọng / nhạc bên dưới rồi duyệt để render video.</Text>
        <View className="flex-row flex-wrap gap-2">
          <Button kind="ok" icon={CircleCheck} label="Duyệt → render" busy={ops.acting} testID="approve"
            onPress={() => void ops.act({ action: 'approve' }, local ? { then: 'render' } : undefined)} />
          {local ? null : <Button label="AI tạo lại nhạc" busy={ops.acting} onPress={() => void ops.act({ action: 'music', pick: 'ai' })} />}
        </View>
        <Text className="text-xs text-slate-500">Đổi giọng / làm lại ảnh: khung “Tạo / làm lại giọng · ảnh · nhạc” bên dưới (hoặc bước Cảnh → tick cảnh → Làm lại ảnh đã chọn). Đổi nhạc: Nhạc nền bên dưới.</Text>
        {local ? null
          : <Feedback ops={ops} placeholder="Làm lại ảnh: ghi số cảnh, vd s03,s07 — hoặc góp ý khác" label="Làm lại" />}
      </View>
    );
  }
  return (
    <View className="gap-3">
      <Text className="text-sm text-slate-800 dark:text-slate-100">Bước <Text className="font-semibold">{stage}</Text> đang chờ bạn duyệt.</Text>
      <Button kind="ok" icon={CircleCheck} label={`Duyệt ${stage}`} busy={ops.acting} testID="approve" onPress={() => void ops.act({ action: 'approve' })} />
      {!local ? <Feedback ops={ops} placeholder={`Góp ý cho bước ${stage}…`} />
        : c.stage && CREATIVE.includes(c.stage) ? <RedoLocal d={d} ops={ops} stage={c.stage} label={`Làm lại ${stage} bằng model local`}
          placeholder={`Không ưng? Ghi góp ý cho bước ${stage} (tuỳ chọn) — vd: hook mạnh hơn, bớt số liệu…`} />
        : c.stage === 'compose' ? <Text className="text-xs text-slate-500">Chưa ưng video: làm lại ảnh ở bước Cảnh hoặc Render lại bên dưới.</Text> : null}
    </View>
  );
}

// ------------------------------------------------------------------------------------- tools (jobs made here)
function RenderTool({ d, ops }: { d: JobDetail; ops: JobOps }) {
  const id = d.card.id;
  const ready = !!d.assets;
  return (
    <Tool title="Render video" icon={Film}>
      <View className="flex-row flex-wrap gap-2">
        <Button kind="primary" icon={Film} label={d.files?.final ? 'Render lại' : 'Render'} disabled={!ready} busy={ops.running} testID="run-render"
          hint={ready ? 'Dựng + render final.mp4, QA tự động' : 'Chưa có asset'} onPress={() => void ops.run('render', { job: id })} />
        <Button label="Xem thử 15s" disabled={!ready} busy={ops.running} onPress={() => void ops.run('render', { job: id, preview: '15' })} />
      </View>
      <Text className="text-[11px] text-slate-500">1–2 phút (Dựng + Render chạy cùng lúc). Xong thì video hiện ngay trên đây.</Text>
      <Cmd text={`./scripts/render.sh ${id} [--preview 15]`} />
    </Tool>
  );
}

function Tools({ d, ops, stage, runnerBusy }: { d: JobDetail; ops: JobOps; stage: string; runnerBusy: boolean }) {
  if (!isLocal(d)) {
    if (d.agent?.stage === stage) return <AgentWait d={d} />;
    // a runner job between steps (done / waiting for you / paused): redo a step as a UI task, like a job made here
    const free = !runnerBusy && !runnerOwns(d.card.state);
    const anim = d.brief?.pipeline === 'animation';
    // a Tool is `flex-1 basis-80` for a row of tools: alone in this (column) panel, basis-80 became a 320 px height and cut
    // the tool's button off (job 0054, 2026-12-09) — so it sits in the same row as on a job made here
    if (free && stage === 'assets') return <ToolRow><AssetsTool d={d} ops={ops} /></ToolRow>;
    if (free && CREATIVE.includes(stage)) return <ToolRow><CreativeTool d={d} ops={ops} stage={stage} /></ToolRow>;
    if (free && !anim && (stage === 'edit' || stage === 'compose')) return <ToolRow><RenderTool d={d} ops={ops} /></ToolRow>;
    if (anim && ['voices', 'compose', 'render'].includes(stage)) return null;          // their buttons are in the step (AnimSteps)
    if (d.brief?.pipeline === 'story-dub' && DUB_STEPS.includes(stage)) return null;   // their buttons are in the step (DubSteps)
    // the voice step done, the runner on a later one (chờ agent chat, job 0053): pause to change the voice
    if (stage === 'assets' && d.card.stage !== 'assets' && runnerOwns(d.card.state)) return <ToolRow><VoiceLockedTool d={d} ops={ops} runnerBusy={runnerBusy} /></ToolRow>;
    if (stage === 'assets' || CREATIVE.includes(stage)) return <Text className="text-xs text-slate-500">Runner đang làm job này — làm lại bước này được khi nó dừng ở bước chờ duyệt hoặc đã xong.</Text>;
    return <Text className="text-xs text-slate-500">Job do runner điều khiển (LINE / “Giao cho runner”): duyệt / góp ý ở bước đang chờ; các bước dài runner tự chạy.</Text>;
  }
  return (
    <ToolRow>
      {CREATIVE.includes(stage) ? <CreativeTool d={d} ops={ops} stage={stage} /> : null}
      {stage === 'intake' || stage === 'scene_plan' ? <CharacterTool d={d} /> : null}
      {stage === 'assets' ? <AssetsTool d={d} ops={ops} /> : null}
      {stage === 'edit' || stage === 'compose' ? <RenderTool d={d} ops={ops} /> : null}
    </ToolRow>
  );
}

const ToolRow = ({ children }: { children: ReactNode }) => <View testID="tool-row" className="flex-row flex-wrap gap-3">{children}</View>;

function Content({ d, ops, stage, onSelect }: { d: JobDetail; ops: JobOps; stage: string; onSelect: (s: string) => void }) {
  if (d.brief?.pipeline === 'story-dub' && DUB_STEPS.includes(stage)) return <DubStepPanel d={d} ops={ops} stage={stage} />;   // lồng tiếng truyện (ADR-0059)
  if (d.brief?.pipeline === 'music-lyric' && MUSIC_LYRIC_STEPS.includes(stage)) return <MusicLyricStepPanel d={d} stage={stage} />;   // lồng nhạc & lyric (ADR-0065)
  switch (stage) {
    case 'intake': return <BriefPanel d={d} />;
    case 'research': return <ResearchPanel d={d} />;
    case 'proposal': return <ProposalPanel d={d} />;
    case 'script': return <ScriptPanel d={d} />;
    case 'scene_plan': return (
      <ScenesPanel d={d} busy={ops.running} onRedoImages={isLocal(d) || !runnerOwns(d.card.state)
        ? (ids) => void ops.run('assets', taskParams({ job: d.card.id, only: 'images', redo: ids })) : undefined} />
    );
    case 'assets': return <View className="gap-4"><AssetProgressView d={d} /><MediaPanel d={d} video={false} ops={ops} /></View>;
    case 'edit': return d.files?.final || d.render
      ? <Text className="text-sm text-slate-600 dark:text-slate-400">Đã dựng — xem kết quả ở bước <Text accessibilityRole="link" onPress={() => onSelect('compose')} className="text-brand-600 hover:underline">Render</Text>.</Text>
      : <Text className="text-sm italic text-slate-500">Chưa dựng. Dựng và Render chạy cùng một lần bấm Render.</Text>;
    case 'compose': return d.brief?.pipeline === 'animation' ? <AnimStepPanel d={d} ops={ops} stage={stage} /> : <RenderPanel d={d} />;
    case 'render': return d.brief?.pipeline === 'music-lyric' ? <RenderPanel d={d} /> : <AnimStepPanel d={d} ops={ops} stage={stage} />;
    case 'animation_plan': case 'voices': return <AnimStepPanel d={d} ops={ops} stage={stage} />;   // cartoon job (animation.yaml)
    case 'package': return <CaptionPanel d={d} />;
    default: return null;
  }
}

export function StepPanel({ d, ops, stage, runnerBusy, mode, onSelect }: {
  d: JobDetail; ops: JobOps; stage: string; runnerBusy: boolean; mode: string; onSelect: (s: string) => void;
}) {
  const s = d.stages.find((x) => x.stage === stage) ?? { stage, status: null };
  const c = d.card;
  const [, label] = stepState(s, c.stage, runnerBusy);
  const waiting = c.view === 'review' && c.stage === stage;
  const editable = artifactOf(d, stage) !== null && !(runnerBusy && c.stage === stage) && stage in EDITABLE;
  // the step being edited by hand / whose history is open (a step change closes neither: they are tied to their stage)
  const [editing, setEditing] = useState<string | null>(null);
  const [history, setHistory] = useState<string | null>(null);
  const isEditing = editing === stage && editable;
  return (
    <View testID="step-panel" className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <View className="gap-1 border-b border-slate-200 px-4 py-3 dark:border-slate-800">
        <View className="flex-row flex-wrap items-center gap-2">
          <Text accessibilityRole="header" className="font-semibold text-slate-900 dark:text-slate-100">{d.stages.findIndex((x) => x.stage === stage) + 1}. {stageLabel(stage, d.brief?.pipeline)}</Text>
          <Text className="text-xs text-slate-500">{label}</Text>
          <EngineChip s={s} local={isLocal(d)} mode={mode} />
          {s.updated ? <Text className="text-xs text-slate-400">· {timeAgo(Date.parse(s.updated) / 1000)}</Text> : null}
          <View className="flex-1" />
          {editable && !isEditing ? <Button small icon={Pencil} label="Sửa tay" onPress={() => setEditing(stage)} testID="edit-step" /> : null}
          {s.versions ? <Button small icon={History} label={`Lịch sử (${s.versions})`} onPress={() => setHistory(stage)} testID="step-history" /> : null}
        </View>
        <Text className="text-xs text-slate-500">
          {purposeOf(stage, d.brief?.pipeline)}
          {s.feedback ? <Text className="text-slate-400"> · Ghi chú: {s.feedback}</Text> : null}
          {s.reason ? <Text className="text-red-500"> · Lý do: {s.reason}</Text> : null}
        </Text>
      </View>
      <View className="gap-4 p-4">
        {waiting ? <View className="gap-3 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3"><ApprovalBlocks d={d} ops={ops} /></View> : null}
        {isEditing ? <StepEditor key={stage} d={d} stage={stage} onClose={() => setEditing(null)} /> : <Content d={d} ops={ops} stage={stage} onSelect={onSelect} />}
        <Tools d={d} ops={ops} stage={stage} runnerBusy={runnerBusy} />
      </View>
      {history === stage ? <VersionsDialog id={c.id} stage={stage} onClose={() => setHistory(null)} /> : null}
    </View>
  );
}
