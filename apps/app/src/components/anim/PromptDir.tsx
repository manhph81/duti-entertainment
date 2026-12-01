// Thư mục PROMPT (bảng thiết kế nhân vật) chọn ngay trên app (ADR-0035): the folder in use + where it comes from, and a
// folder picker that walks this machine's folders through the bff (folder names + image count only — never file names).
// Only on this machine (capability ops.machine); STUDIO_PROMPT_DIR in .env wins and locks the choice.
import { ArrowUp, Folder, FolderOpen, HardDrive, X } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import type { PromptDir } from '@/api/anim';
import { Button, Dialog, Input } from '@/components/ui';
import { promptDirNote } from '@/lib/anim';
import { useFsDirs, usePromptDir, useSetPromptDir } from '@/queries/anim';
import { toast } from '@/stores/feedback';

export function FolderDialog({ start, onClose }: { start: string | null; onClose: () => void }) {
  const [cur, setCur] = useState<string | null>(start);
  const [typed, setTyped] = useState('');
  const list = useFsDirs(cur, true);
  const save = useSetPromptDir();
  const d = list.data;
  const use = () => {
    if (!cur) return;
    save.mutate(cur, {
      onSuccess: (r) => { onClose(); toast(`Đã chọn thư mục PROMPT: ${r.path}`, { type: 'success' }); },
      onError: (e) => toast(e.message, { type: 'error', ms: 9000 }),
    });
  };
  const open = () => { const p = typed.trim(); if (p) { setCur(p); setTyped(''); } };
  return (
    <Dialog open onClose={onClose} size="lg" title="Chọn thư mục PROMPT" testID="folder-dialog"
      actions={(
        <>
          <Button label="Đóng" onPress={onClose} />
          <Button kind="primary" label="Dùng thư mục này" disabled={!cur || !!list.error || !d?.images} busy={save.isPending} onPress={use}
            hint={d && cur && !d.images ? 'Thư mục này không có ảnh — mở thư mục chứa ảnh bảng thiết kế' : undefined} testID="folder-use" />
        </>
      )}>
      <View className="gap-3">
        <View className="flex-row items-center gap-2">
          <View className="min-w-0 flex-1">
            <Input value={typed} onChangeText={setTyped} placeholder="Dán đường dẫn, vd. C:\Users\…\PROMPT" autoCorrect={false}
              autoCapitalize="none" onSubmitEditing={open} testID="folder-typed" />
          </View>
          <Button small label="Mở" onPress={open} disabled={!typed.trim()} testID="folder-open" />
        </View>
        <Text className="text-xs font-semibold text-slate-700 dark:text-slate-200" testID="folder-current" numberOfLines={2}>
          {cur ?? 'Chọn nơi bắt đầu'}
        </Text>
        {list.error ? <Text className="text-xs text-red-600">{list.error.message}</Text> : null}
        {d && cur ? (
          <Text className="text-[11px] text-slate-500">
            {d.images ? `${d.images} ảnh trong thư mục này`
              : 'Thư mục này không có ảnh (jpg / png / webp) nằm ngay trong nó — studio không lấy ảnh ở thư mục con. Mở thư mục chứa ảnh bên dưới rồi bấm “Dùng thư mục này”.'}
          </Text>
        ) : null}
        <ScrollView className="max-h-[50vh] rounded-lg border border-slate-200 dark:border-slate-700" nestedScrollEnabled>
          {cur ? (
            <Pressable onPress={() => setCur(d?.parent ?? null)} className="flex-row items-center gap-2 border-b border-slate-100 px-3 py-2 dark:border-slate-800"
              accessibilityRole="button" testID="folder-up">
              <ArrowUp size={16} color="#64748b" />
              <Text className="text-sm text-slate-600 dark:text-slate-300">{d?.parent ? 'Lên thư mục trên' : 'Về nơi bắt đầu'}</Text>
            </Pressable>
          ) : null}
          {list.isLoading ? <Text className="px-3 py-2 text-xs text-slate-500">Đang mở…</Text> : null}
          {d?.dirs.map((x) => (
            <Pressable key={x.path} onPress={() => setCur(x.path)} accessibilityRole="button" testID={`folder-${x.name}`}
              className="flex-row items-center gap-2 border-b border-slate-100 px-3 py-2 active:bg-slate-100 dark:border-slate-800">
              {cur ? <Folder size={16} color="#d97706" /> : <HardDrive size={16} color="#64748b" />}
              <Text className="flex-1 text-sm text-slate-800 dark:text-slate-100" numberOfLines={1}>{x.name}</Text>
            </Pressable>
          ))}
          {d && !d.dirs.length && cur ? <Text className="px-3 py-2 text-xs text-slate-500">Không có thư mục con.</Text> : null}
          {d?.more ? <Text className="px-3 py-2 text-xs text-slate-500">… còn {d.more} thư mục nữa — dán đường dẫn ở ô trên.</Text> : null}
        </ScrollView>
      </View>
    </Dialog>
  );
}

/** the line under "Bảng thiết kế": folder in use + Chọn thư mục… / Bỏ chọn */
export function PromptDirBar() {
  const q = usePromptDir();
  const save = useSetPromptDir();
  const [picking, setPicking] = useState(false);
  const p: PromptDir | undefined = q.data;
  if (!p) return null;
  const clear = () => save.mutate(null, {
    onSuccess: () => toast('Đã bỏ thư mục PROMPT đã chọn.', { type: 'success' }),
    onError: (e) => toast(e.message, { type: 'error' }),
  });
  return (
    <View className="gap-1" testID="prompt-dir">
      <Text className="text-[11px] text-slate-500 break-all" testID="prompt-dir-path">{p.path ?? 'Chưa chọn thư mục PROMPT'}</Text>
      {promptDirNote(p) ? <Text className="text-[11px] text-amber-700 dark:text-amber-300">{promptDirNote(p)}</Text> : null}
      {p.editable ? (
        <View className="flex-row flex-wrap gap-2">
          <Button small icon={FolderOpen} label="Chọn thư mục…" onPress={() => setPicking(true)} testID="prompt-dir-pick" />
          {p.source === 'local' ? <Button small icon={X} label="Bỏ chọn" busy={save.isPending} onPress={clear} testID="prompt-dir-clear" /> : null}
        </View>
      ) : null}
      {picking ? <FolderDialog start={p.path} onClose={() => setPicking(false)} /> : null}
    </View>
  );
}
