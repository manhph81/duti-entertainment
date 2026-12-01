// Web: the browser's file chooser (hidden <input type="file">) behind a button; the chosen names show next to it.
import { Upload } from 'lucide-react-native';
import { useRef } from 'react';
import { Text, View } from 'react-native';

import { Button } from './Button';

export type PickedFile = File;

export function FilePick({ accept, picked, onPick, multiple, label = 'Chọn file', testID }: {
  accept: string; picked: PickedFile[]; onPick: (files: PickedFile[]) => void; multiple?: boolean; label?: string; testID?: string;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const names = picked.length > 2 ? `${picked.length} file` : picked.map((f) => f.name).join(', ');
  return (
    <View className="flex-row flex-wrap items-center gap-2">
      <input ref={ref} type="file" accept={accept} multiple={multiple} data-testid={testID} style={{ display: 'none' }}
        onChange={(e) => { onPick(Array.from(e.target.files ?? [])); e.target.value = ''; }} />
      <Button small icon={Upload} label={label} onPress={() => ref.current?.click()} />
      <Text numberOfLines={1} className="min-w-0 flex-1 text-xs text-slate-500">{names || 'Chưa chọn file'}</Text>
    </View>
  );
}

export const canPickFiles = true;
