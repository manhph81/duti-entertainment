// One panel per artifact of a job (panels.js of the old UI): detail → view. A missing artifact says which step makes it.
import { useState, type ReactNode } from 'react';
import { Image, Linking, Pressable, ScrollView, Text, View } from 'react-native';

import type { JobDetail } from '@/api/types';
import { fileUrl } from '@/api/files';
import { AudioView, openFile, VideoView } from '@/components/media/Media';
import { Button, Card, Checkbox, Field } from '@/components/ui';
import { copyText } from '@/lib/clipboard';
import { duration, safeUrl, stageLabel, timeAgo } from '@/lib/format';
import { progressLine, progressRows } from '@/lib/progress';

import { MusicPickDialog } from './JobDialogs';
import type { JobOps } from './StepPanel';

const T = 'text-sm text-slate-700 dark:text-slate-300';
const SMALL = 'text-xs text-slate-500';

export function Missing({ stage }: { stage: string }) {
  return <Text className="text-sm italic text-slate-500">Chưa có — được tạo ở bước <Text className="font-semibold">{stageLabel(stage)}</Text>.</Text>;
}

// ------------------------------------------------------------------------------------ Brief · Research · Góc video
export function BriefPanel({ d }: { d: JobDetail }) {
  const b = d.brief;
  return (
    <View className="gap-3">
    {d.outline ? (                        // the sườn typed on Tạo video (ADR-0048): what every creative step follows
      <Card title="📝 Sườn kịch bản & nhân vật của bạn">
        <Text selectable className={T} testID="job-outline">{d.outline}</Text>
        <Text className={SMALL}>Các bước Brief, Research, Góc video, Kịch bản, Cảnh bám theo sườn này.</Text>
      </Card>
    ) : null}
    <Card title="Brief">
      {b ? (
        <View className="gap-2">
          <Field label="Chủ đề">{b.topic}</Field>
          <Field label="Đối tượng">{b.audience}</Field>
          <Field label="Độ dài">{b.duration_s ? `${b.duration_s}s` : ''}</Field>
          <Field label="Mục tiêu">{b.goal}</Field>
          <Field label="Giọng điệu">{b.tone}</Field>
          <Field label="Nền tảng">{(b.platforms ?? []).join(' · ')}</Field>
          {d.character ? <Field label="Nhân vật">{`👤 ${d.character.name}${d.character.description ? ` — ${d.character.description}` : ''}`}</Field> : null}
        </View>
      ) : <Missing stage="intake" />}
    </Card>
    </View>
  );
}

export function ResearchPanel({ d }: { d: JobDetail }) {
  const r = d.research;
  return (
    <Card title={`Research${r ? ` · ${(r.facts ?? []).length} fact` : ''}`}>
      {r ? (
        <View className="gap-2">
          {(r.facts ?? []).map((f) => {
            const url = safeUrl(f.source?.url);
            return (
              <Text key={f.id} className="text-xs text-slate-700 dark:text-slate-300">
                <Text className="font-mono text-slate-400">{f.id}</Text> {f.claim_vi}
                {f.caveats ? <Text className="text-slate-500"> — {f.caveats}</Text> : null}
                {url ? <Text accessibilityRole="link" onPress={() => void Linking.openURL(url)} className="text-brand-600 hover:underline"> {f.source?.citation || 'nguồn'}</Text> : null}
              </Text>
            );
          })}
          {(r.avoid ?? []).length ? <Text className={SMALL}>Tránh: {r.avoid!.map((a) => a.claim).join(' · ')}</Text> : null}
        </View>
      ) : <Missing stage="research" />}
    </Card>
  );
}

export function ProposalPanel({ d }: { d: JobDetail }) {
  const p = d.proposal;
  return (
    <Card title="Góc video (proposal)">
      {p ? (
        <View className="gap-2">
          <View className="gap-2 md:flex-row">
            {(p.concept_options ?? []).map((o) => (
              <View key={o.id} className={`flex-1 gap-1 rounded-lg border p-3 ${o.id === p.selected_concept ? 'border-brand-500 bg-brand-500/10' : 'border-slate-200 dark:border-slate-800'}`}>
                <Text className="text-xs font-semibold text-slate-800 dark:text-slate-100">{o.id} · {o.title}{o.id === p.selected_concept ? '  ✓ đã chọn' : ''}</Text>
                <Text className="text-xs text-slate-600 dark:text-slate-400">“{o.hook}”</Text>
              </View>
            ))}
          </View>
          {p.approval ? <Text className={SMALL}>Duyệt: {p.approval.status}{p.approval.notes ? ` · ${p.approval.notes}` : ''}</Text> : null}
        </View>
      ) : <Missing stage="proposal" />}
    </Card>
  );
}

// ------------------------------------------------------------------------------------------------------ Kịch bản
/** A long story (job 0061: 55 sections, 220 sentences, dozens of QA warnings) made the page so tall that the engine /
 *  model card below took a long scroll: QA issues and sections scroll inside boxes of these heights. */
export const QA_MAX_H = 160;
export const SCRIPT_MAX_H = 420;

export function ScriptPanel({ d }: { d: JobDetail }) {
  const s = d.script;
  if (!s) return <Card><Missing stage="script" /></Card>;
  const qa = d.qa_script;
  return (
    <View className="gap-4">
      {qa ? (
        <Card title={`QA kịch bản · ${qa.score}/100 (cần ≥ ${qa.min_score ?? 85}) · ${qa.passed ? '✔ đạt' : '✘ chưa đạt'}`}>
          {qa.issues.length ? (
            <ScrollView style={{ maxHeight: QA_MAX_H }} nestedScrollEnabled contentContainerClassName="gap-1" testID="script-qa-box">
              {qa.issues.map((i, n) => (
                <Text key={n} className="text-xs text-slate-700 dark:text-slate-300">
                  <Text className={`font-semibold ${i.level === 'BLOCK' ? 'text-red-500' : 'text-amber-500'}`}>{i.level}</Text> {i.message}
                </Text>
              ))}
            </ScrollView>
          ) : <Text className="text-xs text-emerald-500">Không có lỗi.</Text>}
        </Card>
      ) : null}
      <Card title={`${s.title || 'Kịch bản'} · ${duration(s.duration_s)} · ${s.sections.length} đoạn`}>
        {s.voice_direction ? <Text className={SMALL}>Giọng đọc: {s.voice_direction}</Text> : null}
        <ScrollView style={{ maxHeight: SCRIPT_MAX_H }} nestedScrollEnabled contentContainerClassName="gap-2" testID="script-box">
        {s.sections.map((x) => (
          <View key={x.id} className="gap-1 border-t border-slate-100 pt-2 dark:border-slate-800 md:flex-row md:gap-3">
            <View className="md:w-28">
              <Text className="font-mono text-xs text-slate-500">{duration(x.start_s)}–{duration(x.end_s)}</Text>
              <Text className="text-xs font-semibold text-slate-700 dark:text-slate-200">{x.id} <Text className="font-normal text-slate-500">{x.kind}{x.curiosity_beat ? ' · ⚡' : ''}</Text></Text>
            </View>
            <View className="min-w-0 flex-1 gap-1">
              <Text className="text-xs text-slate-800 dark:text-slate-200">{x.narration}</Text>
              {x.subtitle_text && x.subtitle_text !== x.narration ? <Text className={SMALL}>📝 {x.subtitle_text}</Text> : null}
              {x.on_screen_text ? <Text className="text-xs text-slate-600 dark:text-slate-400">🖼 {x.on_screen_text}</Text> : null}
            </View>
          </View>
        ))}
        </ScrollView>
      </Card>
    </View>
  );
}

// ---------------------------------------------------------------------------------------------------------- Cảnh
/** scene cards shown before "Xem tất cả" (a 12-minute story has ~111 scenes); a multiple of 2 and 3 columns */
export const SCENE_CARDS = 12;

/** Scenes with their pictures. Jobs made on this machine: tick AI-image scenes → redo those pictures (task assets). */
export function ScenesPanel({ d, onRedoImages, busy }: { d: JobDetail; onRedoImages?: (ids: string[]) => void; busy?: boolean }) {
  const [picked, setPicked] = useState<string[]>([]);
  const [all, setAll] = useState(false);
  const sp = d.scene_plan;
  if (!sp) return <Card><Missing stage="scene_plan" /></Card>;
  const sb = sp.style_bible ?? {};
  const pick = !!onRedoImages && sp.scenes.some((x) => x.visual_type === 'ai_image');
  const toggle = (id: string, on: boolean) => setPicked((p) => (on ? [...p, id] : p.filter((x) => x !== id)));
  const scenes = all ? sp.scenes : sp.scenes.slice(0, SCENE_CARDS);
  const more = sp.scenes.length > SCENE_CARDS ? (
    <Button small label={all ? 'Thu gọn' : `Xem tất cả ${sp.scenes.length} cảnh`} onPress={() => setAll(!all)} testID="scenes-all" />
  ) : null;
  return (
    <View className="gap-4">
      <Card title="Style bible">
        <Field label="Look">{sb.look}</Field>
        <Field label="Bảng màu">{sb.palette}</Field>
        {(sb.characters ?? []).map((c) => <Field key={c.name} label={`👤 ${c.name}`}>{c.description}</Field>)}
      </Card>
      {pick ? (
        <View className="flex-row flex-wrap items-center gap-3">
          <Text className={T}>Tick cảnh muốn làm lại ảnh rồi bấm</Text>
          <Button kind="primary" label={`Làm lại ảnh đã chọn${picked.length ? ` (${picked.length})` : ''}`} busy={busy} disabled={!picked.length}
            onPress={() => onRedoImages!(picked)} testID="redo-images" />
        </View>
      ) : null}
      {more ? <Text className={SMALL}>{all ? `${sp.scenes.length} cảnh` : `${SCENE_CARDS} / ${sp.scenes.length} cảnh đầu`} (truyện dài)</Text> : null}
      <View className="flex-row flex-wrap gap-3">
        {scenes.map((sc) => (
          <View key={sc.id} className="w-[47%] overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 md:w-[31%]">
            <View className="relative aspect-[9/16] bg-slate-100 dark:bg-slate-950">
              {sc.image ? <Image source={{ uri: fileUrl(d.card.id, sc.image, d.files_v) }} accessibilityLabel={sc.id} resizeMode="cover" className="absolute inset-0 h-full w-full" />
                : <View className="absolute inset-0 items-center justify-center"><Text className="text-xs text-slate-400">{sc.visual_type === 'text_card' ? 'Thẻ chữ (vẽ lúc render)' : 'Chưa có ảnh'}</Text></View>}
              <Text className="absolute left-1.5 top-1.5 rounded bg-black/60 px-1.5 py-0.5 font-mono text-[10px] text-white">{sc.id} · {duration(sc.start_s)}–{duration(sc.end_s)}</Text>
              <Text className="absolute right-1.5 top-1.5 rounded bg-black/60 px-1.5 py-0.5 text-[10px] text-white">{sc.visual_type}</Text>
              {pick && sc.visual_type === 'ai_image' ? (
                <View className="absolute bottom-1.5 right-1.5 rounded bg-black/70 px-1.5 py-1">
                  <Checkbox checked={picked.includes(sc.id)} onChange={(v) => toggle(sc.id, v)} testID={`redo-${sc.id}`}>
                    <Text className="text-[11px] text-white">làm lại</Text>
                  </Checkbox>
                </View>
              ) : null}
            </View>
            <View className="gap-1 p-2">
              <Text className="text-xs text-slate-700 dark:text-slate-300">{sc.description}</Text>
              {sc.prompt ? <Fold label="Prompt"><Text selectable className="text-[11px] text-slate-500">{sc.prompt}</Text></Fold> : null}
            </View>
          </View>
        ))}
      </View>
      {more}
    </View>
  );
}

/** <details> of the old UI */
export function Fold({ label, children, open = false }: { label: string; children: ReactNode; open?: boolean }) {
  const [shown, setShown] = useState(open);
  return (
    <View className="gap-1">
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: shown }} onPress={() => setShown(!shown)}>
        <Text className="text-[11px] text-slate-500">{shown ? '▾' : '▸'} {label}</Text>
      </Pressable>
      {shown ? children : null}
    </View>
  );
}

// ------------------------------------------------------------------------------------------- Giọng · ảnh · nhạc
export function AssetProgressView({ d }: { d: JobDetail }) {
  const p = d.asset_status?.progress;
  const rows = progressRows(p);
  if (!p || !rows.length) return null;
  return (
    <Card title="Tiến độ tạo giọng · ảnh · nhạc">
      <Text className={T}>{progressLine(p)}</Text>
      {rows.map((r) => (
        <Text key={r.key} className="text-xs text-slate-600 dark:text-slate-300">{r.icon} {r.label}{r.detail ? ` — ${r.detail}` : ''}</Text>
      ))}
    </Card>
  );
}

/** voice rows shown before "Xem tất cả" (a 12-minute story has ~111 sections) */
export const VOICE_ROWS = 12;
const SHEET_MAX_H = 640;

/** The contact sheet at its own ratio (a long story makes a tall grid, 1080×9216): scrolls inside a box, never squeezed. */
function ContactSheet({ src }: { src: string }) {
  const [ratio, setRatio] = useState(16 / 9);
  const onLoad = (e: { nativeEvent?: { source?: { width?: number; height?: number } } }) => {
    const { width = 0, height = 0 } = e.nativeEvent?.source ?? {};
    if (width > 0 && height > 0) setRatio(width / height);
  };
  return (
    <View className="gap-1">
      <ScrollView style={{ maxHeight: SHEET_MAX_H }} nestedScrollEnabled testID="contact-sheet-box">
        <Pressable accessibilityRole="link" accessibilityLabel="Mở contact sheet" onPress={() => openFile(src)}>
          <Image source={{ uri: src }} resizeMode="contain" onLoad={onLoad} style={{ width: '100%', aspectRatio: ratio }} className="rounded-lg" testID="contact-sheet" />
        </Pressable>
      </ScrollView>
      {ratio < 1 ? <Text className={SMALL}>Contact sheet dài — cuộn trong khung, hoặc bấm vào ảnh để mở cỡ thật.</Text> : null}
    </View>
  );
}

export function MediaPanel({ d, video = true, ops }: { d: JobDetail; video?: boolean; ops?: JobOps }) {
  const [pick, setPick] = useState(false);
  const [allVoice, setAllVoice] = useState(false);
  const f = d.files ?? {};
  const a = d.assets;
  const id = d.card.id;
  const sections = a?.voice?.sections ?? [];
  const shown = allVoice ? sections : sections.slice(0, VOICE_ROWS);
  return (
    <View className="gap-4">
      {video && f.final ? <Card title="Video"><VideoView src={fileUrl(id, f.final, d.files_v)} /></Card> : null}
      {f.contact_sheet ? <Card title="Contact sheet"><ContactSheet src={fileUrl(id, f.contact_sheet, d.files_v)} /></Card> : null}
      <Card title={d.music_ai ? 'Nhạc nền · AI đang tạo' : 'Nhạc nền'}>
        {f.music ? (
          <>
            <AudioView src={fileUrl(id, f.music, d.files_v)} />
            {a?.music ? <Text className={SMALL}>{a.music.source} · {duration(a.music.duration_s)}</Text> : null}
          </>
        ) : <Missing stage="assets" />}
        {d.music_pick && ops ? (
          <Button small label={d.music_pick.mode === 'switch' ? 'Dừng nhạc AI → chọn bài thư viện' : f.music ? 'Đổi nhạc' : 'Chọn nhạc'}
            onPress={() => setPick(true)} testID="music-pick-open" />
        ) : null}
        {pick && ops && d.music_pick ? <MusicPickDialog d={d} ops={ops} onClose={() => setPick(false)} /> : null}
      </Card>
      {a?.voice ? (
        <Card title={`Giọng đọc · ${a.voice.provider} · ${a.voice.voice}${sections.length > VOICE_ROWS ? ` · ${sections.length} đoạn` : ''}`}>
          {shown.map((v) => (
            <View key={v.section_id} className="gap-1 md:flex-row md:items-center md:gap-3">
              <Text className="w-20 font-mono text-xs text-slate-500">{v.section_id}</Text>
              <View className="flex-1"><AudioView src={fileUrl(id, v.file, d.files_v)} /></View>
              <Text className="text-xs text-slate-500" accessibilityHint="thực tế / ước tính">{v.duration_s}s / {v.estimated_s}s</Text>
            </View>
          ))}
          {sections.length > VOICE_ROWS ? (
            <Button small label={allVoice ? 'Thu gọn' : `Xem tất cả ${sections.length} đoạn`} onPress={() => setAllVoice(!allVoice)} testID="voice-all" />
          ) : null}
        </Card>
      ) : null}
      {a && !a.complete ? <Card title="Còn thiếu"><Text className="text-xs text-amber-500">{(a.missing ?? []).join(', ')}</Text></Card> : null}
    </View>
  );
}

// ------------------------------------------------------------------------------------------- Render · Caption · Log
const mark = (c: { pass: boolean; warn?: boolean }) => (c.warn ? ['⚠', 'text-amber-500'] : c.pass ? ['✔', 'text-emerald-500'] : ['✘', 'text-red-500']);

export function RenderPanel({ d }: { d: JobDetail }) {
  const f = d.files ?? {};
  const rr = d.render;
  if (!f.final && !rr) return <Card><Missing stage="compose" /></Card>;
  return (
    <View className="gap-4">
      {f.final ? <Card title="Video"><VideoView src={fileUrl(d.card.id, f.final, d.files_v)} testID="job-video" /></Card> : null}
      {rr ? (
        <Card title={`QA render · ${rr.passed ? 'đạt' : 'chưa đạt'}`}>
          <View className="gap-1.5 md:flex-row md:flex-wrap">
            {rr.checks.map((c) => {
              const [m, tone] = mark(c);
              return <Text key={c.name} className="text-xs text-slate-700 dark:text-slate-300 md:w-[48%]"><Text className={tone}>{m}</Text> {c.name}: <Text className="text-slate-500">{c.value}</Text></Text>;
            })}
          </View>
        </Card>
      ) : null}
    </View>
  );
}

export function CaptionPanel({ d }: { d: JobDetail }) {
  if (!d.captions) return <Card><Missing stage="package" /></Card>;
  const qa = d.qa_captions;
  const text = d.captions;
  return (
    <Card title="Caption" right={<Button small label="Sao chép" onPress={() => void copyText(text, 'Đã sao chép caption.')} />}>
      {qa ? (
        <View className={`gap-1 rounded-lg border p-2.5 ${qa.passed ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-red-500/30 bg-red-500/5'}`}>
          <Text className={`text-xs font-semibold ${qa.passed ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600 dark:text-red-400'}`}>
            QA caption: {qa.passed ? 'đạt' : `chưa đạt (${qa.issues.length} lỗi)`}{qa.warnings?.length ? ` · ${qa.warnings.length} lưu ý` : ''}
          </Text>
          {qa.issues.map((i) => <Text key={i} className="text-xs text-red-600 dark:text-red-400">✘ {i}</Text>)}
          {(qa.warnings ?? []).map((w) => <Text key={w} className="text-xs text-amber-600 dark:text-amber-400">⚠ {w}</Text>)}
        </View>
      ) : null}
      <Text selectable testID="captions" className="text-sm leading-relaxed text-slate-800 dark:text-slate-200">{text}</Text>
    </Card>
  );
}

/** Nhật ký: LINE summaries of each step + the runner's events of the job */
export function LogPanel({ d }: { d: JobDetail }) {
  const sums = Object.entries(d.summaries ?? {}).filter(([k]) => !k.startsWith('local_'));
  return (
    <View className="gap-4">
      {sums.length ? (
        <Card title="Tóm tắt từng bước">
          {sums.map(([k, v]) => (
            <View key={k}><Text className="text-xs font-semibold text-slate-500">{stageLabel(k)}</Text><Text className="text-xs text-slate-700 dark:text-slate-300">{v}</Text></View>
          ))}
        </Card>
      ) : null}
      <Card title={`Sự kiện runner${d.events.length ? ` · ${d.events.length}` : ''}`}>
        {d.events.length ? d.events.map((e) => (
          <Text key={e.id} className="font-mono text-[11px] text-slate-700 dark:text-slate-300">
            <Text className="text-slate-400">{new Date(e.ts * 1000).toLocaleString('vi-VN')}</Text> <Text className="font-semibold">{e.kind}</Text> {e.detail ?? ''}
          </Text>
        )) : <Text className={SMALL}>Job làm ngoài runner (stage.sh / chat) — không có sự kiện. Log model: projects/{d.card.id}/line/local_*.log</Text>}
      </Card>
      {d.store ? <Text className="text-[11px] text-slate-500">Runner: {d.store.state}{d.store.reason ? ` · ${d.store.reason}` : ''} · cập nhật {timeAgo(d.store.updated)}</Text> : null}
    </View>
  );
}

/** The runner handed a creative step to the agent chat: the prompt to paste there. */
export function AgentWait({ d }: { d: JobDetail }) {
  const a = d.agent;
  if (!a) return null;
  return (
    <View testID="agent-wait" className="gap-2 rounded-xl border border-amber-500/30 bg-amber-500/5 p-4">
      <View className="flex-row flex-wrap items-center justify-between gap-2">
        <Text className="text-sm font-semibold text-amber-700 dark:text-amber-300">💬 Chờ agent chat làm bước {stageLabel(a.stage)}</Text>
        <Button small label="Chép prompt" onPress={() => void copyText(a.prompt, 'Đã chép prompt — dán vào agent chat.')} />
      </View>
      <Text selectable className="rounded-lg bg-white/70 p-3 font-mono text-xs text-slate-700 dark:bg-slate-950 dark:text-slate-300">{a.prompt}</Text>
      <Text className={SMALL}>Dán vào agent chat (Claude Code / Codex mở thư mục dự án). Agent ghi checkpoint xong là gateway tự chạy tiếp
        (vài giây) — tới bước sáng tạo kế tiếp lại chờ agent; asset / render runner tự làm.</Text>
    </View>
  );
}
