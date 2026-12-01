// iOS / Android: the system document picker (expo-document-picker, PLAN U4). The chosen file is read into a Blob with
// its name, so the upload code is the same as on the web (PUT application/octet-stream).
import * as DocumentPicker from 'expo-document-picker';
import { Upload } from 'lucide-react-native';
import { Text, View } from 'react-native';

import { readLocalFile } from '@/lib/localFile';
import { toast } from '@/stores/feedback';

import { Button } from './Button';

export type PickedFile = Blob & { name: string };

/** `.mp3,audio/*,image/png` → the MIME types the picker filters on ("*\/*" when only extensions are given) */
export function pickerTypes(accept: string): string[] {
  const mimes = accept.split(',').map((s) => s.trim()).filter((s) => s.includes('/'));
  return mimes.length ? mimes : ['*/*'];
}

const toBlob = (a: DocumentPicker.DocumentPickerAsset): Promise<PickedFile> => readLocalFile(a.uri, a.name);

export function FilePick({ accept, picked, onPick, multiple, label = 'Chọn file', testID }: {
  accept: string; picked: PickedFile[]; onPick: (files: PickedFile[]) => void; multiple?: boolean; label?: string; testID?: string;
}) {
  const names = picked.length > 2 ? `${picked.length} file` : picked.map((f) => f.name).join(', ');
  const choose = async () => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: pickerTypes(accept), multiple: !!multiple, copyToCacheDirectory: true });
      if (r.canceled) return;
      onPick(await Promise.all(r.assets.map(toBlob)));
    } catch (e) {
      toast(`Không đọc được file: ${(e as Error).message}`, { type: 'error' });
    }
  };
  return (
    <View className="flex-row flex-wrap items-center gap-2">
      <Button small icon={Upload} label={label} onPress={() => void choose()} testID={testID} />
      <Text numberOfLines={1} className="min-w-0 flex-1 text-xs text-slate-500">{names || 'Chưa chọn file'}</Text>
    </View>
  );
}

export const canPickFiles = true;
