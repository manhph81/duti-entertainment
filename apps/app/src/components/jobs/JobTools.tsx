// Tools on one job made on this machine (JobTools.js, AssetStatus.js, JobEngine.js of the old UI): redo a creative step
// with the local model (optionally another model for this run), make voice · pictures · music with the job's voice and
// the pictures ticked, the job's character, and the job's own engine & model (engine_plan.json).
import { CircleUserRound, Mic, Image as ImageIcon, Music, Pause, Play, Save, Sparkles, WandSparkles } from 'lucide-react-native';
import { useState, type ReactNode } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { useRouter } from 'expo-router';

import type { JobDetail } from '@/api/types';
import { VramButton } from '@/components/library/VramButton';
import { Button, CapOff, Card, Checkbox, EnginePicker, FallbackPicker, Input, ModelPicker, Select, TextLink, type EngineValue } from '@/components/ui';
import {
  assetNow, assetPlan, imageChoices, imageMinutes, imageParams, perImage, sceneState, targetVoice, voiceConfirm, voiceSource, type ItemState,
} from '@/lib/assets';
import { stageLabel } from '@/lib/format';
import { LOCAL_ONLY_NOTE, plannedEngine, redoConfirm, taskParams } from '@/lib/job';
import { cleanFallbacks, suggestFallbacks, usesFallbacks } from '@/lib/series';
import { effectiveLine } from '@/lib/system';
import { useSetCharacter, useSetJobEngine } from '@/queries/jobs';
import { useCharacters, useEngines } from '@/queries/library';
import { useTaskOff } from '@/queries/system';
import { toast } from '@/stores/feedback';

import type { JobOps } from './StepPanel';

export function Tool({ title, icon: Icon, children }: { title: string; icon: typeof Play; children: ReactNode }) {
  return <View className="min-w-0 flex-1 basis-80"><Card title={title} icon={Icon}>{children}</Card></View>;
}

export const Cmd = ({ text }: { text: string }) =>
  <Text selectable className="rounded bg-slate-100 px-2 py-1 font-mono text-[11px] text-slate-500 dark:bg-slate-950">{text}</Text>;

// ------------------------------------------------------------------------------- one creative step, local model
export function CreativeTool({ d, ops, stage }: { d: JobDetail; ops: JobOps; stage: string }) {
  const engines = useEngines();
  const [text, setText] = useState('');
  const [auto, setAuto] = useState(false);
  const [model, setModel] = useState('');
  const done = d.stages.find((s) => s.stage === stage)?.status === 'completed';
  const id = d.card.id;
  const cat = engines.data;
  const inherit = d.engine_plan?.model || cat?.default?.creative?.model || cat?.default?.local_model || '';
  const ask = redoConfirm(d, stage);
  const go = () => void ops.run('stage_run', taskParams({ job: id, stage, feedback: text, auto, model }), ask ? { title: 'Chạy tác vụ?', text: ask } : undefined);
  const off = useTaskOff('stage_run');                       // a step with a model of this machine (ai.local)
  if (off) return <Tool title={`Làm ${stageLabel(stage)} bằng model`} icon={Sparkles}><CapOff reason={off} /></Tool>;
  return (
    <Tool title={done ? `Làm lại ${stageLabel(stage)} bằng model local / API` : `Làm ${stageLabel(stage)} bằng model local / API`} icon={Sparkles}>
      <Input multiline numberOfLines={2} maxLength={2000} value={text} onChangeText={setText} placeholder="Góp ý cho model (tuỳ chọn) — vd: hook mạnh hơn, bớt số liệu" />
      {cat ? (
        <View className="gap-1">
          <Text className="text-xs text-slate-500">Model cho lần chạy này</Text>
          <ModelPicker cat={cat} value={model} onChange={setModel} stage={stage} testID={`once-${stage}`}
            blank={`Model của job${inherit ? ` (${inherit.split(':').pop()})` : ''}`} />
        </View>
      ) : null}
      <View className="flex-row flex-wrap items-center gap-3">
        <Button icon={Play} label={done ? 'Làm lại' : 'Chạy'} busy={ops.running} onPress={go} testID={`redo-${stage}`} />
        <Checkbox checked={auto} onChange={setAuto}><Text className="text-xs text-slate-500">tự duyệt nếu QA đạt</Text></Checkbox>
      </View>
      {plannedEngine(d, stage) === 'claude' ? <Text testID="local-only" className="text-[11px] text-amber-600 dark:text-amber-400">{LOCAL_ONLY_NOTE}</Text> : null}
      <Text className="text-[11px] text-slate-500">Model Ollama cần Ollama chạy; model API cần gateway local-ai-agent (:8888). Vài phút; xem tiến độ trong khung log.</Text>
      <Cmd text={`./scripts/stage.sh run ${id} ${stage} [--feedback "…"] [--auto] [--model qwen3:8b|api:<account>:<model>]`} />
    </Tool>
  );
}

// ------------------------------------------------------------------------------- giọng · ảnh · nhạc
const ONLY = [
  { value: '', label: 'Phần: tất cả' }, { value: 'tts', label: 'Chỉ giọng đọc' }, { value: 'images', label: 'Chỉ ảnh' }, { value: 'music', label: 'Chỉ nhạc' },
];
const MUSIC = [
  { value: '', label: 'Nhạc: theo config (music.default_source)' }, { value: 'ai', label: 'Nhạc: AI tạo (ACE-Step)' }, { value: 'skip', label: 'Nhạc: bỏ qua' },
];
const CHIP: Record<Exclude<ItemState, ''>, [string, string]> = {
  ok: ['✓ khớp', 'bg-emerald-600/80 text-white'], stale: ['↻ sẽ làm lại', 'bg-amber-500 text-slate-900'], missing: ['chưa có', 'bg-slate-500/80 text-white'],
};
const NOW_ICON = { voice: Mic, images: ImageIcon, music: Music };

function AssetNowView({ d }: { d: JobDetail }) {
  const st = d.asset_status;
  if (!st || st.error) return <Text className="text-xs text-slate-500">Không đọc được trạng thái asset{st?.error ? `: ${st.error}` : ''}.</Text>;
  return (
    <View testID="asset-now" className="gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/50">
      <Text className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Hiện tại</Text>
      {assetNow(st).map((r) => {
        const Icon = NOW_ICON[r.key as keyof typeof NOW_ICON];
        return (
          <View key={r.key} className="flex-row items-start gap-2">
            <Icon size={15} color={r.ok === null ? '#94a3b8' : r.ok ? '#10b981' : '#f59e0b'} />
            <View className="min-w-0 flex-1">
              <Text className="text-sm text-slate-800 dark:text-slate-100"><Text className="font-semibold">{r.title}</Text> · {r.main}</Text>
              {r.sub ? <Text className="text-[11px] text-slate-500">{r.sub}</Text> : null}
            </View>
          </View>
        );
      })}
      {st.contact_sheet ? null : <Text className="text-[11px] text-slate-500">Chưa có contact sheet (làm khi đủ giọng + ảnh + nhạc).</Text>}
    </View>
  );
}

function ImagePick({ d, ticked, onChange }: { d: JobDetail; ticked: string[]; onChange: (ids: string[]) => void }) {
  const st = d.asset_status;
  const { ai, todo } = imageChoices(st, d.scene_plan?.scenes);
  if (!st?.images?.total) return null;
  const set = new Set(ticked);
  return (
    <View testID="image-pick" className="gap-2 rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
      <View className="flex-row flex-wrap items-center gap-2">
        <Text className="text-xs font-semibold text-slate-700 dark:text-slate-200">Ảnh sẽ vẽ lần này</Text>
        <Text className="text-xs text-slate-500">{ticked.length}/{ai.length} ảnh · ~{imageMinutes(ticked.length, st)} phút</Text>
        <View className="flex-1" />
        <Button small label="Cảnh thiếu / đổi prompt" onPress={() => onChange(todo)} />
        <Button small label="Bỏ hết" onPress={() => onChange([])} />
        <Button small label="Tất cả" onPress={() => onChange(ai.map((x) => x.id))} />
      </View>
      {/* a scroll box: a View capped by max-h-64 let 40 rows (long story, job 0054) spill over the run button below */}
      <ScrollView style={{ maxHeight: 256 }} nestedScrollEnabled contentContainerClassName="gap-0.5" testID="image-pick-list">
        {ai.map((x) => {
          const s = sceneState(st, x.id);
          const [t, c] = s ? CHIP[s] : ['', ''];
          return (
            <Pressable key={x.id} accessibilityRole="checkbox" accessibilityState={{ checked: set.has(x.id) }} accessibilityLabel={`Cảnh ${x.id}`}
              onPress={() => onChange(set.has(x.id) ? ticked.filter((y) => y !== x.id) : [...ticked, x.id])}
              className="flex-row items-center gap-2 rounded px-1.5 py-1 hover:bg-slate-100 dark:hover:bg-slate-800/60">
              <Text className="w-4 text-center text-sm text-indigo-600">{set.has(x.id) ? '☑' : '☐'}</Text>
              <Text className="w-8 font-mono text-[11px] text-slate-500">{x.id}</Text>
              {t ? <Text className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${c}`}>{t}</Text> : null}
              <Text numberOfLines={1} className="min-w-0 flex-1 text-[11px] text-slate-600 dark:text-slate-400">{x.description || x.prompt}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
      <Text className="text-[10px] text-slate-500">Tick cảnh đã khớp (✓) = vẽ lại cảnh đó. Ảnh không tick vẫn giữ “chưa có” — bấm lần sau.</Text>
    </View>
  );
}

export function AssetsTool({ d, ops }: { d: JobDetail; ops: JobOps }) {
  const router = useRouter();
  const st = d.asset_status;
  const [only, setOnly] = useState('');
  const [music, setMusic] = useState('');
  const [force, setForce] = useState(false);
  const [voice, setVoice] = useState('');
  const [ticks, setTicks] = useState<string[] | null>(null);      // null = the default (missing / stale scenes)
  const off = useTaskOff('assets');                          // voice / images / music: the media models (or a connected worker)
  const id = d.card.id;
  const withMusic = only === '' || only === 'music';
  const withVoice = only === '' || only === 'tts';
  const withImages = (only === '' || only === 'images') && !!st?.images?.total;
  const ticked = ticks ?? imageChoices(st, d.scene_plan?.scenes).todo;
  const img = imageParams(st, ticked);
  const released = !!d.release?.current && !d.release?.draft;
  const v = st?.voice;
  const back = v ? v.character_voice || v.config_voice : '';
  const voiceOpts = [
    ...(v ? [{ value: '', label: `Giọng: giữ ${v.voice} (${voiceSource(v)})` }] : []),
    ...(d.voice_options ?? []).filter((o) => o.id !== v?.voice).map((o) => ({ value: o.id, label: o.label })),
    ...(v && v.source === 'job' && back && back !== v.voice ? [{ value: '@default', label: `↩ Về ${v.character_voice ? `giọng nhân vật ${v.character}` : 'giọng mặc định'}: ${back}` }] : []),
  ];
  const plan = assetPlan(st, { only, force, music: withMusic ? music : '', voice: withVoice ? voice : '', released, pick: withImages ? img.pick : null });
  const go = () => {
    const ask = withVoice && v ? voiceConfirm(v, voice, released) : '';
    void ops.run('assets', taskParams({
      job: id, only, force, music: withMusic ? music : '', voice: withVoice ? voice : '',
      ...(withImages ? { scenes: img.scenes, redo: img.redo, no_images: img.no_images } : {}),
    }), ask ? { title: `Đổi giọng → ${v ? targetVoice(v, voice) : voice}?`, text: ask } : undefined);
  };
  if (off) return <Tool title="Tạo / làm lại giọng · ảnh · nhạc" icon={WandSparkles}><AssetNowView d={d} /><CapOff reason={off} /></Tool>;
  return (
    <Tool title="Tạo / làm lại giọng · ảnh · nhạc" icon={WandSparkles}>
      <AssetNowView d={d} />
      <View className="flex-row flex-wrap gap-2">
        <Select value={only} options={ONLY} onChange={setOnly} testID="assets-only" label="Phần cần làm" />
        {withMusic ? <Select value={music} options={MUSIC} onChange={setMusic} label="Nhạc nền" /> : null}
      </View>
      <Checkbox checked={force} onChange={setForce}><Text className="text-xs text-slate-500">làm lại cả phần đã có</Text></Checkbox>
      {withVoice && v ? (
        <View className="flex-row flex-wrap items-center gap-2">
          <View className="min-w-64 flex-1"><Select value={voice} options={voiceOpts} onChange={setVoice} label="Giọng đọc của job này" testID="assets-voice" /></View>
          <TextLink small label={(d.voice_options ?? []).length ? 'Nghe thử ở Kho giọng' : 'Chưa có danh sách giọng — mở Kho giọng'} onPress={() => router.push('/voices' as never)} />
        </View>
      ) : null}
      {withImages ? <ImagePick d={d} ticked={ticked} onChange={setTicks} /> : null}
      {plan ? <Text testID="asset-plan" className="text-xs font-medium text-indigo-600 dark:text-indigo-300">{plan}</Text> : null}
      <View className="flex-row flex-wrap items-center gap-2">
        <Button kind="primary" icon={WandSparkles} label={d.assets ? 'Tạo phần còn thiếu' : 'Tạo giọng · ảnh · nhạc'} busy={ops.running} testID="run-assets" onPress={go} />
        <VramButton small />
      </View>
      <Text className="text-[11px] text-slate-500">
        Ảnh AI {perImage(st)} trên máy này: chọn ảnh vẽ lần này ở danh sách trên (mặc định: cảnh chưa có / đổi prompt), phần còn lại bấm lần sau.
        Đổi nhạc có sẵn: trang Thư viện nhạc. Đổi giọng: ô “Giọng” (chỉ job này) · giọng mặc định của nhân vật: trang Nhân vật.
      </Text>
      <Cmd text={`./scripts/assets.sh ${id} [--only tts|images|music] [--scenes s03,s04] [--redo s01] [--skip images] [--voice "<giọng>"|@default] [--music ai|--skip music] [--force]`} />
    </Tool>
  );
}

/**
 * Đổi giọng on the Giọng · ảnh · nhạc step of a job the runner holds (running / queued / chờ agent chat): the step can't be
 * redone then (the API refuses: not_busy), so this says which voice reads the job and pauses it — once paused, the full
 * tool above (Phần: chỉ giọng + "Giọng đọc của job này") shows. "Chạy tiếp" later renders with the new voice.
 */
export function VoiceLockedTool({ d, ops, runnerBusy }: { d: JobDetail; ops: JobOps; runnerBusy: boolean }) {
  const router = useRouter();
  const v = d.asset_status?.voice;
  const waitsAgent = d.card.state === 'waiting_agent';
  return (
    <Tool title="Đổi giọng" icon={Mic}>
      {v ? (
        <Text testID="voice-locked-now" className="text-sm text-slate-700 dark:text-slate-300">
          Đang đọc bằng <Text className="font-semibold">{v.voice}</Text> ({v.provider} · {voiceSource(v)})
        </Text>
      ) : null}
      <Text className="text-xs text-slate-500">
        {runnerBusy ? 'Runner đang chạy job này' : waitsAgent ? 'Job đang chờ agent chat làm bước sau' : 'Job đang trong hàng đợi của runner'}
        {' '}— chưa đổi giọng được. Tạm dừng job: ô chọn giọng hiện ở đây (Phần cần làm: chỉ giọng), làm lại giọng rồi bấm Chạy tiếp để dựng lại video.
      </Text>
      <View className="flex-row flex-wrap items-center gap-2">
        <Button icon={Pause} label="Tạm dừng để đổi giọng" busy={ops.acting} testID="voice-pause" onPress={() => void ops.act({ action: 'pause' })} />
        <TextLink small label="Nghe thử ở Kho giọng" onPress={() => router.push('/voices' as never)} />
      </View>
    </Tool>
  );
}

// ------------------------------------------------------------------------------- nhân vật
export function CharacterTool({ d }: { d: JobDetail }) {
  const chars = useCharacters();
  const set = useSetCharacter(d.card.id);
  const current = d.character?.preset ? d.character.preset.split('/').pop() ?? '' : '';
  const options = [{ value: '', label: '— Không dùng —' }, ...(chars.data ?? []).map((c) => ({ value: c.id, label: `${c.name || c.id}${c.lora ? ' · có LoRA' : ''}` }))];
  const change = (preset: string) => set.mutate(preset || null, {
    onSuccess: (r) => toast(r.character ? `👤 Job #${d.card.id} dùng nhân vật ${r.character.name}.` : `Job #${d.card.id} không dùng nhân vật cố định.`, { type: 'success' }),
    onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
  });
  return (
    <Tool title="Nhân vật" icon={CircleUserRound}>
      <View className="flex-row flex-wrap items-center gap-2">
        <View className="min-w-56"><Select value={current} options={options} onChange={change} disabled={!chars.data?.length || set.isPending} label="Nhân vật" testID="job-character" /></View>
        {d.character ? <Text className="text-xs text-slate-500">đang dùng: <Text className="font-semibold">{d.character.name}</Text></Text> : null}
      </View>
      <Text className="text-[11px] text-slate-500">Đổi trước bước Cảnh; đã có cảnh thì làm lại Cảnh rồi ảnh.</Text>
    </Tool>
  );
}

// ------------------------------------------------------------------------------- engine & model của job
export function JobEngineCard({ d, ops }: { d: JobDetail; ops: JobOps }) {
  const engines = useEngines();
  const cat = engines.data;
  return (
    <Card title="⚙ Engine & model của job" testID="job-engine">
      {cat ? <JobEngineForm key={JSON.stringify(d.engine_plan ?? {})} d={d} ops={ops} cat={cat} /> : <Text className="text-xs text-slate-500">Đang tải danh sách model…</Text>}
    </Card>
  );
}

function JobEngineForm({ d, ops, cat }: { d: JobDetail; ops: JobOps; cat: NonNullable<ReturnType<typeof useEngines>['data']> }) {
  const plan = d.engine_plan ?? {};
  const cfgFb = cat.default?.creative?.fallback_models ?? [];
  const [value, setValue] = useState<EngineValue>({ engine: plan.engine ?? '', model: plan.model ?? '', claude_model: plan.claude_model ?? '' });
  const [fb, setFb] = useState<string[]>(() => ((plan.fallback_models ?? []).length ? plan.fallback_models! : cfgFb.length ? []
    : suggestFallbacks(cat, plan.model || cat.default?.creative?.model)));
  const save = useSetJobEngine(d.card.id);
  const c = d.card;
  const stopped = ['paused', 'failed'].includes(c.view);
  const reason = c.reason ?? '';
  const quota = ['model_quota', 'quota', 'model_auth'].includes(reason) || /quota/i.test(reason);
  const pending = d.stages.filter((s) => s.planned && s.status !== 'completed');
  const submit = async (resume: boolean) => {
    try {
      await save.mutateAsync({ ...value, engine: value.engine || null, model: value.model || null, claude_model: value.claude_model || null,
        fallback_models: cleanFallbacks(fb) });
      toast(`Đã lưu engine & model cho job #${c.id}.`, { type: 'success' });
      if (resume) await ops.act({ action: 'resume' });                // paused (hết quota…) / failed: “Lưu & chạy tiếp” in one click
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    }
  };
  return (
    <View className="gap-2">
      {stopped && quota ? (
        <Text className="text-xs text-amber-600 dark:text-amber-400">Job dừng vì model hết quota / bị từ chối — chọn model khác (hoặc thêm model dự phòng) rồi bấm <Text className="font-semibold">Lưu & chạy tiếp</Text>.</Text>
      ) : null}
      <EnginePicker cat={cat} value={value} onChange={setValue} testID="job-engine-picker"
        inherit={{ engine: cat.default?.engine, model: cat.default?.creative?.model || cat.default?.local_model }} />
      {usesFallbacks(value.engine, cat.default?.engine) ? (
        <View className="gap-1">
          <Text className="text-xs font-medium text-slate-700 dark:text-slate-300">Model dự phòng</Text>
          <Text className="text-[11px] text-slate-500">Model chính lỗi 503 / quá tải / hết quota → tự chuyển (chỉ Local-AI).</Text>
          <FallbackPicker cat={cat} value={fb} onChange={setFb} inherit={cfgFb} testID="job-fallback" />
        </View>
      ) : null}
      <View className="flex-row flex-wrap items-center gap-3">
        {stopped ? <Button kind="primary" icon={Play} label="Lưu & chạy tiếp" busy={save.isPending || ops.acting} onPress={() => void submit(true)} /> : null}
        <Button icon={Save} label="Lưu cho job" busy={save.isPending} onPress={() => void submit(false)} testID="job-engine-save" />
        {plan.stages ? <Text className="text-[11px] text-slate-500">Job có đặt riêng {Object.keys(plan.stages).length} bước (qua API).</Text> : null}
      </View>
      {pending.length ? pending.map((s) => (
        <Text key={s.stage} className="text-[11px] text-slate-500">
          {stageLabel(s.stage)}: {typeof s.planned === 'object' && s.planned ? effectiveLine(s.planned).replace(/^→ /, '') : String(s.planned)}
        </Text>
      )) : <Text className="text-[11px] text-slate-500">Các bước sáng tạo đã xong; đổi ở đây áp dụng khi làm lại một bước.</Text>}
    </View>
  );
}
