// Karaoke page of a song (Karaoke.js, docs/KARAOKE-PLAN.md): sing over the karaoke video (components/beat/SingPanel,
// web), the take is scored by the task beat_score (score dialog), the takes with their scores and pitch charts below.
// One page rendered at build time serves every id; the id is read in the client.
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Mic } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import type { BeatTake } from '@/api/types';
import { SCORE_TEXT } from '@/components/beat/BeatParts';
import { SingPanel } from '@/components/beat/SingPanel';
import { ScoreDialog, TakeList } from '@/components/beat/Takes';
import { SkeletonCard, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { CapOff, Card, TextLink } from '@/components/ui';
import { canRecord } from '@/lib/karaokeAudio';
import { mixTime, scoreTone } from '@/lib/beat';
import { useBeatTakes } from '@/queries/beat';
import { useStartTask } from '@/queries/events';
import { useTaskOff } from '@/queries/system';
import { toast } from '@/stores/feedback';
import { useKaraoke } from '@/stores/karaoke';

export default function Sing() {
  const { id: raw } = useLocalSearchParams<{ id: string }>();
  const id = String(raw ?? '');
  const router = useRouter();
  const q = useBeatTakes(id);
  const skeleton = useSkeleton(q.isPending);
  const start = useStartTask();
  const startRef = useRef<(() => void) | null>(null);
  const [scoring, setScoring] = useState<{ n: number; taskId: number; singer: string } | null>(null);
  const singer = useKaraoke((s) => s.singer);
  const off = useTaskOff('beat_score');                     // scoring needs the media models of this machine

  useEffect(() => { void useKaraoke.persist.rehydrate(); }, []);

  const score = async (t: BeatTake) => {
    try {
      const task = await start.mutateAsync({ kind: 'beat_score', params: { id, take: String(t.n) } });
      setScoring({ n: t.n, taskId: task.id, singer: t.singer || singer || 'Khách' });
    } catch (e) { toast((e as Error).message, { type: 'error' }); }
  };

  // "Cần luyện ▶ 1:05": play the take's mix from that moment (web: its <audio>)
  const seek = (n: number, songS: number) => {
    const t = q.data?.takes.find((x) => x.n === n);
    const el = globalThis.document?.querySelector<HTMLAudioElement>(`[data-testid="take-audio-${n}"]`);
    if (!t || !el) return;
    el.currentTime = mixTime(t, songS);
    void el.play().catch(() => {});
  };

  const it = q.data?.item;
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-4 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <View className="flex-row flex-wrap items-center justify-between gap-2">
        <View>
          <TextLink small label="← Tách beat" onPress={() => router.push('/beat')} />
          <Text accessibilityRole="header" className="text-lg font-semibold text-slate-900 dark:text-slate-100">🎤 {it?.title ?? ''}</Text>
        </View>
        {it?.best_score !== null && it?.best_score !== undefined ? (
          <Text className="text-sm text-slate-500">Cao nhất: <Text className={`font-bold ${SCORE_TEXT[scoreTone(it.best_score)]}`}>{it.best_score}</Text></Text>
        ) : null}
      </View>
      {it ? (it.has_beat ? (
        <>
          {off ? <CapOff reason={off} what="Hát + chấm điểm" /> : (
            <View className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <SingPanel it={it} onTake={(t) => void score(t)} startRef={startRef} />
            </View>
          )}
          <Card title="Các lần hát" icon={Mic} testID="takes">
            <TakeList id={id} takes={q.data!.takes} onScore={(t) => void score(t)} onSeek={seek} />
          </Card>
        </>
      ) : <EmptyState title="Bài này chưa tách beat" hint="Quay lại tab Tách beat, bấm Tách beat rồi vào hát." />)
        : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <SkeletonCard /> : null}
      {scoring ? (
        <ScoreDialog id={id} n={scoring.n} taskId={scoring.taskId} singer={scoring.singer} onClose={() => setScoring(null)}
          onAgain={canRecord() ? () => startRef.current?.() : undefined} />
      ) : null}
    </ScrollView>
  );
}
