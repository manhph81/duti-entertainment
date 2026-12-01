// Karaoke lyrics (beat/Lyrics.js): the bar under the stage (state, fetch from YouTube, edit, sync by hand, .lrc, early /
// late), the editor (LRC or plain text) and the tap sync (the song plays, Space = "this line starts now").
import { Captions, FileDown, MousePointerClick, Pencil } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { beatLyricsUrl } from '@/api/files';
import type { BeatLyrics } from '@/api/types';
import { download } from '@/components/media/Media';
import { Button, Dialog, Input, Range } from '@/components/ui';
import { lrcTime, lyricsState, offsetText, plainLines, toLrc } from '@/lib/beat';
import { duration } from '@/lib/format';

/** the stage's media, for the tap sync */
export interface MediaHandle {
  time: () => number;
  restart: () => void;
}

export function LyricsBar({ id, lyr, youtube, offset, onOffset, onFetch, onEdit, onTap, fetching }: {
  id: string; lyr: BeatLyrics | undefined; youtube: boolean; offset: number; onOffset: (v: number) => void;
  onFetch: () => void; onEdit: () => void; onTap: () => void; fetching: boolean;
}) {
  const ly = lyr?.lyrics ?? null;
  const making = !!lyr?.making;
  return (
    <View className="flex-row flex-wrap items-center gap-2" testID="lyrics-bar">
      <Text className={`text-xs ${ly ? 'text-slate-600 dark:text-slate-300' : 'text-amber-600 dark:text-amber-400'}`}>{lyricsState(ly, youtube, making)}</Text>
      {youtube ? <Button small icon={Captions} label={ly ? 'Lấy lại từ YouTube' : 'Lấy lời từ YouTube'} disabled={making} busy={fetching} onPress={onFetch} testID="lyrics-fetch" /> : null}
      <Button small icon={Pencil} label="Sửa lời" onPress={onEdit} testID="lyrics-edit" />
      <Button small icon={MousePointerClick} label="Canh lời bằng tay" hint="Vừa nghe vừa bấm phím Space mỗi khi bắt đầu câu" onPress={onTap} testID="lyrics-tap" />
      {ly ? (
        <>
          <Button small icon={FileDown} label=".lrc" onPress={() => download(beatLyricsUrl(id), 'lyrics.lrc')} />
          <View className="ml-auto min-w-56 flex-row items-center gap-1.5">
            <Text className="text-xs text-slate-500">Lời sớm</Text>
            <Range label="Lời chạy sớm hay trễ hơn tiếng hát thì kéo cho khớp" value={offset} min={-3} max={3} step={0.1} onChange={onOffset} testID="lyrics-offset" />
            <Text className="text-xs text-slate-500">trễ</Text>
            <Text className="w-12 font-mono text-xs text-slate-600 dark:text-slate-300">{offsetText(offset)}</Text>
          </View>
        </>
      ) : null}
    </View>
  );
}

export function LyricsEditor({ lyr, youtube, onSave, onTap, onClose }: {
  lyr: BeatLyrics | undefined; youtube: boolean; onSave: (v: string) => Promise<boolean>; onTap: (lines: string[]) => void; onClose: () => void;
}) {
  const [v, setV] = useState(lyr?.lrc || lyr?.text || '');
  const [saving, setSaving] = useState(false);
  return (
    <Dialog open onClose={onClose} title="Sửa lời karaoke" size="lg" testID="lyrics-editor"
      actions={(
        <>
          <Button label="Canh lời bằng tay" onPress={() => { onClose(); onTap(plainLines(v)); }} />
          <Button kind="primary" label="Lưu" busy={saving} testID="lyrics-save"
            onPress={() => { setSaving(true); void onSave(v).then((ok) => { setSaving(false); if (ok) onClose(); }); }} />
        </>
      )}>
      <View className="gap-2">
        <Text className="text-sm text-slate-600 dark:text-slate-300">
          Dán lời có thời gian dạng LRC ([01:05.32]Một tình yêu đã vỡ tan, tìm trên mạng hoặc tải từ bài khác), hoặc lời thường (không thời gian)
          {youtube ? ' rồi bấm Lưu: studio canh theo phụ đề tự động của YouTube' : ''}, hoặc bấm Canh lời bằng tay.
        </Text>
        <Input value={v} onChangeText={setV} multiline numberOfLines={16} autoCorrect={false} spellCheck={false} className="min-h-80 font-mono text-xs" testID="lyrics-text" />
      </View>
    </Dialog>
  );
}

/** the media clock, redrawn every frame while the dialog is open */
function useClock(media: MediaHandle) {
  const [t, setT] = useState(0);
  useEffect(() => {
    let raf = 0;
    const tick = () => { setT(media.time()); raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [media]);
  return t;
}

export function TapSync({ media, lines, onSave, onClose }: {
  media: MediaHandle; lines: string[]; onSave: (lrc: string) => Promise<boolean>; onClose: () => void;
}) {
  const [rows, setRows] = useState(() => lines.map((text) => ({ text, t: null as number | null })));
  const [at, setAt] = useState(0);
  const [saving, setSaving] = useState(false);
  const clock = useClock(media);
  const state = useRef({ rows, at });
  useEffect(() => { state.current = { rows, at }; });
  const mark = () => {
    const { rows: r, at: i } = state.current;
    if (i >= r.length) return;
    setRows(r.map((x, k) => (k === i ? { ...x, t: Math.max(0, media.time() - 0.15) } : x)));   // a tap comes a bit late
    setAt(i + 1);
  };
  const back = () => {
    const { rows: r, at: i } = state.current;
    if (i <= 0) return;
    setRows(r.map((x, k) => (k === i - 1 ? { ...x, t: null } : x)));
    setAt(i - 1);
  };
  const markRef = useRef(mark);
  useEffect(() => { markRef.current = mark; });
  useEffect(() => {                                       // web: Space = mark (not while typing)
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName ?? '';
      if (e.code === 'Space' && !/^(TEXTAREA|INPUT)$/.test(tag)) { e.preventDefault(); e.stopPropagation(); markRef.current(); }
    };
    globalThis.addEventListener?.('keydown', onKey, true);
    return () => globalThis.removeEventListener?.('keydown', onKey, true);
  }, []);
  return (
    <Dialog open onClose={onClose} title="Canh lời bằng tay" size="lg" testID="tap-sync"
      actions={(
        <>
          <Button label="Huỷ" onPress={onClose} />
          <Button kind="primary" label="Lưu" busy={saving} testID="tap-save"
            onPress={() => { setSaving(true); void onSave(toLrc(rows)).then((ok) => { setSaving(false); if (ok) onClose(); }); }} />
        </>
      )}>
      <View className="gap-3">
        <Text className="text-sm text-slate-600 dark:text-slate-300">
          Bấm Phát từ đầu, rồi mỗi khi ca sĩ bắt đầu một câu thì bấm Space (hoặc nút lớn). Bấm nhầm: Lùi 1 câu. Xong thì Lưu — từng chữ được chia đều trong câu, sửa thêm được ở Sửa lời.
        </Text>
        <View className="flex-row flex-wrap items-center gap-2">
          <Button label="▶ Phát từ đầu" onPress={() => { media.restart(); setAt(0); setRows(rows.map((r) => ({ ...r, t: null }))); }} testID="tap-play" />
          <Button kind="primary" label="Câu này bắt đầu (Space)" onPress={mark} testID="tap-mark" />
          <Button label="↶ Lùi 1 câu" onPress={back} testID="tap-back" />
          <Text className="font-mono text-xs text-slate-500">{duration(clock)}</Text>
        </View>
        <ScrollView className="max-h-96">
          {rows.map((r, i) => (
            <View key={i} className={`flex-row gap-3 rounded px-2 py-1 ${i === at ? 'bg-indigo-500/15' : ''}`}>
              <Text className={`w-16 font-mono text-xs ${r.t === null ? 'text-slate-400' : 'text-emerald-600 dark:text-emerald-400'}`}>{r.t === null ? '—' : lrcTime(r.t)}</Text>
              <Text className="flex-1 text-sm text-slate-800 dark:text-slate-200">{r.text}</Text>
            </View>
          ))}
        </ScrollView>
      </View>
    </Dialog>
  );
}
