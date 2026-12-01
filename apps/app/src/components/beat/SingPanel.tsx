// iOS / Android (PLAN U4): sing over the beat on the phone. expo-audio plays the karaoke audio (or the beat) from the
// paired studio with the device token as a header and records the mic at the same time; the take (.m4a) goes to
// PUT /api/beat/<id>/takes like the web's (SingPanel.web.tsx), the page scores it. Lyrics follow the player's time.
// Music volume = the phone's volume keys. Not here (web only): the monitor mixer (hearing your own voice), the speaker-delay measure, editing / syncing lyrics.
import {
  RecordingPresets, requestRecordingPermissionsAsync, setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus, useAudioRecorder,
  useAudioRecorderState,
} from 'expo-audio';
import { Mic, Square } from 'lucide-react-native';
import { useEffect, useRef, useState, type MutableRefObject } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';

import { beatFileUrl } from '@/api/files';
import type { BeatItem, BeatTake, LyricLine } from '@/api/types';
import { Button, Checkbox, Input, Range } from '@/components/ui';
import { useAuthHeaders } from '@/lib/authHeaders';
import { lineWords, lyricAt, wordFill } from '@/lib/beat';
import { duration } from '@/lib/format';
import { readLocalFile } from '@/lib/localFile';
import { useBeatLyrics, useTakeAct } from '@/queries/beat';
import { toast } from '@/stores/feedback';
import { useKaraoke } from '@/stores/karaoke';

const SUNG = '#facc15';
/** the web refuses shorter takes too */
export const MIN_TAKE_S = 2;

function LineView({ line, big, t }: { line: LyricLine; big: boolean; t: number | null }) {
  const ws = lineWords(line);
  return (
    <Text style={{ fontWeight: big ? '700' : '600', opacity: big ? 1 : 0.8, fontStyle: line.heard ? 'italic' : 'normal', fontSize: big ? 24 : 18, textAlign: 'center', color: '#fff' }}>
      {ws.map((w, k) => (
        <Text key={k} style={{ color: t !== null && wordFill(w, t) >= 0.5 ? SUNG : '#fff' }}>{w.w}{k < ws.length - 1 ? ' ' : ''}</Text>
      ))}
    </Text>
  );
}

/** the two lines at song time t (the current one sung word by word, the next one waiting) */
export function LyricsNow({ lines, t }: { lines: LyricLine[]; t: number }) {
  const s = lyricAt(lines, t);
  const a = s.cur >= 0 ? lines[s.cur]! : null;
  const b = s.next >= 0 ? lines[s.next]! : null;
  return (
    <View testID="lyrics-overlay" className="min-h-[96px] items-center justify-center gap-1 rounded-xl bg-black px-4 py-3">
      {a ? <LineView line={a} big t={t} /> : null}
      {b ? <LineView line={b} big={!a} t={null} /> : null}
      {!a && !b ? <Text className="text-xs text-slate-400">{lines.length ? '♪' : 'Chưa có lời — lấy / sửa lời trên bản web.'}</Text> : null}
    </View>
  );
}

function Sing({ it, onTake, startRef, headers }: {
  it: BeatItem; onTake: (t: BeatTake) => void; startRef: MutableRefObject<(() => void) | null>; headers: Record<string, string>;
}) {
  const id = it.id;
  const src = beatFileUrl(id, it.has_karaoke_audio ? 'karaoke_audio' : 'beat', { v: it.result?.at ?? '' });
  const player = useAudioPlayer({ uri: src, headers });
  const st = useAudioPlayerStatus(player);
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const rs = useAudioRecorderState(recorder, 250);
  const singer = useKaraoke((s) => s.singer);
  const setSinger = useKaraoke((s) => s.setSinger);
  const lyr = useBeatLyrics(id);
  const takeAct = useTakeAct(id);
  const rec = useRef<{ startAt: number } | null>(null);
  const [singing, setSinging] = useState(false);
  const [busy, setBusy] = useState(false);

  const stop = async (sendIt: boolean) => {
    const r = rec.current;
    if (!r) return;
    rec.current = null;
    setSinging(false);
    player.pause();
    const secs = recorder.currentTime;
    try { await recorder.stop(); } catch { /* already stopped */ }
    await setAudioModeAsync({ allowsRecording: false }).catch(() => {});
    if (!sendIt) return;
    if (secs < MIN_TAKE_S) { toast(`Hát ít nhất ${MIN_TAKE_S} giây rồi mới dừng.`, { type: 'warn' }); return; }
    const uri = recorder.uri;
    if (!uri) { toast('Không có bản thu.', { type: 'error' }); return; }
    try {
      const file = await readLocalFile(uri, `take-${Date.now()}.m4a`);
      const t = await takeAct.mutateAsync({ do: 'upload', file, name: file.name, start: r.startAt, singer: useKaraoke.getState().singer });
      onTake(t as BeatTake);
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    }
  };

  const start = async () => {
    if (rec.current || busy) return;
    setBusy(true);
    try {
      const perm = await requestRecordingPermissionsAsync();
      if (!perm.granted) { toast('Chưa cho phép dùng micro: mở Cài đặt của điện thoại → ứng dụng → Micro.', { type: 'error', ms: 8000 }); return; }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      if (st.didJustFinish || (st.duration > 0 && st.currentTime >= st.duration - 0.05)) await player.seekTo(0);
      rec.current = { startAt: player.currentTime };
      recorder.record();
      player.play();
      setSinging(true);
    } catch (e) {
      rec.current = null;
      toast(`Không mở được micro: ${(e as Error).message}`, { type: 'error', ms: 8000 });
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => { startRef.current = () => void start(); });

  // the song ended while singing → stop and score
  useEffect(() => {
    if (st.didJustFinish && rec.current) void stop(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the song ends
  }, [st.didJustFinish]);

  // leaving the page: drop the take
  useEffect(() => () => {
    if (!rec.current) return;
    rec.current = null;
    void recorder.stop().catch(() => {});
    void setAudioModeAsync({ allowsRecording: false }).catch(() => {});
  }, [recorder]);

  const setPitch = (pitch: boolean) => takeAct.mutate({ do: 'pitch', pitch }, {
    onSuccess: () => toast(pitch ? 'Sẽ chấm cả cao độ.' : 'Bài rap / nói: chỉ chấm nhịp và đủ bài. Bấm Chấm lại cho các lần cũ.', { type: 'success' }),
    onError: (e) => toast(e.message, { type: 'error' }),
  });

  const lines = lyr.data?.lyrics?.lines ?? [];
  const offset = Number(lyr.data?.lyrics?.offset_s ?? 0);
  const mmss = (s: number) => `${Math.floor((s || 0) / 60)}:${String(Math.floor((s || 0) % 60)).padStart(2, '0')}`;

  return (
    <View className="gap-3" testID="sing-native">
      <LyricsNow lines={lines} t={st.currentTime - offset} />
      <View className="flex-row items-center gap-2">
        <Text className="w-24 text-xs tabular-nums text-slate-500" testID="sing-time">{mmss(st.currentTime)} / {st.isLoaded ? mmss(st.duration) : '…'}</Text>
        <Range label="Tua (dừng hát trước khi tua)" value={st.currentTime} min={0} max={st.duration || 100} step={1}
          onChange={(v) => { if (!rec.current) void player.seekTo(v); }} />
      </View>
      <Text className="text-xs text-amber-600 dark:text-amber-400">🎧 Đeo tai nghe: loa ngoài lọt vào micro thì beat bị tính là giọng bạn. Muốn hát từ giữa bài: tua tới đó rồi bấm Bắt đầu.</Text>
      <Checkbox checked={it.karaoke?.pitch !== false} onChange={setPitch} testID="sing-pitch">Chấm cao độ (bỏ chọn cho bài rap / nói)</Checkbox>
      <View className="flex-row flex-wrap items-center gap-3">
        <View className="w-48"><Input value={singer} onChangeText={setSinger} maxLength={40} placeholder="🎤 Người hát — nhập tên" testID="singer" /></View>
        {singing ? (
          <>
            <Button kind="primary" icon={Square} label="Dừng & chấm điểm" onPress={() => void stop(true)} testID="sing-stop" />
            <Button label="Huỷ lần này" onPress={() => void stop(false)} testID="sing-cancel" />
            <Text className="font-mono text-sm text-slate-500" testID="sing-timer">● {duration(rs.durationMillis / 1000)}</Text>
          </>
        ) : <Button kind="danger" icon={Mic} label="Bắt đầu hát" busy={busy || takeAct.isPending} onPress={() => void start()} testID="sing-start" />}
      </View>
      <Text className="text-[11px] text-slate-500">Nghe lại giọng mình khi hát, đo độ trễ loa, sửa / canh lời: trên bản web của studio.</Text>
    </View>
  );
}

/** startRef: filled with "start singing" (the score dialog's Hát lại) */
export function SingPanel(p: { it: BeatItem; onTake: (t: BeatTake) => void; startRef: MutableRefObject<(() => void) | null> }) {
  const headers = useAuthHeaders();
  if (!headers) return <ActivityIndicator testID="sing-native" />;
  return <Sing key={p.it.id} {...p} headers={headers} />;
}
