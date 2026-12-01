// Small dialogs of a job page: the job's channel (JobDrawer.js changeChannel: Brief done → ask, then redo Research →
// Caption) and the library music pick of a runner job (panels.js MusicPicker: choose / stop the AI music).
import { useQuery } from '@tanstack/react-query';
import { Music, Square } from 'lucide-react-native';
import { useState, type ReactNode } from 'react';
import { Pressable, Text, View } from 'react-native';

import { musicFileUrl } from '@/api/files';
import { suggestMusic } from '@/api/library';
import type { JobDetail } from '@/api/types';
import { AudioView } from '@/components/media/Media';
import { Button, Dialog, Input, Label, Select } from '@/components/ui';
import { ready } from '@/lib/channel';
import { duration } from '@/lib/format';
import { suggestFields, suggestText } from '@/lib/music';
import { useSetJobChannel } from '@/queries/jobs';
import { keys } from '@/queries/keys';
import { useChannels, useMusic } from '@/queries/library';
import { confirm, toast } from '@/stores/feedback';

import type { JobOps } from './StepPanel';

export function ChannelDialog({ d, onClose }: { d: JobDetail; onClose: () => void }) {
  const channels = useChannels();
  const set = useSetJobChannel(d.card.id);
  const [cid, setCid] = useState(d.card.channel ?? '');
  const def = channels.data?.default;
  const options = [
    { value: '', label: `Kênh mặc định${def ? ` (${def})` : ''}` },
    ...(channels.data?.channels ?? []).filter(ready).map((c) => ({ value: c.id, label: `${c.name || c.id} · ${c.id}` })),
  ];
  const send = async (redo: boolean) => {
    try {
      const r = await set.mutateAsync({ channel: cid || null, redo });
      toast(r.reply, { type: 'success', ms: 6000 });
      onClose();
    } catch (e) {
      const msg = (e as Error).message;
      if (!redo && /Xác nhận/.test(msg)) {
        if (await confirm({ title: 'Đổi kênh và làm lại?', confirmLabel: 'Đổi & làm lại', danger: true, text: msg })) await send(true);
        return;
      }
      toast(msg, { type: 'error', ms: 8000 });
    }
  };
  return (
    <Dialog open onClose={onClose} title={`Kênh của job #${d.card.id}`} size="sm" testID="job-channel"
      actions={<><Button label="Thôi" onPress={onClose} /><Button kind="primary" label="Lưu" busy={set.isPending} onPress={() => void send(false)} testID="job-channel-save" /></>}>
      <Label text="Kênh">
        <Select value={cid} options={options} onChange={setCid} label="Kênh" placeholder={channels.isPending ? 'Đang tải…' : 'Chọn…'} testID="job-channel-pick" />
      </Label>
      {d.card.series ? <Text className="text-xs text-slate-500">Tập của series: chọn kênh ở đây chỉ đổi riêng tập này.</Text> : null}
      <Text className="text-xs text-slate-500">Brief chưa xong: đổi ngay. Brief đã xong: hỏi lại, rồi làm lại từ Research tới Caption.</Text>
    </Dialog>
  );
}

function TrackRow({ value, label, track, onPick, children }: {
  value: string; label: string; track: string; onPick: (v: string) => void; children?: ReactNode;
}) {
  return (
    <View className="gap-1 border-b border-slate-100 px-2.5 py-2 dark:border-slate-800">
      <Pressable accessibilityRole="radio" accessibilityState={{ checked: track === value }} onPress={() => onPick(value)} className="flex-row items-center gap-2">
        <Text className="text-sm text-indigo-600">{track === value ? '◉' : '○'}</Text>
        <Text numberOfLines={1} className="min-w-0 flex-1 text-sm text-slate-800 dark:text-slate-100">{label}</Text>
        {children}
      </Pressable>
      {value ? <AudioView src={musicFileUrl(value)} /> : null}
    </View>
  );
}

/** "Chọn nhạc" / "Dừng nhạc AI → chọn bài thư viện" of a job whose music can be picked (d.music_pick) */
export function MusicPickDialog({ d, ops, onClose }: { d: JobDetail; ops: JobOps; onClose: () => void }) {
  const mp = d.music_pick!;
  const sw = mp.mode === 'switch';
  const need = mp.need_s ?? null;
  const music = useMusic();
  const lib = music.data ?? [];
  const [picked, setPicked] = useState<string | null>(null);       // null = the default (switch: best fit · choose: first track)
  const track = picked ?? (sw ? '' : lib[0]?.name ?? '');
  const [typed, setTyped] = useState<{ track: string; start?: string; length?: string }>({ track: '' });
  const sg = useQuery({
    queryKey: [...keys.library.music, 'suggest', d.card.id, track], queryFn: () => suggestMusic(d.card.id, track),
    enabled: !!track, retry: false, staleTime: 60_000,
  });
  const mine = typed.track === track ? typed : { track };
  const fromSg = sg.data ? suggestFields(sg.data) : { start: '', length: '' };
  const start = mine.start ?? fromSg.start;
  const length = mine.length ?? fromSg.length;
  const fit = (s?: number | null) => (!need || !s ? null : s + 0.5 >= need
    ? <Text className="text-[11px] text-emerald-600 dark:text-emerald-400">đủ dài</Text>
    : <Text className="text-[11px] text-amber-600 dark:text-amber-400">ngắn hơn video ~{Math.round(need - s)}s · tự lặp lại</Text>);
  const submit = async () => {
    if (!sw && !track) { toast('Chọn 1 bài trước đã.', { type: 'warn' }); return; }
    const len = length.trim().replace(/s$/, '');
    await ops.act({ action: sw ? 'music_switch' : 'music', pick: 'track', track, ...(start.trim() ? { start: start.trim() } : {}), ...(len ? { length: len } : {}) });
    onClose();
  };
  const row = { track, onPick: setPicked };
  return (
    <Dialog open onClose={onClose} size="lg" testID="music-pick" title={sw ? `Dừng nhạc AI · #${d.card.id}` : `${d.files?.music ? 'Đổi' : 'Chọn'} nhạc · #${d.card.id}`}
      actions={(
        <>
          <Button label="Thôi" onPress={onClose} />
          <Button kind="primary" icon={sw ? Square : Music} label={sw ? 'Dừng nhạc AI → dùng bài này' : 'Dùng bài này'} busy={ops.acting} onPress={() => void submit()} testID="music-pick-go" />
        </>
      )}>
      {sw ? <Text className="text-sm text-slate-600 dark:text-slate-300">🤖 ACE-Step tạo nhạc trên máy GPU nhỏ có thể rất lâu. Dừng và dùng nhạc thư viện: giọng đọc + ảnh đã làm giữ nguyên, chỉ làm lại phần nhạc.</Text> : null}
      {!music.isPending && !lib.length ? <Text className="text-xs text-amber-600 dark:text-amber-400">Thư viện nhạc trống — thêm bài ở trang Thư viện nhạc.</Text> : (
        <>
          <Text className="text-xs text-slate-500">Chọn bài{need ? ` — video cần ~${Math.round(need)}s nhạc` : ''}. Chọn bài là có gợi ý đoạn cắt, sửa được.</Text>
          <View className="rounded-lg border border-slate-200 dark:border-slate-800">
            {sw ? <TrackRow {...row} value="" label="Tự chọn bài hợp nhất + đoạn cắt" /> : null}
            {lib.map((m) => (
              <TrackRow {...row} key={m.name} value={m.name} label={m.name}>
                <Text className="text-[11px] text-slate-500">{m.duration_s ? duration(m.duration_s) : ''}</Text>
                {fit(m.duration_s)}
              </TrackRow>
            ))}
          </View>
          <View className="flex-row flex-wrap items-center gap-3">
            <Text className="text-sm text-slate-600 dark:text-slate-300">Từ</Text>
            <Input className="w-24" value={start} placeholder="0:30" maxLength={10} onChangeText={(t) => setTyped({ ...mine, start: t })} />
            <Text className="text-sm text-slate-600 dark:text-slate-300">dài</Text>
            <Input className="w-24" value={length} placeholder={need ? `${Math.round(need)}s` : ''} maxLength={10} onChangeText={(t) => setTyped({ ...mine, length: t })} />
          </View>
          <Text className="text-[11px] text-slate-500">
            {!track ? 'tự chọn bài + đoạn khi làm nhạc' : sg.isPending ? 'đang tìm đoạn hay nhất…' : sg.isError ? sg.error.message : sg.data ? `gợi ý ${suggestText(sg.data)}` : ''}
          </Text>
          {!sw && d.files?.music ? <Text className="text-[11px] text-slate-500">Video đã làm: mở lại job, chỉ làm lại nhạc (giọng + ảnh giữ nguyên), rồi dựng + render lại.</Text> : null}
        </>
      )}
    </Dialog>
  );
}
