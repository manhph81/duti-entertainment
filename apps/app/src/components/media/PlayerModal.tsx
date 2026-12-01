// Play a job's video in a window (VideoPlayer.js): 9:16, seekable; Tải xuống · Chi tiết job.
import { Modal, Pressable, Text, View } from 'react-native';

import { Button } from '@/components/ui';
import { duration } from '@/lib/format';

import { download, VideoView } from './Media';

export interface PlayerTarget {
  id: string;
  title: string;
  src: string;
  duration_s?: number | null;
}

export function PlayerModal({ target, onClose, onDetail }: { target: PlayerTarget | null; onClose: () => void; onDetail?: (id: string) => void }) {
  return (
    <Modal visible={!!target} transparent animationType="fade" onRequestClose={onClose}>
      <Pressable accessibilityLabel="Đóng" onPress={onClose} className="flex-1 items-center justify-center bg-black/70 p-3">
        <Pressable onPress={() => {}} className="w-full max-w-lg gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <Text numberOfLines={2} className="text-sm font-semibold text-slate-900 dark:text-slate-100">{target?.title}</Text>
          {target ? <VideoView src={target.src} autoPlay testID="player" /> : null}
          {target?.duration_s ? <Text className="text-center text-xs text-slate-500">Thời lượng {duration(target.duration_s)}</Text> : null}
          <View className="flex-row flex-wrap justify-end gap-2">
            {target ? <Button label="Tải xuống" onPress={() => download(target.src, `video-${target.id}.mp4`)} /> : null}
            {target && onDetail ? <Button kind="primary" label="Chi tiết job" onPress={() => { onClose(); onDetail(target.id); }} /> : null}
            <Button label="Đóng" onPress={onClose} />
          </View>
        </Pressable>
      </Pressable>
    </Modal>
  );
}
