// Step panels for a "Lồng nhạc & Lyric" job (pipeline music-lyric, ADR-0065).
import { RotateCcw, Save } from 'lucide-react-native';
import { useState } from 'react';
import { Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import type { JobDetail, LyricPosId, LyricStyleId, MusicLyricWords } from '@/api/types';
import { AudioView } from '@/components/media/Media';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, Card, Checkbox, Input, Select } from '@/components/ui';
import { LYRIC_POSITIONS, LYRIC_STYLES } from '@/lib/dub';
import { duration } from '@/lib/format';
import { runnerOwns } from '@/lib/job';
import { useLyricSource, useLyricWords, useRedoLyric, useSaveLyricStyle, useSaveLyricWords } from '@/queries/dub';
import { toast } from '@/stores/feedback';

import { RenderPanel } from './JobPanels';

export const MUSIC_LYRIC_STEPS = ['source', 'align', 'render'];

interface LyricLook { lyric_style?: LyricStyleId; lyric_pos?: LyricPosId; strip_accents?: boolean }

const said = {
  onSuccess: (r: { reply: string }) => { toast(r.reply, { type: 'success' }); },
  onError: (e: Error) => { toast(e.message, { type: 'error', ms: 8000 }); },
};
const updatedOf = (d: JobDetail, stage: string) => d.stages.find((s) => s.stage === stage)?.updated;

export function MusicLyricStepPanel({ d, stage }: { d: JobDetail; stage: string }) {
  const id = d.card.id;
  const redo = useRedoLyric(id);
  const busy = runnerOwns(d.card.state) || (d.tasks ?? []).length > 0;
  const look = (d.brief as { music_lyric?: LyricLook } | undefined)?.music_lyric ?? {};

  return (
    <View className="gap-3">
      {stage === 'source' ? <SourcePanel d={d} /> : null}
      {stage === 'align' ? <WordsPanel d={d} busy={busy} /> : null}
      {stage === 'render' ? (
        <View className="gap-3">
          {/* key: the look saved on the job changed → the form starts again from it */}
          <LookForm key={`${id}:${look.lyric_style}:${look.lyric_pos}:${!!look.strip_accents}`} id={id} look={look} busy={busy} />
          <RenderPanel d={d} />
        </View>
      ) : null}

      <View className="flex-row flex-wrap items-center gap-2">
        <Button small icon={RotateCcw} label={redo.isPending ? 'Đang đặt lại…' : `Chạy lại bước ${stage}`} busy={redo.isPending} disabled={busy}
          onPress={() => redo.mutate(stage, said)} testID={`ml-redo-${stage}`} />
        {busy ? <Text className="text-xs text-slate-500">Job đang chạy bước khác — chờ xong hoặc bấm Tạm dừng ở trên rồi thao tác.</Text> : null}
      </View>
    </View>
  );
}

function SourcePanel({ d }: { d: JobDetail }) {
  const id = d.card.id;
  const q = useLyricSource(id, updatedOf(d, 'source'));
  if (!q.data) {
    return q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
      : <EmptyState title="Chưa có source.json" hint="Runner chuẩn bị nền và tách âm thanh ở bước này." />;
  }
  return (
    <Card title="Nền & Nhạc đã chuẩn bị">
      <Text className="text-xs text-slate-600 dark:text-slate-300">
        {`Nền: ${q.data.bg_type === 'image' ? 'Ảnh tĩnh' : 'Video'} (${q.data.bg_file}) · Nhạc: ${duration(q.data.duration_s)}`}
      </Text>
      <AudioView src={fileUrl(id, q.data.audio_file, d.files_v)} />
    </Card>
  );
}

function WordsPanel({ d, busy }: { d: JobDetail; busy: boolean }) {
  const id = d.card.id;
  const q = useLyricWords(id, updatedOf(d, 'align'));
  if (!q.data?.lines.length) {
    return q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
      : <EmptyState title="Chưa có lời đã khớp" hint="Bấm Chạy lại bước này để Whisper tách lời hoặc khớp với lời bạn đã nhập." />;
  }
  // key: other lines from the server → the edits start again; the same lines read again keep what is being typed
  return <WordsForm key={`${id}:${JSON.stringify(q.data.lines.map((ln) => [ln.start, ln.end, ln.text]))}`} id={id} words={q.data} busy={busy} />;
}

function WordsForm({ id, words, busy }: { id: string; words: MusicLyricWords; busy: boolean }) {
  const [edits, setEdits] = useState<Record<number, string>>({});
  const save = useSaveLyricWords(id);
  const lines = words.lines;
  const textOf = (idx: number) => edits[idx] ?? lines[idx]?.text ?? '';
  const dirty = lines.some((ln, idx) => textOf(idx).trim() !== ln.text);
  const saveWords = () => save.mutate(
    { lines: lines.map((ln, idx) => ({ start: ln.start, end: ln.end, text: textOf(idx).trim() })) },
    { ...said, onSuccess: (r) => { said.onSuccess(r); setEdits({}); } },
  );

  return (
    <Card title={`Lời đã khớp (${lines.length} dòng · ${words.source ?? 'whisper'})`}>
      <View className="gap-2">
        {lines.map((ln, idx) => (
          <View key={idx} className="flex-row items-center gap-2">
            <Text className="w-24 shrink-0 font-mono text-[11px] text-slate-400">
              {`${duration(ln.start)}–${duration(ln.end)}`}
            </Text>
            <View className="min-w-0 flex-1">
              <Input
                value={textOf(idx)}
                onChangeText={(t) => setEdits((cur) => ({ ...cur, [idx]: t }))}
                maxLength={500}
                className={textOf(idx).trim() !== ln.text ? 'border-indigo-500' : ''}
                testID={`ml-line-${idx}`}
              />
            </View>
          </View>
        ))}
        <View className="mt-2 flex-row flex-wrap items-center gap-2">
          <Button kind="primary" small icon={Save} label={save.isPending ? 'Đang lưu…' : 'Lưu lời & render lại'}
            busy={save.isPending} disabled={!dirty || busy} onPress={saveWords} testID="ml-words-save" />
          {dirty ? <Button small label="Huỷ sửa" onPress={() => setEdits({})} /> : null}
        </View>
      </View>
    </Card>
  );
}

function LookForm({ id, look, busy }: { id: string; look: LyricLook; busy: boolean }) {
  const [style, setStyle] = useState<LyricStyleId>(look.lyric_style ?? 'typewriter_left');
  const [pos, setPos] = useState<LyricPosId>(look.lyric_pos ?? 'auto');
  const [stripAcc, setStripAcc] = useState(!!look.strip_accents);
  const save = useSaveLyricStyle(id);

  return (
    <Card title="Kiểu & vị trí hiển thị Lyric">
      <View className="gap-3">
        <View className="gap-3 md:flex-row">
          <View className="md:flex-1">
            <Select value={style} onChange={(x) => setStyle(x as LyricStyleId)}
              options={LYRIC_STYLES.map((s) => ({ value: s.value, label: s.label }))} testID="ml-edit-style" />
          </View>
          <View className="md:w-48">
            <Select value={pos} onChange={(x) => setPos(x as LyricPosId)}
              options={LYRIC_POSITIONS.map((p) => ({ value: p.value, label: p.label }))} testID="ml-edit-pos" />
          </View>
        </View>
        <Checkbox checked={stripAcc} onChange={setStripAcc} testID="ml-edit-strip">Bỏ dấu tiếng Việt</Checkbox>
        <View className="flex-row">
          <Button kind="primary" small icon={Save} label={save.isPending ? 'Đang lưu…' : 'Áp dụng & render lại'}
            busy={save.isPending} disabled={busy} testID="ml-style-save"
            onPress={() => save.mutate({ lyric_style: style, lyric_pos: pos, strip_accents: stripAcc }, said)} />
        </View>
      </View>
    </Card>
  );
}
