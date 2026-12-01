// Step panels for a "Lồng nhạc & Lyric" job (pipeline music-lyric, ADR-0065).
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { RotateCcw, Save } from 'lucide-react-native';
import { useEffect, useState } from 'react';
import { Text, View } from 'react-native';

import { ApiError, get, send } from '@/api/client';
import { fileUrl } from '@/api/files';
import type { JobDetail, LyricPosId, LyricStyleId } from '@/api/types';
import { AudioView } from '@/components/media/Media';
import { EmptyState } from '@/components/states';
import { Button, Card, Checkbox, Input, Select } from '@/components/ui';
import { LYRIC_POSITIONS, LYRIC_STYLES } from '@/lib/dub';
import { duration } from '@/lib/format';
import { runnerOwns } from '@/lib/job';
import { keys } from '@/queries/keys';
import { toast } from '@/stores/feedback';

import { RenderPanel } from './JobPanels';

export const MUSIC_LYRIC_STEPS = ['source', 'align', 'render'];

interface MLSource { bg_type: string; bg_file: string; audio_file: string; duration_s: number }
interface MLLine { start: number; end: number; text: string }
interface MLWords { lines: MLLine[]; source?: string }

async function jobJson<T>(id: string, rel: string): Promise<T | null> {
  try {
    return await get<T>(`/jobs/${encodeURIComponent(id)}/file/${rel}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export function MusicLyricStepPanel({ d, stage }: { d: JobDetail; stage: string }) {
  const id = d.card.id;
  const qc = useQueryClient();
  const [busyRedo, setBusyRedo] = useState(false);
  const [busySave, setBusySave] = useState(false);
  const [busyStyle, setBusyStyle] = useState(false);
  const [edits, setEdits] = useState<Record<number, string>>({});
  const mlCfg = (d.brief as { music_lyric?: { lyric_style?: LyricStyleId; lyric_pos?: LyricPosId; strip_accents?: boolean } } | undefined)?.music_lyric;
  const [style, setStyle] = useState<LyricStyleId>(mlCfg?.lyric_style ?? 'typewriter_left');
  const [pos, setPos] = useState<LyricPosId>(mlCfg?.lyric_pos ?? 'auto');
  const [stripAcc, setStripAcc] = useState<boolean>(!!mlCfg?.strip_accents);
  const busy = runnerOwns(d.card.state) || (d.tasks ?? []).length > 0;

  const srcQ = useQuery({
    queryKey: ['ml-source', id, d.stages.find((s) => s.stage === 'source')?.updated],
    queryFn: () => jobJson<MLSource>(id, 'source.json'),
    enabled: stage === 'source',
  });
  const wordsQ = useQuery({
    queryKey: ['ml-words', id, d.stages.find((s) => s.stage === 'align')?.updated],
    queryFn: () => jobJson<MLWords>(id, 'assets/voice/words.json'),
    enabled: stage === 'align',
  });

  useEffect(() => {
    setEdits({});
  }, [id, wordsQ.dataUpdatedAt]);

  useEffect(() => {
    if (!mlCfg) return;
    setStyle(mlCfg.lyric_style ?? 'typewriter_left');
    setPos(mlCfg.lyric_pos ?? 'auto');
    setStripAcc(!!mlCfg.strip_accents);
  }, [id, mlCfg?.lyric_style, mlCfg?.lyric_pos, mlCfg?.strip_accents]);

  const lines = wordsQ.data?.lines ?? [];
  const dirty = lines.some((ln, idx) => idx in edits && edits[idx]!.trim() !== ln.text);

  const redo = async () => {
    setBusyRedo(true);
    try {
      const r = await send<{ reply: string }>('post', `/jobs/${encodeURIComponent(id)}/music-lyric/redo?stage=${encodeURIComponent(stage)}`);
      toast(r.reply, { type: 'success' });
      void qc.invalidateQueries({ queryKey: keys.jobs.detail(id) });
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    } finally {
      setBusyRedo(false);
    }
  };

  const saveWords = async () => {
    setBusySave(true);
    try {
      const payload = {
        lines: lines.map((ln, idx) => ({
          start: ln.start,
          end: ln.end,
          text: (edits[idx] ?? ln.text).trim(),
        })),
      };
      const r = await send<{ reply: string }>('put', `/jobs/${encodeURIComponent(id)}/music-lyric/words`, payload);
      toast(r.reply, { type: 'success' });
      setEdits({});
      void qc.invalidateQueries({ queryKey: keys.jobs.detail(id) });
      void qc.invalidateQueries({ queryKey: ['ml-words', id] });
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    } finally {
      setBusySave(false);
    }
  };

  const saveStyle = async () => {
    setBusyStyle(true);
    try {
      const r = await send<{ reply: string }>('put', `/jobs/${encodeURIComponent(id)}/music-lyric/style`, {
        lyric_style: style,
        lyric_pos: pos,
        strip_accents: stripAcc,
      });
      toast(r.reply, { type: 'success' });
      void qc.invalidateQueries({ queryKey: keys.jobs.detail(id) });
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    } finally {
      setBusyStyle(false);
    }
  };

  return (
    <View className="gap-3">
      {stage === 'source' ? (
        srcQ.data ? (
          <Card title="Nền & Nhạc đã chuẩn bị">
            <Text className="text-xs text-slate-600 dark:text-slate-300">
              {`Nền: ${srcQ.data.bg_type === 'image' ? 'Ảnh tĩnh' : 'Video'} (${srcQ.data.bg_file}) · Nhạc: ${duration(srcQ.data.duration_s)}`}
            </Text>
            <AudioView src={fileUrl(id, srcQ.data.audio_file, d.files_v)} />
          </Card>
        ) : <EmptyState title="Chưa có source.json" hint="Runner chuẩn bị nền và tách âm thanh ở bước này." />
      ) : null}

      {stage === 'align' ? (
        lines.length ? (
          <Card title={`Lời đã khớp (${lines.length} dòng · ${wordsQ.data?.source ?? 'whisper'})`}>
            <View className="gap-2">
              {lines.map((ln, idx) => {
                const val = edits[idx] ?? ln.text;
                const changed = val.trim() !== ln.text;
                const saveStyle = async () => {
    setBusyStyle(true);
    try {
      const r = await send<{ reply: string }>('put', `/jobs/${encodeURIComponent(id)}/music-lyric/style`, {
        lyric_style: style,
        lyric_pos: pos,
        strip_accents: stripAcc,
      });
      toast(r.reply, { type: 'success' });
      void qc.invalidateQueries({ queryKey: keys.jobs.detail(id) });
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    } finally {
      setBusyStyle(false);
    }
  };

  return (
                  <View key={idx} className="flex-row items-center gap-2">
                    <Text className="w-24 shrink-0 font-mono text-[11px] text-slate-400">
                      {`${duration(ln.start)}–${duration(ln.end)}`}
                    </Text>
                    <View className="min-w-0 flex-1">
                      <Input
                        value={val}
                        onChangeText={(t) => setEdits((cur) => ({ ...cur, [idx]: t }))}
                        maxLength={500}
                        className={changed ? 'border-indigo-500' : ''}
                        testID={`ml-line-${idx}`}
                      />
                    </View>
                  </View>
                );
              })}
              <View className="mt-2 flex-row flex-wrap items-center gap-2">
                <Button kind="primary" small icon={Save} label={busySave ? 'Đang lưu…' : 'Lưu lời & render lại'}
                  busy={busySave} disabled={!dirty || busy} onPress={() => void saveWords()} testID="ml-words-save" />
                {dirty ? <Button small label="Huỷ sửa" onPress={() => setEdits({})} /> : null}
              </View>
            </View>
          </Card>
        ) : <EmptyState title="Chưa có lời đã khớp" hint="Bấm Chạy lại bước này để Whisper tách lời hoặc khớp với lời bạn đã nhập." />
      ) : null}

      {stage === 'render' ? (
        <View className="gap-3">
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
                <Button kind="primary" small icon={Save} label={busyStyle ? 'Đang lưu…' : 'Áp dụng & render lại'}
                  busy={busyStyle} disabled={busy} onPress={() => void saveStyle()} testID="ml-style-save" />
              </View>
            </View>
          </Card>
          <RenderPanel d={d} />
        </View>
      ) : null}

      <View className="flex-row flex-wrap items-center gap-2">
        <Button small icon={RotateCcw} label={busyRedo ? 'Đang đặt lại…' : `Chạy lại bước ${stage}`} busy={busyRedo} disabled={busy} onPress={() => void redo()} testID={`ml-redo-${stage}`} />
        {busy ? <Text className="text-xs text-slate-500">Job đang chạy bước khác — chờ xong hoặc bấm Tạm dừng ở trên rồi thao tác.</Text> : null}
      </View>
    </View>
  );
}
