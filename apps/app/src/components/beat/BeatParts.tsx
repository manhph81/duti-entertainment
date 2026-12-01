// Tách beat (BeatView.js): the install card, "Thêm bài" (file / YouTube link), one song with its players, versions and
// buttons. Downloading / separating are background tasks (beat_fetch / beat_split) shown in the task log window.
import { useRouter } from 'expo-router';
import { AudioWaveform, BookAudio, Check, Download, FileDown, Film, Mic, MicVocal, Music, Trash2, Upload } from 'lucide-react-native';
import { useState } from 'react';
import { Linking, Text, View } from 'react-native';

import { beatFileUrl } from '@/api/files';
import type { BeatItem, BeatList, BeatSeparator } from '@/api/types';
import { AudioView, VideoView, download } from '@/components/media/Media';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { Button, canPickFiles, Checkbox, Command, Dialog, FilePick, Input, Label, Select, type PickedFile } from '@/components/ui';
import {
  BEAT_ACCEPT, isHttp, linkAction, modelOptions, optParams, optsOf, scoreTone, separatorsOf, stateLine, versionFlags, versionKeys, type LinkThen,
  type SplitOpts,
} from '@/lib/beat';
import { beatUsable } from '@/lib/dub';
import { bytes, duration, timeAgo } from '@/lib/format';
import { useBeatAct } from '@/queries/beat';
import { useTaskOff } from '@/queries/system';
import { confirm, toast } from '@/stores/feedback';

export const SCORE_TEXT = { none: 'text-slate-400', good: 'text-emerald-600 dark:text-emerald-400', mid: 'text-amber-600 dark:text-amber-400', bad: 'text-red-600 dark:text-red-400' };
const STATE_TEXT = { busy: 'text-amber-600 dark:text-amber-400', muted: 'text-slate-500', ok: 'text-emerald-600 dark:text-emerald-400' };

const ago = (iso: string) => timeAgo(Date.parse(iso) / 1000) || iso;

/** model + crowd / denoise of a separation */
export function Options({ value, onChange, seps }: { value: SplitOpts; onChange: (o: SplitOpts) => void; seps: BeatSeparator[] }) {
  return (
    <View className="flex-row flex-wrap items-center gap-3">
      <View className="min-w-56"><Select label="Model bỏ lời" value={value.model} options={modelOptions(seps)} onChange={(model) => onChange({ ...value, model })} /></View>
      <Checkbox checked={value.crowd} onChange={(crowd) => onChange({ ...value, crowd })}>Bỏ vỗ tay / đám đông</Checkbox>
      <Checkbox checked={value.denoise} onChange={(denoise) => onChange({ ...value, denoise })}>Giảm tạp âm</Checkbox>
    </View>
  );
}

export function InstallCard({ data }: { data: BeatList }) {
  const task = useRunTask();
  if (data.status.installed) return null;
  return (
    <View testID="beat-install" className="gap-2 rounded-xl border border-amber-500/40 bg-amber-500/5 p-4">
      <Text className="font-semibold text-slate-900 dark:text-slate-100">Cài công cụ tách beat (1 lần)</Text>
      <Text className="text-sm text-slate-600 dark:text-slate-300">
        Tách bằng Demucs chạy ngay trên máy này, không gửi nhạc đi đâu. Lần đầu tải khoảng 3 GB (thư viện + model), mất vài phút. Cài xong thì tải lại trang này.
      </Text>
      {data.installing ? <Text className="text-amber-600 dark:text-amber-400">⏳ Đang cài…</Text> : (
        <Button kind="primary" icon={Download} label="Cài công cụ tách beat" busy={task.pending} testID="beat-install-run"
          onPress={() => void task.run('beat_install', {}, { title: 'Cài công cụ tách beat?', text: 'Tải khoảng 3 GB (audio-separator, PyTorch, model Demucs, yt-dlp) vào models/ của studio. Vài phút.' })} />
      )}
      <Command cmd="./scripts/beat.sh install" />
    </View>
  );
}

export function AddForms({ data }: { data: BeatList | undefined }) {
  const st = data?.status ?? {};
  const [file, setFile] = useState<PickedFile | null>(null);
  const [link, setLink] = useState('');
  const [opts, setOpts] = useState<SplitOpts>(optsOf(null));
  const act = useBeatAct();
  const task = useRunTask();
  const maxMb = st.max_mb ?? 50;

  const upload = () => {
    if (!file) { toast('Chọn file nhạc trước.', { type: 'warn' }); return; }
    if (file.size > maxMb * 1024 * 1024) { toast(`File lớn hơn ${maxMb} MB.`, { type: 'warn' }); return; }
    act.mutate({ do: 'upload', file, name: file.name }, {
      onSuccess: (it) => { toast(`Đã thêm “${(it as BeatItem).title}”. Bấm Tách beat.`, { type: 'success', ms: 5000 }); setFile(null); },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  const fromLink = (then: LinkThen) => {
    if (!link.trim()) { toast('Dán link YouTube hoặc Facebook Reel trước.', { type: 'warn' }); return; }
    act.mutate({ do: 'link', link: link.trim() }, {
      onSuccess: (r) => {
        const a = linkAction(r as BeatItem, then, opts);
        if ('task' in a) void task.run(a.task[0], a.task[1]);
        else toast(a.info, { type: a.warn ? 'warn' : 'info' });
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  return (
    <View className="gap-4">
      {canPickFiles ? (
        <View className="gap-3 md:flex-row md:items-end">
          <View className="min-w-0 md:flex-1">
            <Label text={`File nhạc (mp3, m4a, wav, aac, flac, ogg · ≤ ${maxMb} MB · ≤ ${st.max_minutes ?? 15} phút)`}>
              <FilePick accept={BEAT_ACCEPT} picked={file ? [file] : []} onPick={(f) => setFile(f[0] ?? null)} testID="beat-file" />
            </Label>
          </View>
          <Button kind="primary" icon={Upload} label="Tải lên" busy={act.isPending} onPress={upload} testID="beat-upload" />
        </View>
      ) : null}
      <View className="gap-2">
        <Label text="Hoặc dán link YouTube / Facebook Reel (1 video, không phải playlist)">
          <Input value={link} onChangeText={setLink} maxLength={300} placeholder="https://youtu.be/… · https://www.facebook.com/reel/…" testID="beat-link" />
        </Label>
        <View className="flex-row flex-wrap items-center gap-2">
          <Button small icon={Download} label="Lấy nhạc" busy={act.isPending} onPress={() => fromLink('')} testID="beat-link-fetch" />
          <Button small icon={AudioWaveform} label="Lấy nhạc + tách beat" busy={act.isPending} onPress={() => fromLink('split')} testID="beat-link-split" />
          <Button kind="primary" icon={MicVocal} label="Lấy video + tách beat (karaoke)" busy={act.isPending} onPress={() => fromLink('karaoke')}
            hint="Tải video gốc, tách beat, ghép video karaoke (hình gốc + beat) để hát và chấm điểm" testID="beat-link-karaoke" />
        </View>
        <Options value={opts} onChange={setOpts} seps={separatorsOf(st.separators)} />
        <Text className="text-[11px] text-slate-500">
          Chỉ dùng cho video bạn có quyền: video của bạn, Creative Commons, nhạc đã mua giấy phép. Điều khoản YouTube không cho tải video của người khác,
          và beat tách từ bài hát của người khác vẫn thuộc về tác giả (đăng lên dễ bị Content ID chặn).
        </Text>
      </View>
    </View>
  );
}

function Player({ label, src }: { label: string; src: string }) {
  return (
    <View className="min-w-0 gap-0.5 md:flex-1">
      <Text className="text-[11px] text-slate-500">{label}</Text>
      <AudioView src={src} />
    </View>
  );
}

/** every model this song was separated with: listen to each, pick the one to use */
function Versions({ it, seps }: { it: BeatItem; seps: BeatSeparator[] }) {
  const act = useBeatAct();
  const ks = versionKeys(it, seps);
  if (!ks.length) return null;
  if (ks.length === 1) {
    return <Text className="text-[11px] text-slate-500">Bản đang dùng: {it.versions![ks[0]!]!.label}. Muốn so sánh: chọn model khác ở ô Model rồi bấm Tách lại — bản cũ vẫn được giữ.</Text>;
  }
  return (
    <View className="gap-2 rounded-lg border border-slate-200 p-2 dark:border-slate-800">
      <Text className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">So sánh các bản tách ({ks.length})</Text>
      {ks.map((k) => {
        const x = it.versions![k]!;
        const on = it.active_version === k;
        const f = versionFlags(x);
        return (
          <View key={k} testID={`version-${k}`} className={`gap-2 md:flex-row md:items-center ${on ? 'rounded-md bg-emerald-500/5' : ''}`}>
            <View className="md:w-44">
              <Text className="text-sm font-semibold text-slate-900 dark:text-slate-100">{x.label}{on ? <Text className="text-[11px] font-normal text-emerald-600 dark:text-emerald-400"> ✓ đang dùng</Text> : null}</Text>
              <Text className="text-[11px] text-slate-500">{x.at ? ago(x.at) : ''}{x.seconds ? ` · ${Math.round(x.seconds)} giây` : ''}{f ? ` · ${f}` : ''}</Text>
            </View>
            <Player label="Beat" src={beatFileUrl(it.id, 'beat', { version: k, v: x.at })} />
            <Player label="Phần đã bỏ" src={beatFileUrl(it.id, 'removed', { version: k, v: x.at })} />
            {on ? null : (
              <Button small icon={Check} label="Dùng bản này" disabled={it.busy} busy={act.isPending} testID={`use-version-${k}`}
                hint="Dùng bản này làm beat (video karaoke làm lại, các lần chấm sau so với giọng gốc của bản này)"
                onPress={() => act.mutate({ do: 'version', id: it.id, model: k }, {
                  onSuccess: (r) => toast(`Đang dùng bản ${(r as BeatItem).result?.label ?? k}. Video karaoke đã làm lại.`, { type: 'success' }),
                  onError: (e) => toast(e.message, { type: 'error' }),
                })} />
            )}
          </View>
        );
      })}
    </View>
  );
}

function LibraryDialog({ it, onClose }: { it: BeatItem | null; onClose: () => void }) {
  const [note, setNote] = useState('');
  const act = useBeatAct();
  return (
    <Dialog open={!!it} onClose={onClose} title={`Đưa beat vào thư viện nhạc · ${it?.title ?? ''}`} testID="beat-library-dialog"
      actions={(
        <>
          <Button label="Huỷ" onPress={onClose} />
          <Button kind="primary" label="Đưa vào thư viện" busy={act.isPending} testID="beat-library-save"
            onPress={() => it && act.mutate({ do: 'library', id: it.id, note }, {
              onSuccess: (r) => { toast(`Đã thêm “${(r as { name: string }).name}” vào Thư viện nhạc.`, { type: 'success', ms: 6000 }); onClose(); },
              onError: (e) => toast(e.message, { type: 'error' }),
            })} />
        </>
      )}>
      <View className="gap-2">
        <Text className="text-sm text-slate-600 dark:text-slate-300">
          Chép beat.mp3 vào thư viện nhạc, kèm ghi chú nguồn. Không tự ghi giấy phép: nếu bài gốc của người khác, lúc đăng video phải điền giấy phép.
        </Text>
        <Input value={note} onChangeText={setNote} multiline numberOfLines={3} maxLength={1500} placeholder="Ghi chú thêm (tác giả, giấy phép…)" className="min-h-20" />
      </View>
    </Dialog>
  );
}

export function BeatRow({ it, seps }: { it: BeatItem; seps: BeatSeparator[] }) {
  const router = useRouter();
  const task = useRunTask();
  const act = useBeatAct();
  const [opts, setOpts] = useState<SplitOpts>(optsOf(it));
  const [lib, setLib] = useState(false);
  const v = it.result?.at ?? '';
  const src = it.source ?? {};
  const youtube = src.kind === 'youtube';
  const isLink = youtube || src.kind === 'facebook';
  const [state, tone] = stateLine(it);
  const p = optParams(opts);
  const run = (kind: string, params: Record<string, string>) => void task.run(kind, params);
  const tools = !useTaskOff('beat_split');                  // fetch / split need the media models of this machine
  const remove = async () => {
    if (!(await confirm({ title: 'Xoá bài này?', danger: true, confirmLabel: 'Xoá',
      text: `${it.title}\nChuyển cả bản gốc và beat vào projects/_trash (khôi phục được bằng tay). Bài đã đưa vào thư viện nhạc vẫn còn.` }))) return;
    act.mutate({ do: 'delete', id: it.id }, { onSuccess: () => toast('Đã xoá.', { type: 'success' }), onError: (e) => toast(e.message, { type: 'error' }) });
  };
  return (
    <View testID={`beat-${it.id}`} className="gap-3 border-b border-slate-100 py-4 dark:border-slate-800">
      <View className="flex-row flex-wrap items-start justify-between gap-2">
        <View className="min-w-0 flex-1">
          <Text className="font-medium text-slate-900 dark:text-slate-100">{it.title}</Text>
          <Text className="text-xs text-slate-500">
            {isLink && isHttp(src.url) ? <Text className="underline" onPress={() => void Linking.openURL(src.url!)}>{src.kind === 'facebook' ? 'Facebook' : 'YouTube'}</Text> : `File ${src.name ?? ''}`}
            {src.duration_s ? ` · ${duration(src.duration_s)}` : ''}{it.source_size ? ` · ${bytes(it.source_size)}` : ''} · thêm {ago(it.created_at)}
          </Text>
          <Text className="mt-0.5 text-xs">
            <Text className={STATE_TEXT[tone]}>{state}</Text>
            {it.library ? <Text className="text-slate-500"> · trong thư viện nhạc: {it.library}</Text> : null}
          </Text>
        </View>
        <Button small kind="danger" icon={Trash2} label="" hint="Chuyển vào projects/_trash" disabled={it.busy} onPress={() => void remove()} testID={`beat-delete-${it.id}`} />
      </View>
      {it.has_source ? (
        <View className="gap-2 md:flex-row">
          <Player label="Bản gốc" src={beatFileUrl(it.id, 'source')} />
          {it.has_beat ? <Player label={`Beat${it.result?.label ? ` (${it.result.label})` : ''}`} src={beatFileUrl(it.id, 'beat', { v })} /> : null}
          {it.has_beat ? <Player label="Phần đã bỏ (lời…)" src={beatFileUrl(it.id, 'removed', { v })} /> : null}
        </View>
      ) : null}
      <Versions it={it} seps={seps} />
      {it.has_video ? (
        <View className="gap-2 md:flex-row">
          <View className="min-w-0 gap-0.5 md:flex-1"><Text className="text-[11px] text-slate-500">Video gốc</Text><VideoView src={beatFileUrl(it.id, 'video')} landscape /></View>
          {it.has_karaoke ? <View className="min-w-0 gap-0.5 md:flex-1"><Text className="text-[11px] text-slate-500">Video karaoke (hình gốc + beat)</Text><VideoView src={beatFileUrl(it.id, 'karaoke', { v })} landscape /></View> : null}
        </View>
      ) : null}
      <View className="flex-row flex-wrap items-center gap-2">
        {tools && !it.has_source && isLink ? (
          <>
            <Button small icon={Download} label="Lấy nhạc" disabled={it.busy} onPress={() => run('beat_fetch', { id: it.id })} testID={`beat-fetch-${it.id}`} />
            <Button kind="primary" icon={AudioWaveform} label="Lấy nhạc + tách beat" disabled={it.busy} onPress={() => run('beat_fetch', { id: it.id, split: '1', ...p })} />
          </>
        ) : null}
        {it.has_beat ? (
          <>
            <Button kind="danger" icon={Mic} label="Hát karaoke" onPress={() => router.push(`/beat/${encodeURIComponent(it.id)}/sing`)} testID={`beat-sing-${it.id}`} />
            {it.takes ? (
              <Text className="text-xs text-slate-500">
                {it.takes} lần hát{it.best_score !== null && it.best_score !== undefined
                  ? <Text> · cao nhất <Text className={`font-bold ${SCORE_TEXT[scoreTone(it.best_score)]}`}>{it.best_score}</Text></Text> : null}
              </Text>
            ) : null}
          </>
        ) : null}
        {tools && isLink && !it.has_video ? (
          <Button small icon={Film} label={`Lấy video${it.has_beat ? '' : ' + tách beat'}`} disabled={it.busy} hint="Tải video gốc để có video karaoke"
            onPress={() => run('beat_fetch', it.has_beat ? { id: it.id, video: '1' } : { id: it.id, video: '1', split: '1', ...p })} />
        ) : null}
        {tools && it.has_source ? (
          <Button small={it.has_beat} kind={it.has_beat ? 'ghost' : 'primary'} icon={AudioWaveform} label={it.has_beat ? 'Tách lại' : 'Tách beat'} disabled={it.busy}
            onPress={() => run('beat_split', { id: it.id, ...p })} testID={`beat-split-${it.id}`} />
        ) : null}
        {it.has_beat ? (
          <>
            <Button small icon={FileDown} label="Tải mp3" onPress={() => download(beatFileUrl(it.id, 'beat', { v, dl: true }), `${it.title}.mp3`)} />
            <Button small icon={FileDown} label="wav" onPress={() => download(beatFileUrl(it.id, 'beat_wav', { v, dl: true }), `${it.title}.wav`)} />
            <Button small icon={Music} label="Đưa vào thư viện nhạc" disabled={it.busy} onPress={() => setLib(true)} testID={`beat-library-${it.id}`} />
          </>
        ) : null}
        {beatUsable(it) ? (                                   // lồng tiếng truyện (ADR-0059): this video under a story read by an AI voice
          <Button small icon={BookAudio} label="Lồng tiếng truyện" hint="Đọc một truyện viết sẵn bằng giọng AI trên video này (đã bỏ lời), phụ đề karaoke"
            onPress={() => router.push(`/dub?beat=${encodeURIComponent(it.id)}` as never)} testID={`beat-dub-${it.id}`} />
        ) : null}
      </View>
      {it.has_source || isLink ? <Options value={opts} onChange={setOpts} seps={seps} /> : null}
      {lib ? <LibraryDialog it={it} onClose={() => setLib(false)} /> : null}
    </View>
  );
}
