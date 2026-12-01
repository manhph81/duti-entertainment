// Karaoke history (beat/History.js): every take of every song, filtered by the day it was sung (from … to) and by
// singer, with the average score per singer. Data: GET /api/beat-history.
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { beatTakeUrl } from '@/api/files';
import type { BeatHistoryFilter } from '@/api/types';
import { AudioView } from '@/components/media/Media';
import { SkeletonTable, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Input, Label, Select } from '@/components/ui';
import { historyAvg, preset, PRESETS, scoreTone, when } from '@/lib/beat';
import { duration } from '@/lib/format';
import { useBeatHistory } from '@/queries/beat';

import { SCORE_TEXT } from './BeatParts';

const H = 'text-[11px] font-semibold uppercase tracking-wide text-slate-500';
const C = 'px-2 py-1.5 text-sm text-slate-800 dark:text-slate-200';

function Cell({ w, right, children, className = '' }: { w: number; right?: boolean; children: React.ReactNode; className?: string }) {
  return <Text style={{ width: w }} className={`${C} ${right ? 'text-right' : ''} ${className}`}>{children}</Text>;
}

export function KaraokeHistory() {
  const router = useRouter();
  const [f, setF] = useState<BeatHistoryFilter>({ day_from: '', day_to: '', singer: '' });
  const [chip, setChip] = useState('all');
  const q = useBeatHistory(f);
  const skeleton = useSkeleton(q.isPending);
  const d = q.data;
  // the day boxes: what is typed; the filter takes a day only once it is a whole YYYY-MM-DD (or empty)
  const [days, setDays] = useState({ day_from: '', day_to: '' });
  const setDay = (k: 'day_from' | 'day_to', v: string) => {
    setDays({ ...days, [k]: v });
    if (!v || /^\d{4}-\d{2}-\d{2}$/.test(v)) { setChip(''); setF({ ...f, [k]: v }); }
  };
  const stats = d ? historyAvg(d.rows) : null;
  return (
    <View className="gap-4" testID="karaoke-history">
      <View className="flex-row flex-wrap items-end gap-2">
        <View className="flex-row gap-1.5">
          {PRESETS.map(([k, label]) => (
            <Pressable key={k} accessibilityRole="button" testID={`hist-${k}`} onPress={() => { const p = preset(k, new Date()); setChip(k); setDays(p); setF({ ...f, ...p }); }}
              className={`rounded-full border px-2.5 py-1 ${chip === k ? 'border-indigo-600 bg-indigo-600' : 'border-slate-300 dark:border-slate-700'}`}>
              <Text className={`text-xs ${chip === k ? 'text-white' : 'text-slate-700 dark:text-slate-300'}`}>{label}</Text>
            </Pressable>
          ))}
        </View>
        <View className="w-36"><Label text="Từ ngày"><Input value={days.day_from} onChangeText={(v) => setDay('day_from', v)} placeholder="YYYY-MM-DD" maxLength={10} /></Label></View>
        <View className="w-36"><Label text="Đến ngày"><Input value={days.day_to} onChangeText={(v) => setDay('day_to', v)} placeholder="YYYY-MM-DD" maxLength={10} /></Label></View>
        <View className="w-44">
          <Label text="Người hát">
            <Select value={f.singer} onChange={(singer) => setF({ ...f, singer })} placeholder="Tất cả"
              options={[{ value: '', label: 'Tất cả' }, ...(d?.names ?? []).map((n) => ({ value: n, label: n }))]} />
          </Label>
        </View>
      </View>
      {d && stats ? (
        <>
          <Text className="text-xs text-slate-500">{d.rows.length} lần hát · {stats.scored} đã chấm · điểm TB chung <Text className="font-bold">{stats.avg}</Text></Text>
          {d.singers.length ? (
            <View>
              <Text className={`${H} mb-1`}>Điểm trung bình theo người hát</Text>
              <ScrollView horizontal>
                <View>
                  <View className="flex-row">
                    {[['#', 40], ['Người hát', 160], ['Số lần', 70], ['Đã chấm', 80], ['Điểm TB', 80], ['Cao nhất', 80], ['Lần cuối', 140]].map(([h, w]) => (
                      <Text key={h} style={{ width: w as number }} className="px-2 py-1 text-xs text-slate-500">{h}</Text>
                    ))}
                  </View>
                  {d.singers.map((s, i) => (
                    <View key={s.singer} className="flex-row border-t border-slate-100 dark:border-slate-800">
                      <Cell w={40} className="text-slate-400">{i === 0 && s.avg !== null ? '🏆' : i + 1}</Cell>
                      <Pressable style={{ width: 160 }} onPress={() => setF({ ...f, singer: f.singer === s.singer ? '' : s.singer })}>
                        <Text className={`${C} font-medium`}>{s.singer}</Text>
                      </Pressable>
                      <Cell w={70} right>{s.takes}</Cell>
                      <Cell w={80} right>{s.scored}</Cell>
                      <Cell w={80} right className={`font-semibold ${SCORE_TEXT[scoreTone(s.avg)]}`}>{s.avg === null ? '—' : s.avg.toFixed(1)}</Cell>
                      <Cell w={80} right className={SCORE_TEXT[scoreTone(s.best)]}>{s.best ?? '—'}</Cell>
                      <Cell w={140} right className="text-xs text-slate-500">{when(s.last_at)}</Cell>
                    </View>
                  ))}
                </View>
              </ScrollView>
            </View>
          ) : null}
          <View>
            <Text className={`${H} mb-1`}>Các lần hát</Text>
            {d.rows.length ? (
              <ScrollView horizontal>
                <View>
                  <View className="flex-row">
                    {[['Ngày hát', 130], ['Người hát', 120], ['Bài', 240], ['Điểm', 60], ['Cao độ · Nhịp · Đủ', 140], ['Đoạn', 110], ['Nghe', 200]].map(([h, w]) => (
                      <Text key={h} style={{ width: w as number }} className="px-2 py-1 text-xs text-slate-500">{h}</Text>
                    ))}
                  </View>
                  {d.rows.map((r) => (
                    <View key={`${r.id}-${r.n}`} className="flex-row items-center border-t border-slate-100 dark:border-slate-800">
                      <Cell w={130} className="text-xs">{when(r.created_at)}</Cell>
                      <Cell w={120}>{r.singer}</Cell>
                      <Pressable style={{ width: 240 }} onPress={() => router.push(`/beat/${encodeURIComponent(r.id)}/sing`)}>
                        <Text numberOfLines={1} className={C}>{r.title} <Text className="text-xs text-slate-400">#{r.n}</Text></Text>
                      </Pressable>
                      <Cell w={60} right className={`font-bold ${SCORE_TEXT[scoreTone(r.total)]}`}>{r.total ?? '—'}</Cell>
                      <Cell w={140} right className="text-xs text-slate-500">{r.pitch ?? '—'} · {r.rhythm ?? '—'} · {r.completeness ?? '—'}</Cell>
                      <Cell w={110} className="text-xs text-slate-500">{duration(r.start_s)} +{duration(r.duration_s)}</Cell>
                      <View style={{ width: 200 }} className="px-2"><AudioView src={beatTakeUrl(r.id, r.n, r.has_mix ? 'mix' : 'take')} /></View>
                    </View>
                  ))}
                </View>
              </ScrollView>
            ) : <Text className="py-4 text-center text-sm text-slate-500">Không có lần hát nào trong khoảng này.</Text>}
          </View>
        </>
      ) : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <SkeletonTable rows={4} columns={4} /> : null}
    </View>
  );
}
