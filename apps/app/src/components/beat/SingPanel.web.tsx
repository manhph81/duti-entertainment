// Web: the singing part of the karaoke page (Karaoke.js SingPage + mountSing): the karaoke video (or the beat on a
// black stage) with the lyrics over it, the lyrics bar, "Chấm cao độ", the monitor mixer, the singer, start / stop /
// cancel with the timer and the level meter. The recording goes to PUT /api/beat/<id>/takes; the page scores it.
// The mic works only on a secure page (127.0.0.1 or https): on http://<LAN IP> a file upload replaces it.
import { useQueryClient } from '@tanstack/react-query';
import { Film, Headphones, Maximize, Mic, Square, Timer, Upload } from 'lucide-react-native';
import { useEffect, useRef, useState, useSyncExternalStore, type MutableRefObject } from 'react';
import { Pressable, Text, View } from 'react-native';

import { beatFileUrl } from '@/api/files';
import type { BeatItem, BeatTake, LyricLine } from '@/api/types';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { Button, canPickFiles, Checkbox, FilePick, Input, Range, type PickedFile } from '@/components/ui';
import { isLrc, lineWords, lyricAt, plainLines, wordFill } from '@/lib/beat';
import { duration } from '@/lib/format';
import { extraDelay, latencyText } from '@/lib/karaoke';
import { canRecord, openMic, type Mic as MicT, type Recording } from '@/lib/karaokeAudio';
import { useBeatLyrics, useSaveLyrics, useTakeAct } from '@/queries/beat';
import { useStartTask } from '@/queries/events';
import { keys } from '@/queries/keys';
import { toast } from '@/stores/feedback';
import { useKaraoke } from '@/stores/karaoke';

import { LyricsBar, LyricsEditor, TapSync, type MediaHandle } from './Lyrics';

const SUNG = '#facc15';
const noop = () => () => {};
/** canRecord() is false while the page is built (no window) and the same on the first client paint (no hydration
 * mismatch); the real answer right after */
const useCanRecord = () => useSyncExternalStore(noop, canRecord, () => false);

function LineView({ line, big, t }: { line: LyricLine; big: boolean; t: number | null }) {
  const ws = lineWords(line);
  return (
    <div style={{ fontWeight: big ? 700 : 600, opacity: big ? 1 : 0.8, fontStyle: line.heard ? 'italic' : 'normal', lineHeight: 1.25,
      fontSize: big ? 'clamp(1.6rem,4.2vw,4.8rem)' : 'clamp(1.15rem,2.8vw,3rem)' }}>
      {ws.map((w, k) => {
        const p = t === null ? 0 : wordFill(w, t) * 100;
        return (
          <span key={k}>
            <span style={{ backgroundImage: `linear-gradient(90deg,${SUNG} ${p.toFixed(1)}%,#fff ${p.toFixed(1)}%)`, WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent' }}>{w.w}</span>
            {k < ws.length - 1 ? ' ' : ''}
          </span>
        );
      })}
    </div>
  );
}

/** the lyrics over the stage ← media time, every frame */
function Overlay({ media, lines, offset }: { media: MutableRefObject<HTMLMediaElement | null>; lines: LyricLine[]; offset: number }) {
  const [t, setT] = useState(0);
  useEffect(() => {
    let raf = 0;
    const tick = () => { setT((media.current?.currentTime ?? 0) - offset); raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [media, offset]);
  const s = lyricAt(lines, t);
  const a = s.cur >= 0 ? lines[s.cur]! : null;
  const b = s.next >= 0 ? lines[s.next]! : null;
  if (!a && !b) return null;
  return (
    <div style={{ display: 'inline-block', maxWidth: '100%', padding: '8px 16px', borderRadius: 12, background: 'rgba(0,0,0,0.55)' }}>
      {a ? <LineView line={a} big t={t} /> : null}
      {b ? <LineView line={b} big={!a} t={null} /> : null}
    </div>
  );
}

function Mixer({ mic, onTest, testing, singing, onMeasure, levelRef, micLine, latency }: {
  mic: boolean; onTest: () => void; testing: boolean; singing: boolean; onMeasure: () => void;
  levelRef: MutableRefObject<HTMLDivElement | null>; micLine: string; latency: string;
}) {
  const mix = useKaraoke((s) => s.mix);
  const setMix = useKaraoke((s) => s.setMix);
  const speakers = mix.out === 'speakers';
  return (
    <View className="gap-2 rounded-lg border border-slate-200 p-3 dark:border-slate-800" testID="mixer">
      {mic ? (
        <View className="flex-row flex-wrap items-center gap-3">
          <View className="flex-row overflow-hidden rounded-lg border border-slate-300 dark:border-slate-700">
            {([['headphones', '🎧 Tai nghe'], ['speakers', '🔊 Loa ngoài']] as const).map(([k, label]) => (
              <Pressable key={k} accessibilityRole="button" accessibilityState={{ selected: mix.out === k }} testID={`out-${k}`}
                onPress={() => setMix({ out: k })} className={`px-2.5 py-1 ${mix.out === k ? 'bg-indigo-600' : ''}`}>
                <Text className={`text-xs ${mix.out === k ? 'text-white' : 'text-slate-700 dark:text-slate-300'}`}>{label}</Text>
              </Pressable>
            ))}
          </View>
          <View className={speakers ? 'opacity-40' : ''}>
            <Checkbox checked={mix.monitor} onChange={(monitor) => { if (!speakers) setMix({ monitor }); }} testID="mix-monitor">Nghe giọng mình</Checkbox>
          </View>
          <Button small icon={Headphones} label={testing ? 'Tắt thử micro' : 'Thử micro'} disabled={singing} onPress={onTest} testID="mic-test"
            hint="Bật micro để nghe và chỉnh giọng / vang trước khi hát (không thu)" />
          <Checkbox checked={mix.auto} onChange={(auto) => setMix({ auto })}>Tự cân giọng</Checkbox>
          {speakers ? (
            <>
              <Button small icon={Timer} label="Đo độ trễ loa" disabled={singing} onPress={onMeasure} testID="mic-measure"
                hint="Phát 3 tiếng bíp ra loa, micro nghe lại → độ trễ thật của loa; lời trên màn hình chờ đúng chừng đó" />
              <Text className="text-xs text-slate-500">lời chờ loa: <Text className="font-bold">+{Math.round(mix.speakerDelay * 1000)} ms</Text></Text>
            </>
          ) : null}
          {latency ? <Text className="text-xs text-slate-500">{latency}</Text> : null}
          {micLine ? <Text className="text-xs text-slate-500" testID="mic-line">{micLine}</Text> : null}
        </View>
      ) : null}
      <View className="gap-2 sm:flex-row">
        {mic ? (
          <>
            <View className="flex-1 flex-row items-center gap-2"><Text className="w-10 text-xs text-slate-500">Giọng</Text>
              <Range label="Độ to giọng bạn trong tai nghe (thêm vào mức tự cân)" value={mix.voice} min={0} max={3} step={0.05} onChange={(voice) => setMix({ voice })} /></View>
            <View className="flex-1 flex-row items-center gap-2"><Text className="w-10 text-xs text-slate-500">Vang</Text>
              <Range label="Tiếng vang kiểu karaoke (chỉ để nghe, không thu vào bản chấm)" value={mix.echo} min={0} max={0.6} step={0.05} onChange={(echo) => setMix({ echo })} /></View>
          </>
        ) : null}
        <View className="flex-1 flex-row items-center gap-2"><Text className="w-10 text-xs text-slate-500">Nhạc</Text>
          <Range label="Độ to của nhạc / video karaoke" value={mix.music} min={0} max={1} step={0.05} onChange={(music) => setMix({ music })} testID="mix-music" /></View>
      </View>
      {mic ? (
        <div style={{ height: 8, borderRadius: 4, overflow: 'hidden', background: 'rgba(100,116,139,0.25)' }}>
          <div ref={levelRef} data-testid="mic-level" style={{ height: '100%', width: '0%', background: '#10b981', transition: 'width 75ms' }} />
        </div>
      ) : null}
    </View>
  );
}

function UploadTake({ onSend, busy }: { onSend: (file: PickedFile, start: number) => void; busy: boolean }) {
  const [file, setFile] = useState<PickedFile | null>(null);
  const [start, setStart] = useState('0');
  return (
    <View className="gap-2 rounded-lg border border-amber-500/40 p-3" testID="take-upload">
      <Text className="text-sm text-slate-700 dark:text-slate-200">
        Trình duyệt chỉ cho dùng micro trên trang an toàn: mở http://127.0.0.1:8080/ui/ trên máy chạy studio, hoặc địa chỉ https của tunnel.
        Đang mở bằng IP LAN (http) thì ghi âm bằng app khác rồi tải lên:
      </Text>
      {canPickFiles ? (
        <View className="flex-row flex-wrap items-end gap-2">
          <FilePick accept="audio/*,.webm,.ogg,.m4a,.mp4,.mp3,.wav" picked={file ? [file] : []} onPick={(f) => setFile(f[0] ?? null)} />
          <View className="w-32"><Input value={start} onChangeText={setStart} keyboardType="decimal-pad" placeholder="Bắt đầu từ giây" /></View>
          <Button small icon={Upload} label="Tải lên & chấm" busy={busy} onPress={() => { if (file) onSend(file, Number(start) || 0); else toast('Chọn file bản thu trước.', { type: 'warn' }); }} />
        </View>
      ) : null}
    </View>
  );
}

/** startRef: filled with "start singing" (the score dialog's Hát lại) */
export function SingPanel({ it, onTake, startRef }: { it: BeatItem; onTake: (t: BeatTake) => void; startRef: MutableRefObject<(() => void) | null> }) {
  const id = it.id;
  const mic = useCanRecord();
  const mix = useKaraoke((s) => s.mix);
  const setMix = useKaraoke((s) => s.setMix);
  const singer = useKaraoke((s) => s.singer);
  const setSinger = useKaraoke((s) => s.setSinger);
  const lyr = useBeatLyrics(id);
  const saveLyrics = useSaveLyrics(id);
  const startTask = useStartTask();
  const fetchTask = useRunTask();
  const takeAct = useTakeAct(id);
  const qc = useQueryClient();

  const media = useRef<HTMLMediaElement | null>(null);
  const stage = useRef<HTMLDivElement | null>(null);
  const levelRef = useRef<HTMLDivElement | null>(null);
  const timerRef = useRef<HTMLSpanElement | null>(null);
  const micRef = useRef<MicT | null>(null);
  const recRef = useRef<{ rec: Recording; startAt: number; t0: number } | null>(null);
  const [testing, setTesting] = useState(false);
  const [singing, setSinging] = useState(false);
  const [micLine, setMicLine] = useState('');
  const [latency, setLatency] = useState('');
  const [offsetDraft, setOffsetDraft] = useState<number | null>(null);
  const [dialog, setDialog] = useState<null | { kind: 'edit' } | { kind: 'tap'; lines: string[] }>(null);
  const saveOffset = useRef<ReturnType<typeof setTimeout> | null>(null);

  const offset = offsetDraft ?? Number(lyr.data?.lyrics?.offset_s ?? 0);
  const youtube = it.source?.kind === 'youtube';
  const isLink = youtube || it.source?.kind === 'facebook';
  const v = it.result?.at ?? '';

  // the mix follows the sliders (music volume, monitor gains)
  useEffect(() => {
    if (media.current) media.current.volume = mix.music;
    micRef.current?.apply(mix);
    setLatency(micRef.current ? latencyText(micRef.current.latency() * 1000, mix.out) : '');
  }, [mix]);

  const closeMic = () => {
    micRef.current?.close();
    micRef.current = null;
    setTesting(false);
    setMicLine('');
  };

  const ensureMic = async (): Promise<MicT | null> => {
    if (micRef.current) return micRef.current;
    try {
      const m = await openMic(useKaraoke.getState().mix, {
        level: (pct) => { if (levelRef.current) levelRef.current.style.width = `${pct.toFixed(0)}%`; },
        text: setMicLine,
        howl: () => {
          setMix({ monitor: false });
          toast('Micro bị rú (tiếng loa lọt vào micro) — đã tắt Nghe giọng mình. Đeo tai nghe hoặc chọn 🔊 Loa ngoài.', { type: 'warn', ms: 9000 });
        },
      });
      micRef.current = m;
      setLatency(latencyText(m.latency() * 1000, m.out));
      return m;
    } catch (e) {
      toast(`Không mở được micro: ${(e as Error).message}`, { type: 'error', ms: 8000 });
      return null;
    }
  };

  // headphones ↔ speakers: echo cancelling is chosen when the mic opens → reopen it if it is open (not while singing)
  useEffect(() => {
    const m = micRef.current;
    if (!m || m.out === mix.out) return;
    if (recRef.current) { toast('Áp dụng từ lần hát sau.', { type: 'info' }); return; }
    const wasTesting = testing;
    m.close();
    micRef.current = null;
    if (wasTesting) void ensureMic();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the output changes
  }, [mix.out]);

  const toggleTest = async () => {
    if (recRef.current) return;
    if (testing) { closeMic(); return; }
    if (await ensureMic()) setTesting(true);
  };

  const measure = async () => {
    if (recRef.current) return;
    const m = await ensureMic();
    if (!m) return;
    toast('Đang đo: giữ yên lặng 3 giây, để micro nghe được loa…', { type: 'info', ms: 3500 });
    const rt = await m.measure().catch(() => null);
    if (!testing) closeMic();
    if (rt === null) { toast('Micro không nghe thấy tiếng bíp — tăng âm lượng loa, để micro gần loa, rồi đo lại.', { type: 'warn', ms: 8000 }); return; }
    const extra = extraDelay(rt, m.latency());
    setMix({ speakerDelay: extra });
    toast(`Loa trễ ~${Math.round(rt * 1000)} ms (vòng loa → micro) · lời chờ thêm ${Math.round(extra * 1000)} ms.`, { type: 'success', ms: 8000 });
  };

  const send = async (file: PickedFile, startAt: number) => {
    try {
      const t = await takeAct.mutateAsync({ do: 'upload', file, name: file.name, start: startAt, singer: useKaraoke.getState().singer });
      onTake(t as BeatTake);
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    }
  };

  const stop = async (sendIt: boolean) => {
    const r = recRef.current;
    if (!r) return;
    recRef.current = null;
    const el = media.current;
    el?.pause();
    if (el) el.onended = null;
    setSinging(false);
    if (timerRef.current) timerRef.current.textContent = '';
    const file = await r.rec.stop(sendIt);
    closeMic();                                            // done singing: the mic is off (start ended the test)
    if (!file) return;
    if ((performance.now() - r.t0) / 1000 < 2) { toast('Hát ít nhất 2 giây rồi mới dừng.', { type: 'warn' }); return; }
    void send(file, r.startAt);
  };

  const start = async () => {
    const el = media.current;
    if (!el || recRef.current) return;
    const m = await ensureMic();
    if (!m) return;
    setTesting(false);                                     // singing ends "Thử micro": the mic closes when you stop
    if (el.ended) el.currentTime = 0;
    recRef.current = { rec: m.record(), startAt: el.currentTime, t0: performance.now() };
    setSinging(true);
    el.onended = () => void stop(true);
    try { await el.play(); } catch { /* the user can press play */ }
  };
  useEffect(() => { startRef.current = () => void start(); });

  // the timer while singing (DOM text, no re-render)
  useEffect(() => {
    if (!singing) return undefined;
    let raf = 0;
    const tick = () => {
      const r = recRef.current;
      if (r && timerRef.current) timerRef.current.textContent = `● ${duration((performance.now() - r.t0) / 1000)}`;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [singing]);

  // leaving the page: drop the take, close the mic
  useEffect(() => () => {
    const r = recRef.current;
    recRef.current = null;
    void r?.rec.stop(false);
    micRef.current?.close();
    if (saveOffset.current) clearTimeout(saveOffset.current);
  }, []);

  const setPitch = (pitch: boolean) => takeAct.mutate({ do: 'pitch', pitch }, {
    onSuccess: () => toast(pitch ? 'Sẽ chấm cả cao độ.' : 'Bài rap / nói: chỉ chấm nhịp và đủ bài. Bấm Chấm lại cho các lần cũ.', { type: 'success' }),
    onError: (e) => toast(e.message, { type: 'error' }),
  });

  const onOffset = (o: number) => {
    setOffsetDraft(o);
    if (saveOffset.current) clearTimeout(saveOffset.current);
    saveOffset.current = setTimeout(() => saveLyrics.mutate({ offset_s: o }, { onError: (e) => toast(e.message, { type: 'error' }) }), 600);
  };

  const fetchLyrics = async () => {
    try {
      await startTask.mutateAsync({ kind: 'beat_lyrics', params: { id } });
      await qc.invalidateQueries({ queryKey: keys.beat.lyrics(id) });
    } catch (e) { toast((e as Error).message, { type: 'error' }); }
  };

  const handle: MediaHandle = {
    time: () => media.current?.currentTime ?? 0,
    restart: () => { const el = media.current; if (el) { el.currentTime = 0; void el.play().catch(() => {}); } },
  };

  const tap = (lines?: string[] | null) => {
    const ls = lines?.length ? lines : (lyr.data?.lyrics?.lines ?? []).map((l) => l.text);
    if (!media.current || !ls.length) { toast('Dán lời vào Sửa lời trước (lời thường, mỗi câu một dòng).', { type: 'warn' }); return; }
    setDialog({ kind: 'tap', lines: ls });
  };

  const saveText = async (value: string): Promise<boolean> => {
    const val = String(value || '');
    try {
      if (isLrc(val)) {
        await saveLyrics.mutateAsync({ lrc: val });
        toast('Đã lưu lời.', { type: 'success' });
      } else {
        await saveLyrics.mutateAsync({ text: val });
        if (youtube && val.trim()) {
          await startTask.mutateAsync({ kind: 'beat_lyrics', params: { id } });
          toast('Đã lưu lời, đang canh theo phụ đề YouTube…', { type: 'success' });
        } else if (val.trim()) {
          toast('Lời chưa có thời gian: canh lời bằng tay.', { type: 'info' });
          setTimeout(() => tap(plainLines(val)), 0);
        }
      }
      await qc.invalidateQueries({ queryKey: keys.beat.lyrics(id) });
      return true;
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
      return false;
    }
  };

  const lines = lyr.data?.lyrics?.lines ?? [];
  const lyricsOffset = offset + (mix.out === 'speakers' ? mix.speakerDelay : 0);   // speakers: wait for the speaker too
  const overlay = (
    <>
      <div style={{ pointerEvents: 'none', position: 'absolute', left: 0, right: 0, bottom: '8%', padding: '0 12px', textAlign: 'center', color: '#fff' }} data-testid="lyrics-overlay">
        <Overlay media={media} lines={lines} offset={lyricsOffset} />
      </div>
      <button type="button" title="Toàn màn hình (cả lời)" onClick={() => { if (document.fullscreenElement) void document.exitFullscreen?.(); else void stage.current?.requestFullscreen?.().catch(() => {}); }}
        style={{ position: 'absolute', top: 8, right: 8, padding: 6, borderRadius: 8, background: 'rgba(0,0,0,0.5)', border: 0, cursor: 'pointer', lineHeight: 0 }}>
        <Maximize size={16} color="#fff" />
      </button>
    </>
  );

  return (
    <View className="gap-3">
      {it.has_karaoke ? (
        <div ref={stage} style={{ position: 'relative', borderRadius: 12, overflow: 'hidden', background: '#000' }}>
          <video ref={(el) => { media.current = el; }} src={beatFileUrl(id, 'karaoke', { v })} controls playsInline preload="metadata"
            controlsList="nofullscreen" disablePictureInPicture data-testid="sing-media" style={{ width: '100%', maxHeight: '70vh', display: 'block', margin: '0 auto' }} />
          {overlay}
        </div>
      ) : (
        <>
          <div ref={stage} style={{ position: 'relative', borderRadius: 12, overflow: 'hidden', background: 'linear-gradient(#111827,#000)', aspectRatio: '16 / 9' }}>{overlay}</div>
          <audio ref={(el) => { media.current = el; }} src={beatFileUrl(id, it.has_karaoke_audio ? 'karaoke_audio' : 'beat', { v })} controls preload="metadata"
            data-testid="sing-media" style={{ width: '100%' }} />
          {isLink ? (
            <View className="flex-row flex-wrap items-center gap-2 rounded-lg border border-amber-500/40 p-2">
              <Text className="text-xs text-slate-700 dark:text-slate-200">🎬 Chưa có video gốc: đang hát theo beat trên màn hình đen.</Text>
              <Button small kind="primary" icon={Film} label="Lấy video gốc" busy={fetchTask.pending} hint="Tải video từ YouTube, ghép video karaoke (hình gốc + beat) và lấy lời"
                onPress={() => void fetchTask.run('beat_fetch', { id, video: '1' })} />
            </View>
          ) : <Text className="text-xs text-slate-500">Bài tải file lên: không có video, lời chạy trên màn hình đen.</Text>}
        </>
      )}
      <LyricsBar id={id} lyr={lyr.data} youtube={youtube} offset={offset} onOffset={onOffset} fetching={startTask.isPending}
        onFetch={() => void fetchLyrics()} onEdit={() => setDialog({ kind: 'edit' })} onTap={() => tap(lyr.data?.text ? plainLines(lyr.data.text) : null)} />
      <Text className="text-xs text-amber-600 dark:text-amber-400">🎧 Đeo tai nghe: loa ngoài lọt vào micro thì beat bị tính là giọng bạn. Muốn hát từ giữa bài: tua tới đó rồi bấm Bắt đầu.</Text>
      <Checkbox checked={it.karaoke?.pitch !== false} onChange={setPitch} testID="sing-pitch">Chấm cao độ (bỏ chọn cho bài rap / nói)</Checkbox>
      <Mixer mic={mic} testing={testing} singing={singing} onTest={() => void toggleTest()} onMeasure={() => void measure()} levelRef={levelRef} micLine={micLine} latency={latency} />
      {mic ? (
        <View className="flex-row flex-wrap items-center gap-3">
          <View className="w-48"><Input value={singer} onChangeText={setSinger} maxLength={40} placeholder="🎤 Người hát — nhập tên" testID="singer" /></View>
          {singing ? (
            <>
              <Button kind="primary" icon={Square} label="Dừng & chấm điểm" onPress={() => void stop(true)} testID="sing-stop" />
              <Button label="Huỷ lần này" onPress={() => void stop(false)} testID="sing-cancel" />
            </>
          ) : <Button kind="danger" icon={Mic} label="Bắt đầu hát" onPress={() => void start()} testID="sing-start" />}
          <span ref={timerRef} style={{ fontFamily: 'monospace', fontSize: 14, color: '#64748b' }} />
        </View>
      ) : (
        <>
          <View className="w-48"><Input value={singer} onChangeText={setSinger} maxLength={40} placeholder="🎤 Người hát — nhập tên" /></View>
          <UploadTake busy={takeAct.isPending} onSend={(f, s) => void send(f, s)} />
        </>
      )}
      {dialog?.kind === 'edit' ? <LyricsEditor lyr={lyr.data} youtube={youtube} onSave={saveText} onTap={(ls) => tap(ls)} onClose={() => setDialog(null)} /> : null}
      {dialog?.kind === 'tap' ? (
        <TapSync media={handle} lines={dialog.lines} onClose={() => setDialog(null)}
          onSave={async (lrc) => { if (!lrc.trim()) { toast('Chưa canh câu nào.', { type: 'warn' }); return false; } return saveText(lrc); }} />
      ) : null}
    </View>
  );
}
