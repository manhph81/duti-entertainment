// Thư viện nhạc (MusicView): the common library (music.library_dir), newest first — the same list LINE shows. Upload
// (with source note), listen, edit note, delete (→ .trash), "Dùng cho job…" (suggested cut → task music_use).
import { Music, Pencil, Scissors, Trash2, Upload } from 'lucide-react-native';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { musicFileUrl } from '@/api/files';
import type { MusicTrack } from '@/api/types';
import { MusicCutDialog } from '@/components/library/MusicCutDialog';
import { AudioView } from '@/components/media/Media';
import { SkeletonTable, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, canPickFiles, Card, Dialog, FilePick, Input, Label, PageHeader, type PickedFile } from '@/components/ui';
import { bytes, duration, timeAgo } from '@/lib/format';
import { MUSIC_ACCEPT, MUSIC_MAX_MB } from '@/lib/music';
import { useConfig, useDeleteMusic, useMusic, useMusicNote, useUploadMusic } from '@/queries/library';
import { confirm, toast } from '@/stores/feedback';

function UploadForm() {
  const [file, setFile] = useState<PickedFile | null>(null);
  const [note, setNote] = useState('');
  const [progress, setProgress] = useState(0);
  const up = useUploadMusic();
  const submit = () => {
    if (!file) { toast('Chọn file nhạc trước.', { type: 'warn' }); return; }
    if (file.size > MUSIC_MAX_MB * 1024 * 1024) { toast(`File lớn hơn ${MUSIC_MAX_MB} MB.`, { type: 'warn' }); return; }
    up.mutate({ file, note: note.trim(), onProgress: setProgress }, {
      onSuccess: (r) => { toast(r.reply, { type: 'success', ms: 6000 }); setFile(null); setNote(''); },
      onError: (e) => toast(e.message, { type: 'error' }),
      onSettled: () => setProgress(0),
    });
  };
  if (!canPickFiles) return <FilePick accept={MUSIC_ACCEPT} picked={[]} onPick={() => {}} />;
  return (
    <View className="gap-3 md:flex-row md:items-end">
      <View className="min-w-0 md:flex-1">
        <Label text={`File nhạc (mp3, m4a, wav, aac, flac, ogg · ≤ ${MUSIC_MAX_MB} MB)`}>
          <FilePick accept={MUSIC_ACCEPT} picked={file ? [file] : []} onPick={(f) => setFile(f[0] ?? null)} testID="music-file" />
        </Label>
      </View>
      <View className="min-w-0 md:flex-1">
        <Label text="Nguồn / giấy phép (ghi lại để điền khi đăng)">
          <Input value={note} onChangeText={setNote} maxLength={2000} placeholder="vd: Pixabay — tác giả X — giấy phép Pixabay" testID="music-note" />
        </Label>
      </View>
      <Button kind="primary" icon={Upload} busy={up.isPending} testID="music-upload"
        label={up.isPending ? `Đang tải… ${Math.round(progress * 100)}%` : 'Tải lên'} onPress={submit} />
    </View>
  );
}

function TrackRow({ t, i, onUse, onNote, onDelete }: { t: MusicTrack; i: number; onUse: () => void; onNote: () => void; onDelete: () => void }) {
  return (
    <View testID={`track-${i}`} className="gap-3 border-b border-slate-100 py-3 lg:flex-row lg:items-center dark:border-slate-800">
      <Text className="hidden w-8 font-mono text-xs text-slate-400 lg:flex">{i + 1}</Text>
      <View className="min-w-0 lg:flex-1">
        <Text numberOfLines={1} className="font-medium text-slate-900 dark:text-slate-100">{t.name}</Text>
        <Text className="text-xs text-slate-500">
          {t.duration_s ? `${duration(t.duration_s)} · ` : ''}{bytes(t.size)} · thêm {timeAgo(t.mtime)}{i === 0 ? ' · mới nhất (số 1 khi chọn nhạc)' : ''}
        </Text>
        {t.note ? <Text className="mt-1 text-xs text-slate-500">{t.note}</Text>
          : <Text className="mt-1 text-xs text-amber-500">Chưa ghi nguồn / giấy phép</Text>}
      </View>
      <View className="lg:w-72"><AudioView src={musicFileUrl(t.name)} /></View>
      <View className="flex-row flex-wrap justify-end gap-1.5">
        <Button small icon={Scissors} label="Dùng cho job…" onPress={onUse} testID={`use-${i}`} />
        <Button small icon={Pencil} label="Ghi chú" onPress={onNote} testID={`note-${i}`} />
        <Button small kind="danger" icon={Trash2} label="Xoá" hint="Chuyển vào thùng rác của thư viện" onPress={onDelete} testID={`delete-${i}`} />
      </View>
    </View>
  );
}

function NoteDialog({ track, onClose }: { track: MusicTrack | null; onClose: () => void }) {
  const [text, setText] = useState<string | null>(null);
  const save = useMusicNote();
  const value = text ?? track?.note ?? '';
  const close = () => { setText(null); onClose(); };
  return (
    <Dialog open={!!track} onClose={close} title={`Ghi chú · ${track?.name ?? ''}`} size="sm" testID="note-dialog"
      actions={(
        <>
          <Button label="Huỷ" onPress={close} />
          <Button kind="primary" label="Lưu" busy={save.isPending} testID="note-save" onPress={() => track && save.mutate({ name: track.name, note: value }, {
            onSuccess: () => { toast('Đã lưu ghi chú.', { type: 'success' }); close(); },
            onError: (e) => toast(e.message, { type: 'error' }),
          })} />
        </>
      )}>
      <Input value={value} onChangeText={setText} multiline numberOfLines={4} maxLength={2000} placeholder="Nguồn, tác giả, giấy phép…" className="min-h-24" testID="note-text" />
    </Dialog>
  );
}

export default function MusicScreen() {
  const q = useMusic();
  const cfg = useConfig();
  const del = useDeleteMusic();
  const skeleton = useSkeleton(q.isPending);
  const [using, setUsing] = useState('');
  const [noting, setNoting] = useState<MusicTrack | null>(null);

  const remove = async (name: string) => {
    if (!(await confirm({ title: 'Xoá bài nhạc?', danger: true, confirmLabel: 'Xoá',
      text: `${name}\nChuyển vào thư mục .trash của thư viện (khôi phục được bằng tay). Job đã cắt bài này không bị ảnh hưởng.` }))) return;
    del.mutate(name, { onSuccess: () => toast(`Đã xoá ${name}.`, { type: 'success' }), onError: (e) => toast(e.message, { type: 'error' }) });
  };
  const tracks = q.data;
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <PageHeader title="Thư viện nhạc" subtitle={`Nhạc nền dùng chung cho mọi job · ${cfg.data?.paths.music ?? 'library/music'}`} />
      <Card title="Thêm bài" icon={Upload}><UploadForm /></Card>
      <Card title={tracks ? `${tracks.length} bài` : 'Danh sách'} icon={Music}>
        {tracks ? (tracks.length ? tracks.map((t, i) => (
          <TrackRow key={t.name} t={t} i={i} onUse={() => setUsing(t.name)} onNote={() => setNoting(t)} onDelete={() => void remove(t.name)} />
        )) : <EmptyState title="Thư viện trống" hint="Tải bài đầu tiên lên ở trên, hoặc gửi file nhạc qua LINE." />)
          : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
          : skeleton ? <SkeletonTable rows={5} columns={3} /> : null}
      </Card>
      <MusicCutDialog key={using} open={!!using} name={using || undefined} onClose={() => setUsing('')} />
      <NoteDialog track={noting} onClose={() => setNoting(null)} />
    </ScrollView>
  );
}
