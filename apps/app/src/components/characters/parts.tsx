// Pieces of the Nhân vật pages (CharacterCard.js, PictureGallery.js, DatasetPanel.js): the 4 steps, what runs, the
// pictures of the folder (ref / delete), the dataset grid (delete off-face shots), uploads.
import { Images, Trash2, Upload, UserRound } from 'lucide-react-native';
import { useState, type ReactNode } from 'react';
import { Image, Pressable, Text, View } from 'react-native';

import { characterFileUrl } from '@/api/files';
import type { CharacterSummary as Character } from '@/api/types';
import { openFile } from '@/components/media/Media';
import { Button, canPickFiles, FilePick, TaskBadge, type PickedFile } from '@/components/ui';
import { IMAGE_ACCEPT, IMAGE_MAX_MB, LOCK_DATASET, running, steps } from '@/lib/character';
import { useDeleteCharacterFile, useSaveCharacter, useUploadCharacterPictures } from '@/queries/characters';
import { confirm, toast, useTaskLogWindow } from '@/stores/feedback';

export function CharacterSteps({ c }: { c: Character }) {
  return (
    <View className="flex-row gap-1.5">
      {steps(c).map((s, i) => (
        <View key={s.label} className={`min-w-0 flex-1 rounded-lg border px-2 py-1.5 ${s.done ? 'border-emerald-500/40 bg-emerald-500/5' : 'border-slate-200 dark:border-slate-800'}`}>
          <Text className={`text-[11px] font-semibold ${s.done ? 'text-emerald-500' : 'text-slate-500'}`}>{s.done ? '✔' : i + 1} {s.label}</Text>
          <Text numberOfLines={1} className="text-[11px] text-slate-500">{s.hint}</Text>
        </View>
      ))}
    </View>
  );
}

export function TaskChips({ c }: { c: Character }) {
  const show = useTaskLogWindow((s) => s.show);
  if (!c.tasks?.length) return null;
  return (
    <View className="flex-row flex-wrap gap-1.5">
      {c.tasks.map((t) => (
        <Pressable key={t.id} accessibilityRole="button" onPress={() => show(t.id)} className="flex-row items-center gap-1.5">
          <TaskBadge state={t.state} />
          <Text className="text-xs text-slate-600 hover:underline dark:text-slate-300">{t.title}</Text>
        </Pressable>
      ))}
    </View>
  );
}

/** a 9:16 picture of the character folder; pressing it opens the full size */
export function Picture({ c, rel, mtime, badge, children }: { c: Character; rel: string; mtime?: number; badge?: string; children?: ReactNode }) {
  const src = characterFileUrl(c.id, rel, mtime);
  return (
    <Pressable accessibilityRole="imagebutton" accessibilityLabel={rel} onPress={() => openFile(src)} className="relative">
      <Image source={{ uri: src }} accessibilityLabel={rel} resizeMode="cover" style={{ width: '100%', aspectRatio: 9 / 16 }} />
      {badge ? <Text className="absolute left-1 top-1 rounded bg-brand-600 px-1.5 py-0.5 text-[10px] text-white">{badge}</Text> : null}
      {children}
    </Pressable>
  );
}

export function Cover({ c, cover }: { c: Character; cover: { name: string; mtime?: number } | null }) {
  return (
    <View className="w-20 overflow-hidden rounded-lg bg-slate-100 dark:bg-slate-800">
      {cover ? <Image source={{ uri: characterFileUrl(c.id, cover.name, cover.mtime) }} accessibilityLabel={c.name} resizeMode="cover" style={{ width: '100%', aspectRatio: 9 / 16 }} />
        : <View className="items-center justify-center" style={{ aspectRatio: 9 / 16 }}><UserRound size={24} color="#94a3b8" /></View>}
    </View>
  );
}

const TILE = 'w-[31%] sm:w-[23%] lg:w-[15%] 2xl:w-[11.5%]';

export function PictureGallery({ c }: { c: Character }) {
  const save = useSaveCharacter(c.id);
  const del = useDeleteCharacterFile(c.id);
  if (!c.images?.length) return <Text className="text-sm text-slate-500">Chưa có ảnh. Tạo ảnh mẫu bên dưới hoặc tải ảnh lên.</Text>;
  const setRef = (ref: string) => save.mutate({ ref }, {
    onSuccess: () => toast(ref ? `Ảnh ref: ${ref}` : 'Đã bỏ ảnh ref.', { type: 'success' }),
    onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
  });
  const remove = async (rel: string) => {
    if (!(await confirm({ title: 'Xoá ảnh?', danger: true, confirmLabel: 'Xoá', text: `${rel}\nChuyển vào library/characters/${c.id}/.trash/ (khôi phục được bằng tay).` }))) return;
    del.mutate(rel, { onSuccess: () => toast(`Đã xoá ${rel}.`, { type: 'success' }), onError: (e) => toast(e.message, { type: 'error', ms: 8000 }) });
  };
  return (
    <View className="flex-row flex-wrap gap-3">
      {c.images.map((p) => (
        <View key={p.name} testID={`pic-${p.name}`} className={`${TILE} overflow-hidden rounded-lg border bg-slate-50 dark:bg-slate-950 ${p.name === c.ref ? 'border-brand-500' : 'border-slate-200 dark:border-slate-800'}`}>
          <Picture c={c} rel={p.name} mtime={p.mtime} badge={p.name === c.ref ? 'ref' : undefined} />
          <View className="gap-1 p-1.5">
            <Text numberOfLines={1} className="text-[11px] text-slate-500">{p.name}</Text>
            <View className="flex-row gap-1">
              {p.name === c.ref ? <Button small label="Bỏ ref" onPress={() => setRef('')} />
                : (
                  <>
                    <Button small kind="primary" label="Đặt làm ref" onPress={() => setRef(p.name)} testID={`ref-${p.name}`} />
                    <Button small kind="danger" icon={Trash2} label="" hint="Chuyển vào .trash" onPress={() => void remove(p.name)} />
                  </>
                )}
            </View>
          </View>
        </View>
      ))}
    </View>
  );
}

export function DatasetGrid({ c }: { c: Character }) {
  const del = useDeleteCharacterFile(c.id);
  const files = c.dataset_files ?? [];
  if (!files.length) return <Text className="text-sm text-slate-500">Dataset trống. Bấm Tạo dataset (cần ảnh ref) hoặc tải 15–25 ảnh của nhân vật lên.</Text>;
  const locked = running(c, ...LOCK_DATASET);
  const remove = async (rel: string) => {
    if (!(await confirm({ title: 'Xoá ảnh?', danger: true, confirmLabel: 'Xoá', text: `${rel}\nChuyển vào library/characters/${c.id}/.trash/ (khôi phục được bằng tay).` }))) return;
    del.mutate(rel, { onSuccess: () => toast(`Đã xoá ${rel}.`, { type: 'success' }), onError: (e) => toast(e.message, { type: 'error', ms: 8000 }) });
  };
  return (
    <View className="flex-row flex-wrap gap-2">
      {files.map((f) => (
        <View key={f.name} className={`${TILE} overflow-hidden rounded-lg border border-slate-200 dark:border-slate-800`}>
          <Picture c={c} rel={`dataset/${f.name}`} mtime={f.mtime}>
            <View className="absolute inset-x-0 bottom-0 flex-row items-end justify-between gap-1 bg-black/60 p-1">
              <Text numberOfLines={1} className="flex-1 text-[10px] text-white/90">{f.name}</Text>
              <Pressable accessibilityRole="button" accessibilityLabel={`Xoá ${f.name}`} accessibilityState={{ disabled: locked }} disabled={locked}
                onPress={() => void remove(`dataset/${f.name}`)} className={`rounded border border-white/20 bg-black/60 p-1 hover:bg-red-600 ${locked ? 'opacity-40' : ''}`}>
                <Trash2 size={12} color="#fff" />
              </Pressable>
            </View>
          </Picture>
          {f.caption ? <Text numberOfLines={2} className="p-1 text-[10px] text-slate-500">{f.caption}</Text> : null}
        </View>
      ))}
    </View>
  );
}

export function UploadPictures({ c, to, label = 'Tải ảnh lên' }: { c: Character; to: 'folder' | 'dataset'; label?: string }) {
  const [files, setFiles] = useState<PickedFile[]>([]);
  const up = useUploadCharacterPictures(c.id);
  if (!canPickFiles) return <FilePick accept={IMAGE_ACCEPT} picked={[]} onPick={() => {}} />;
  const submit = () => {
    if (!files.length) { toast('Chọn ảnh trước.', { type: 'warn' }); return; }
    const big = files.find((f) => f.size > IMAGE_MAX_MB * 1024 * 1024);
    if (big) { toast(`${big.name} lớn hơn ${IMAGE_MAX_MB} MB.`, { type: 'warn' }); return; }
    up.mutate({ files, to }, {
      onSuccess: (r) => {
        r.errors.forEach((e) => toast(e, { type: 'error', ms: 8000 }));
        if (r.ok) toast(`Đã tải ${r.ok} ảnh${to === 'dataset' ? ' vào dataset' : ''}.`, { type: 'success' });
        setFiles([]);
      },
    });
  };
  return (
    <View className="gap-2">
      <FilePick accept={IMAGE_ACCEPT} multiple={to === 'dataset'} picked={files} onPick={setFiles} label="Chọn ảnh" testID={`upload-${to}`} />
      <Button icon={to === 'dataset' ? Images : Upload} label={label} busy={up.isPending} onPress={submit} />
    </View>
  );
}
