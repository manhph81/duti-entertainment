// Steps of a "Lồng tiếng truyện" job (pipeline story-dub, ADR-0059) in the job's step panel:
//   Nguồn video = the sound without the voice + what was taken out (listen before approving) · Tách lại bằng model… (task dub_source)
//   Khúc đọc    = every line: the story's words on screen, the words read (editable → PUT /api/jobs/{id}/steps/lines)
//   Giọng đọc   = each line's voice · Chạy lại (task dub_voices; "đọc lại tất cả" = force)
//   Khớp chữ    = done by the runner after the voices (Whisper)
//   Render video = final.mp4 + QA · Render lại (task dub_render) · Nhạc nền (ADR-0061: PUT /api/jobs/{id}/dub/music)
import { AudioLines, Film, Mic, Music, RotateCcw, Save } from 'lucide-react-native';
import { useState } from 'react';
import { Linking, Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import type { DubSource, JobDetail, ScriptSection } from '@/api/types';
import { AudioView, VideoView } from '@/components/media/Media';
import { SkeletonCard } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, CapOff, Card, Input, Select } from '@/components/ui';
import { modelOptions, separatorsOf } from '@/lib/beat';
import { changedLines, type DubMusicKind, LICENCE_SHORT, lineRows, MUSIC_DB, musicText, toMusicBody, withNarrations } from '@/lib/dub';
import { duration, safeUrl } from '@/lib/format';
import { runnerOwns } from '@/lib/job';
import { useDubLines, useDubSource, useSetDubMusic } from '@/queries/dub';
import { useSaveStep } from '@/queries/jobs';
import { useTaskOff } from '@/queries/system';
import { confirm, toast } from '@/stores/feedback';

import { MusicFields } from '@/components/dub/DubForm';

import { RenderPanel } from './JobPanels';
import type { JobOps } from './StepPanel';

/** the steps of story-dub.yaml drawn here (package = the usual caption panel) */
export const DUB_STEPS = ['source', 'lines', 'voices', 'align', 'render'];
/** lines shown before "Xem tất cả" (a 9-minute story has ~150) */
export const LINES_SHOWN = 30;
const SMALL = 'text-xs text-slate-500';

const busyOf = (d: JobDetail) => runnerOwns(d.card.state) || (d.tasks ?? []).length > 0;
const updatedOf = (d: JobDetail, stage: string) => d.stages.find((s) => s.stage === stage)?.updated ?? null;

function SourceInfo({ id, src }: { id: string; src: DubSource }) {
  const v = src.made_at;
  const url = safeUrl(src.url);
  return (
    <View className="gap-3" testID="dub-source">
      <Text className={SMALL}>
        {src.title}{url ? <Text className="underline" onPress={() => void Linking.openURL(url)}> · YouTube</Text> : null}
        {' · '}video {duration(src.video.duration_s)}{src.video.width && src.video.height ? ` · ${src.video.width}×${src.video.height}` : ''}
        {' · '}{src.separator ? `tách bằng ${src.separator.label || src.separator.key}` : 'nhạc nền: nhạc thư viện (không tách lời)'}
        {src.licence ? ` · nguồn: ${LICENCE_SHORT[src.licence] ?? src.licence}` : ''}
      </Text>
      {src.bed ? (
        <View className="gap-3 md:flex-row">
          <View className="min-w-0 gap-0.5 md:flex-1">
            <Text className="text-[11px] text-slate-500">Tiếng đã tách (nhạc + tiếng động, không lời)</Text>
            <AudioView src={fileUrl(id, src.bed.file, v)} testID="dub-bed" />
          </View>
          <View className="min-w-0 gap-0.5 md:flex-1">
            <Text className="text-[11px] text-slate-500">Phần đã bỏ (lời gốc…)</Text>
            <AudioView src={fileUrl(id, src.removed || 'assets/source/removed.mp3', v)} testID="dub-removed" />
          </View>
        </View>
      ) : null}
      <View className="md:w-96">
        <Text className="text-[11px] text-slate-500">Video gốc</Text>
        <VideoView src={fileUrl(id, src.video.file, v)} landscape testID="dub-video" />
      </View>
      {src.bed ? <Text className="text-[11px] text-slate-500">Nghe vài đoạn của “Phần đã bỏ”: chỉ nên là lời nói / hát. Nghe “Tiếng đã tách”: không còn lời, nhạc và tiếng động còn đủ.</Text>
        : <Text className="text-[11px] text-slate-500">Xem video: tiếng gốc không dùng, nhạc nền là bài thư viện (đổi ở bước Render video).</Text>}
    </View>
  );
}

function SourceStep({ d, ops }: { d: JobDetail; ops: JobOps }) {
  const id = d.card.id;
  const q = useDubSource(id, updatedOf(d, 'source'));
  const off = useTaskOff('dub_source');
  const seps = separatorsOf(null);
  const [model, setModel] = useState(seps[1]?.key ?? seps[0]!.key);
  const busy = busyOf(d);
  const src = q.data;
  const library = d.brief?.dub?.music === 'library';
  return (
    <View className="gap-3">
      {q.isPending ? <SkeletonCard /> : q.error ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : src ? <SourceInfo id={id} src={src} />
        : <EmptyState title="Chưa có nguồn video" hint="Runner tải video + tách lời ở bước này (hoặc bấm nút bên dưới)." />}
      <CapOff reason={off} what="Tải video / tách lời" />
      {off || library ? null : (
        <Card title={src ? 'Còn lời? Tách lại bằng model khác' : 'Tải video + tách lời'} icon={AudioLines} testID="dub-source-tool">
          <View className="gap-2 md:flex-row md:items-end">
            <View className="min-w-56 md:flex-1">
              <Select label="Model tách lời" value={model} options={modelOptions(seps)} onChange={setModel} testID="dub-source-model" />
            </View>
            <Button kind={src ? 'ghost' : 'primary'} icon={RotateCcw} label={src ? 'Tách lại bằng model này' : 'Tải + tách'} disabled={busy}
              busy={ops.running} testID="dub-run-source"
              onPress={() => void ops.run('dub_source', { job: id, model }, src ? {
                title: 'Tách lại lời?', text: `Tách lời video bằng ${seps.find((s) => s.key === model)?.label ?? model} (vài phút trên GPU). Bản tách cũ của bài ở Tách beat vẫn giữ; bước Khúc đọc trở đi về “chưa làm” nếu đã làm.`,
              } : undefined)} />
          </View>
          {busy ? <Text className="text-xs text-amber-600 dark:text-amber-400">⏳ Runner / tác vụ đang làm job này — chạy được khi xong.</Text> : null}
        </Card>
      )}
    </View>
  );
}

function LinesTable({ d, sections }: { d: JobDetail; sections: ScriptSection[] }) {
  const id = d.card.id;
  const lines = useDubLines(id, updatedOf(d, 'lines'));
  const save = useSaveStep(id);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [all, setAll] = useState(false);
  const rows = lineRows(sections, lines.data);
  const shown = all ? rows : rows.slice(0, LINES_SHOWN);
  const { changed, empty } = changedLines(sections, edits);
  const busy = busyOf(d);
  const submit = async () => {
    if (empty.length) { toast(`Chữ đọc không được để trống: ${empty.join(', ')}.`, { type: 'warn' }); return; }
    if (!d.script || !changed.length) return;
    if (!(await confirm({ title: `Lưu chữ đọc (${changed.length} khúc)?`, confirmLabel: 'Lưu',
      text: 'Chỉ đổi chữ giọng AI đọc, phụ đề vẫn là chữ của truyện. Các bước sau (Giọng đọc, Khớp chữ, Render video) về “chưa làm” — bản cũ giữ trong Lịch sử.' }))) return;
    save.mutate({ stage: 'lines', data: withNarrations(d.script, edits) as unknown as Record<string, unknown> }, {
      onSuccess: () => { toast(`Đã lưu chữ đọc của ${changed.length} khúc.`, { type: 'success' }); setEdits({}); },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  return (
    <View className="gap-3" testID="dub-lines">
      <Text className={SMALL}>
        {rows.length} khúc đọc · {duration(d.script?.duration_s)}
        {' · '}cột “Chữ đọc” là chữ giọng AI đọc (số viết bằng chữ, tên riêng đọc sao viết vậy) — sửa nếu cần; cột “Phụ đề” giữ nguyên chữ của truyện.
      </Text>
      {shown.map((r) => (
        <View key={r.id} testID={`dub-line-${r.id}`} className="gap-1 border-t border-slate-100 pt-2 dark:border-slate-800 md:flex-row md:gap-3">
          <View className="md:w-24">
            <Text className="font-mono text-xs text-slate-500">{r.id}</Text>
            {r.pause !== null ? <Text className="text-[10px] text-slate-400">nghỉ {r.pause.toFixed(2)} s</Text> : null}
          </View>
          <Text className="text-sm text-slate-800 dark:text-slate-200 md:flex-1">{r.subtitle}</Text>
          <View className="md:flex-1">
            <Input value={edits[r.id] ?? r.narration} onChangeText={(t) => setEdits((cur) => ({ ...cur, [r.id]: t }))} multiline maxLength={600}
              editable={!busy} accessibilityLabel={`Chữ đọc ${r.id}`} testID={`dub-narration-${r.id}`} />
          </View>
        </View>
      ))}
      {rows.length > LINES_SHOWN ? (
        <Button small label={all ? 'Thu gọn' : `Xem tất cả (${rows.length})`} onPress={() => setAll(!all)} testID="dub-lines-all" />
      ) : null}
      <View className="flex-row flex-wrap items-center gap-2">
        <Button kind="primary" icon={Save} label={changed.length ? `Lưu chữ đọc (${changed.length} khúc)` : 'Lưu chữ đọc'}
          disabled={busy || !changed.length} busy={save.isPending} onPress={() => void submit()} testID="dub-lines-save" />
        {changed.length ? <Button small label="Bỏ sửa" onPress={() => setEdits({})} /> : null}
        {busy ? <Text className="text-xs text-amber-600 dark:text-amber-400">⏳ Runner / tác vụ đang làm job này — sửa được khi xong.</Text> : null}
      </View>
    </View>
  );
}

function VoicesStep({ d, ops, sections }: { d: JobDetail; ops: JobOps; sections: ScriptSection[] }) {
  const id = d.card.id;
  const off = useTaskOff('dub_voices');
  const [all, setAll] = useState(false);
  const made = d.stages.find((s) => s.stage === 'voices')?.status === 'completed';
  const busy = busyOf(d);
  const shown = all ? sections : sections.slice(0, 12);
  return (
    <View className="gap-3" testID="dub-voices">
      <Text className={SMALL}>{sections.length} khúc · giọng chọn lúc tạo job{made ? '' : ' · chưa đọc'}</Text>
      {made ? shown.map((s) => (
        <View key={s.id} className="gap-1 border-b border-slate-100 pb-2 dark:border-slate-800">
          <Text className="text-sm text-slate-700 dark:text-slate-300"><Text className="text-xs text-slate-500">{s.id} · </Text>{s.narration}</Text>
          <AudioView src={fileUrl(id, `assets/voice/${s.id}.wav`, updatedOf(d, 'voices'))} testID={`dub-voice-${s.id}`} />
        </View>
      )) : null}
      {made && sections.length > 12 ? <Button small label={all ? 'Thu gọn' : `Xem tất cả (${sections.length})`} onPress={() => setAll(!all)} /> : null}
      <CapOff reason={off} what="Đọc giọng" />
      {off ? null : (
        <View className="flex-row flex-wrap gap-2">
          <Button icon={Mic} label={made ? 'Chạy lại giọng đọc' : 'Đọc giọng'} disabled={busy || !sections.length} busy={ops.running} testID="dub-run-voices"
            hint="Chỉ đọc khúc mới / đã sửa chữ đọc (VieNeu); các bước sau về “chưa làm”" onPress={() => void ops.run('dub_voices', { job: id })} />
          {made ? (
            <Button small label="Đọc lại tất cả" disabled={busy} busy={ops.running} testID="dub-run-voices-force"
              onPress={() => void ops.run('dub_voices', { job: id, force: '1' }, { title: 'Đọc lại tất cả?', text: `Đọc lại ${sections.length} khúc từ đầu (lâu với truyện dài).` })} />
          ) : null}
        </View>
      )}
    </View>
  );
}

/** ADR-0061: đổi nhạc nền after the job was made — the video is made again, the voices stay */
function MusicCard({ d }: { d: JobDetail }) {
  const dub = d.brief?.dub;
  const save = useSetDubMusic(d.card.id);
  const [music, setMusic] = useState<DubMusicKind>(dub?.music === 'library' ? 'library' : 'video');
  const [track, setTrack] = useState(dub?.music_track ?? '');
  const [db, setDb] = useState<number>(dub?.music_db ?? MUSIC_DB.default);
  const [open, setOpen] = useState(false);
  const busy = busyOf(d);
  const same = music === (dub?.music === 'library' ? 'library' : 'video') && (music === 'video' || track === (dub?.music_track ?? ''))
    && db === (dub?.music_db ?? MUSIC_DB.default);
  const backToVideo = music === 'video' && dub?.music === 'library';
  const apply = async () => {
    if (!(await confirm({
      title: 'Đổi nhạc nền?',
      text: backToVideo ? 'Studio tách lời video (vài phút trên GPU), bạn nghe duyệt lại bước Nguồn video, rồi render lại. Giọng đọc giữ nguyên.'
        : 'Render video về “chưa làm” (bản cũ giữ trong Lịch sử). Giọng đọc, khúc đọc giữ nguyên.',
    }))) return;
    save.mutate(toMusicBody(music, track, db), {
      onSuccess: (r) => { toast(r.reply, { type: 'success', ms: 7000 }); setOpen(false); },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  return (
    <Card title="Nhạc nền" icon={Music} testID="dub-music-card">
      <View className="gap-2">
        <Text className={SMALL} testID="dub-music-now">{`Đang dùng: ${musicText(dub)}`}</Text>
        {open ? (
          <>
            <MusicFields music={music} track={track} db={db} onMusic={setMusic} onTrack={setTrack} onDb={setDb} />
            <View className="flex-row flex-wrap gap-2">
              <Button kind="primary" icon={Save} label="Lưu nhạc nền" disabled={same || busy} busy={save.isPending} onPress={() => void apply()} testID="dub-music-save" />
              <Button kind="ghost" label="Thôi" onPress={() => setOpen(false)} />
            </View>
            {busy ? <Text className="text-xs text-amber-600 dark:text-amber-400">⏳ Runner / tác vụ đang làm job này — đổi được khi xong.</Text> : null}
          </>
        ) : <Button small kind="ghost" icon={Music} label="Đổi nhạc nền" onPress={() => setOpen(true)} testID="dub-music-open" />}
      </View>
    </Card>
  );
}

function RenderStep({ d, ops }: { d: JobDetail; ops: JobOps }) {
  const off = useTaskOff('dub_render');
  const busy = busyOf(d);
  return (
    <View className="gap-3">
      <RenderPanel d={d} />
      <MusicCard d={d} />
      <CapOff reason={off} what="Render video" />
      {off ? null : (
        <View className="flex-row flex-wrap gap-2">
          <Button kind="primary" icon={Film} label={d.files?.final ? 'Render lại' : 'Render'} disabled={busy} busy={ops.running} testID="dub-run-render"
            hint="Lặp / cắt video, khung, phụ đề karaoke, trộn tiếng → final.mp4 (vài phút với truyện dài)" onPress={() => void ops.run('dub_render', { job: d.card.id })} />
        </View>
      )}
    </View>
  );
}

export function DubStepPanel({ d, ops, stage }: { d: JobDetail; ops: JobOps; stage: string }) {
  const sections = d.script?.sections ?? [];
  if (stage === 'source') return <SourceStep d={d} ops={ops} />;
  if (stage === 'lines') {
    return sections.length ? <LinesTable d={d} sections={sections} />
      : <EmptyState title="Chưa chia khúc đọc" hint="Runner chia truyện thành khúc đọc sau khi bước Nguồn video được duyệt." />;
  }
  if (stage === 'voices') return <VoicesStep d={d} ops={ops} sections={sections} />;
  if (stage === 'align') {
    return <Text className="text-sm text-slate-600 dark:text-slate-400" testID="dub-align">Runner tự khớp thời điểm từng âm tiết sau Giọng đọc (Whisper; máy chưa có Whisper thì ước theo số âm tiết, phụ đề lệch hơn một chút).</Text>;
  }
  return <RenderStep d={d} ops={ops} />;
}
