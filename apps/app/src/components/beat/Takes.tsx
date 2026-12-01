// The takes of a song (Karaoke.js TakeCard / TakeList) and the scoring moment (ScoreModal.js): score, the three parts,
// the comment, the parts to practise, the pitch chart (yours over the original), listen / download / rename / delete.
import { useQueryClient } from '@tanstack/react-query';
import { FileDown, Pencil, RotateCcw, Trash2 } from 'lucide-react-native';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';

import { beatTakeUrl } from '@/api/files';
import type { BeatTake, TakeScore } from '@/api/types';
import { AudioView, download } from '@/components/media/Media';
import { EmptyState } from '@/components/states';
import { Button, Dialog, Input } from '@/components/ui';
import { chartPaths, COUNT_MS, countAt, grade, SCORE_STEPS, scoreTone, takeLine } from '@/lib/beat';
import { duration, timeAgo } from '@/lib/format';
import { useBeatTakes, useTakeAct } from '@/queries/beat';
import { keys } from '@/queries/keys';
import { useTaskLog } from '@/queries/events';
import { confirm, toast } from '@/stores/feedback';

import { SCORE_TEXT } from './BeatParts';

export function PitchChart({ chart }: { chart: TakeScore['chart'] }) {
  const p = chartPaths(chart);
  if (!chart || !p) return null;
  const secs = Math.max(chart.ref.length, chart.take.length) * chart.step_s || 0;
  return (
    <View className="gap-1" accessibilityLabel="Cao độ: giọng gốc và giọng bạn">
      <View className="h-32 overflow-hidden rounded-lg border border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950">
        <Svg width="100%" height="100%" viewBox="0 0 1000 160" preserveAspectRatio="none">
          <Path d={p.ref} fill="none" stroke="#9ca3af" strokeWidth={3} vectorEffect="non-scaling-stroke" strokeLinecap="round" />
          <Path d={p.take} fill="none" stroke="#6366f1" strokeWidth={2} vectorEffect="non-scaling-stroke" strokeLinecap="round" />
        </Svg>
      </View>
      <View className="flex-row flex-wrap justify-between gap-2">
        <Text className="text-[11px] text-slate-500">▬ giọng gốc (xám) · ▬ giọng bạn (tím, đã dời quãng tám cho dễ so)</Text>
        <Text className="text-[11px] text-slate-500">{duration(chart.from_s)} → {duration(chart.from_s + secs)}</Text>
      </View>
    </View>
  );
}

function Part({ label, value, hint }: { label: string; value: number | null; hint: string }) {
  return (
    <View className="min-w-24 rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800" accessibilityHint={hint}>
      <Text className="text-[11px] text-slate-500">{label}</Text>
      <Text className={`text-lg font-semibold ${SCORE_TEXT[scoreTone(value)]}`}>{value === null ? '—' : value}</Text>
    </View>
  );
}

function RenameDialog({ id, take, onClose }: { id: string; take: BeatTake; onClose: () => void }) {
  const [name, setName] = useState(take.singer ?? '');
  const act = useTakeAct(id);
  return (
    <Dialog open onClose={onClose} title={`Người hát · lần #${take.n}`} size="sm"
      actions={(
        <>
          <Button label="Huỷ" onPress={onClose} />
          <Button kind="primary" label="Lưu" busy={act.isPending} testID="take-rename-save"
            onPress={() => act.mutate({ do: 'singer', n: take.n, singer: name }, { onSuccess: onClose, onError: (e) => toast(e.message, { type: 'error' }) })} />
        </>
      )}>
      <Input value={name} onChangeText={setName} maxLength={40} placeholder="Nhập tên" testID="take-rename" />
    </Dialog>
  );
}

export function TakeCard({ id, t, onScore, onSeek }: { id: string; t: BeatTake; onScore: (t: BeatTake) => void; onSeek?: (n: number, at: number) => void }) {
  const s = t.score;
  const v = t.scored_at ?? t.created_at;
  const which = t.has_mix ? 'mix' : 'take';
  const act = useTakeAct(id);
  const [renaming, setRenaming] = useState(false);
  const remove = async () => {
    if (!(await confirm({ title: `Xoá lần hát #${t.n}?`, danger: true, confirmLabel: 'Xoá', text: 'Bản thu và điểm chuyển vào projects/_trash (khôi phục được bằng tay).' }))) return;
    act.mutate({ do: 'delete', n: t.n }, { onError: (e) => toast(e.message, { type: 'error' }) });
  };
  return (
    <View testID={`take-${t.n}`} className="gap-3 border-b border-slate-100 py-4 dark:border-slate-800">
      <View className="flex-row flex-wrap items-start justify-between gap-2">
        <View className="min-w-0 flex-1 flex-row flex-wrap items-center gap-1">
          <Text className="text-sm font-medium text-slate-900 dark:text-slate-100">Lần #{t.n} · 🎤 {t.singer || 'Khách'}</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Đổi tên người hát" onPress={() => setRenaming(true)} testID={`take-rename-${t.n}`}>
            <Pencil size={12} color="#94a3b8" />
          </Pressable>
          <Text className="text-xs text-slate-500"> · {takeLine(t, timeAgo(Date.parse(t.created_at) / 1000))}</Text>
        </View>
        <View className="flex-row gap-1.5">
          {s && !t.scoring ? <Button small icon={RotateCcw} label="Chấm lại" hint="Chấm lại (vd sau khi đổi ô Chấm cao độ)" onPress={() => onScore(t)} testID={`take-rescore-${t.n}`} /> : null}
          <Button small icon={FileDown} label="Tải" onPress={() => download(beatTakeUrl(id, t.n, which, { v, dl: true }), `take-${t.n}.${t.has_mix ? 'mp3' : 'webm'}`)} />
          <Button small kind="danger" icon={Trash2} label="" hint="Chuyển vào projects/_trash" disabled={t.scoring} onPress={() => void remove()} testID={`take-delete-${t.n}`} />
        </View>
      </View>
      {t.scoring ? <Text className="text-sm text-amber-600 dark:text-amber-400">⏳ Đang chấm điểm… (khoảng 30 giây – 1 phút)</Text>
        : s ? (
          <>
            <View className="flex-row flex-wrap items-end gap-3">
              <View className="pr-2">
                <Text className={`text-4xl font-bold ${SCORE_TEXT[scoreTone(s.total)]}`}>{s.total}</Text>
                <Text className="text-[11px] text-slate-500">điểm / 100</Text>
              </View>
              <Part label="Cao độ" value={s.pitch} hint={s.pitched ? 'Hát đúng tông so với giọng gốc' : 'Bài rap / nói: không chấm cao độ'} />
              <Part label="Nhịp" value={s.rhythm} hint="Vào câu, dứt câu đúng lúc" />
              <Part label="Đủ bài" value={s.completeness} hint="Phần giọng gốc có hát mà bạn cũng hát" />
            </View>
            <Text className="text-sm text-slate-600 dark:text-slate-300">
              {s.comment}{s.offset_ms ? <Text className="text-xs text-slate-500"> · đã bù độ trễ micro {Math.abs(s.offset_ms)} ms</Text> : null}
            </Text>
            {s.worst?.length && onSeek ? (
              <View className="flex-row flex-wrap items-center gap-1.5">
                <Text className="text-xs text-slate-500">Cần luyện:</Text>
                {s.worst.map((w, i) => (
                  <Button key={i} small label={`▶ ${duration(w.from_s)}–${duration(w.to_s)} · ${w.text}`} onPress={() => onSeek(t.n, w.from_s)} />
                ))}
              </View>
            ) : null}
            <PitchChart chart={s.chart} />
          </>
        ) : (
          <View className="flex-row items-center gap-2">
            <Text className="text-sm text-slate-500">Chưa chấm.</Text>
            <Button small label="Chấm điểm" onPress={() => onScore(t)} testID={`take-score-${t.n}`} />
          </View>
        )}
      <AudioView src={beatTakeUrl(id, t.n, which, { v })} testID={`take-audio-${t.n}`} />
      {t.has_mix ? <Text className="text-[11px] text-slate-500">Nghe lại: giọng bạn + beat, đã khớp nhịp.</Text> : null}
      {renaming ? <RenameDialog id={id} take={t} onClose={() => setRenaming(false)} /> : null}
    </View>
  );
}

export function TakeList({ id, takes, onScore, onSeek }: { id: string; takes: BeatTake[]; onScore: (t: BeatTake) => void; onSeek?: (n: number, at: number) => void }) {
  return takes.length ? <View>{takes.map((t) => <TakeCard key={t.n} id={id} t={t} onScore={onScore} onSeek={onSeek} />)}</View>
    : <EmptyState title="Chưa hát lần nào" hint="Đeo tai nghe, bấm Bắt đầu hát." />;
}

function Bar({ label, v }: { label: string; v: number | null | undefined }) {
  return (
    <View className="gap-0.5">
      <View className="flex-row justify-between"><Text className="text-xs text-slate-500">{label}</Text><Text className="text-xs font-bold">{v ?? '—'}</Text></View>
      <View className="h-2 overflow-hidden rounded bg-slate-200 dark:bg-slate-800"><View className="h-full bg-indigo-500" style={{ width: `${v ?? 0}%` }} /></View>
    </View>
  );
}

/** the number counting up to the score (ease-out, COUNT_MS) */
function CountUp({ to, color }: { to: number; color: string }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      setN(countAt(to, now - t0));
      if (now - t0 < COUNT_MS) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [to]);
  return <Text testID="score-num" style={{ color }} className="text-7xl font-black">{n}</Text>;
}

/** the steps shown while the score is computed, one every 2.2 s */
function Steps() {
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = setTimeout(() => setI((x) => x + 1), 2200);
    return () => clearTimeout(t);
  }, [i]);
  return <Text className="text-sm text-slate-600 dark:text-slate-300">{SCORE_STEPS[i % SCORE_STEPS.length]}</Text>;
}

/** The scoring moment: waits on the task, then the score counts up to its value, the parts as bars, the comment. */
export function ScoreDialog({ id, n, taskId, singer, onClose, onAgain }: {
  id: string; n: number; taskId: number; singer: string; onClose: () => void; onAgain?: () => void;
}) {
  const log = useTaskLog(taskId);
  const takes = useBeatTakes(id);
  const qc = useQueryClient();
  const over = !!log.data?.over;
  const ok = log.data?.task.state === 'done';
  useEffect(() => { if (over) void qc.invalidateQueries({ queryKey: keys.beat.all }); }, [over, qc]);
  const t = over && ok ? takes.data?.takes.find((x) => x.n === n) : undefined;
  const s = t && !t.scoring ? t.score : null;
  const g = grade(s?.total ?? 0);
  return (
    <Dialog open onClose={onClose} title="Chấm điểm" testID="score-dialog"
      actions={(
        <>
          {onAgain ? <Button label="Hát lại" onPress={() => { onClose(); onAgain(); }} /> : null}
          <Button kind="primary" label="Đóng" onPress={onClose} testID="score-close" />
        </>
      )}>
      {s ? (
        <View className="items-center gap-4 py-2">
          <Text className="text-sm text-slate-500">🎤 {t?.singer || singer || 'Khách'} · lần #{n}</Text>
          <View className="flex-row items-end"><CountUp to={s.total} color={g.color} /><Text className="text-2xl font-semibold text-slate-400">/100</Text></View>
          <Text style={{ color: g.color }} className="text-lg font-semibold">{g.label}</Text>
          <View className="w-full max-w-sm gap-2">
            <Bar label="Cao độ" v={s.pitched === false ? null : s.pitch} />
            <Bar label="Nhịp" v={s.rhythm} />
            <Bar label="Đủ bài" v={s.completeness} />
          </View>
          <Text className="text-center text-sm text-slate-600 dark:text-slate-300">{s.comment ?? ''}</Text>
        </View>
      ) : over && (!ok || (takes.data && !takes.isFetching)) ? (
        <View className="items-center gap-3 py-6">
          <Text className="text-4xl">😕</Text>
          <Text className="text-sm text-slate-700 dark:text-slate-200">Chấm điểm lỗi{ok ? ': không thấy điểm' : ''}. Xem nhật ký ở Hàng đợi & lịch sử.</Text>
        </View>
      ) : (
        <View className="items-center gap-4 py-6" testID="score-wait">
          <Text className="text-sm text-slate-500">🎤 {singer || 'Khách'} · lần #{n}</Text>
          <ActivityIndicator size="large" color="#6366f1" />
          <Steps />
          <Text className="text-center text-[11px] text-slate-500">Khoảng 20 giây – 1 phút. Đóng cửa sổ này cũng được: điểm vẫn được chấm và hiện trong danh sách.</Text>
        </View>
      )}
    </Dialog>
  );
}
