// iOS / Android players (PLAN U4): expo-video / expo-audio stream the paired studio's file with the device token as a
// header on every request (seeking included — the API serves HTTP ranges). Web: Media.web.tsx.
import { useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { File, Paths } from 'expo-file-system';
import * as Sharing from 'expo-sharing';
import { useVideoPlayer, VideoView as NativeVideo } from 'expo-video';
import { Pause, Play } from 'lucide-react-native';
import { ActivityIndicator, Text, View } from 'react-native';

import { Button } from '@/components/ui';
import { authHeaders, useAuthHeaders } from '@/lib/authHeaders';
import { mimeOf, saveName } from '@/lib/saveName';
import { toast } from '@/stores/feedback';

const mmss = (s: number) => `${Math.floor((s || 0) / 60)}:${String(Math.floor((s || 0) % 60)).padStart(2, '0')}`;

function Video({ src, headers, autoPlay, landscape, testID }: { src: string; headers: Record<string, string>; autoPlay?: boolean; landscape?: boolean; testID?: string }) {
  const player = useVideoPlayer({ uri: src, headers }, (p) => { if (autoPlay) p.play(); });
  return (
    <NativeVideo player={player} nativeControls contentFit="contain" testID={testID}
      style={landscape ? { width: '100%', aspectRatio: 16 / 9, backgroundColor: '#000', borderRadius: 8 }
        : { width: '100%', maxHeight: 480, aspectRatio: 9 / 16, alignSelf: 'center', backgroundColor: '#000', borderRadius: 8 }} />
  );
}

/** landscape: a 16:9 video (karaoke), else a 9:16 Short */
export function VideoView(p: { src: string; autoPlay?: boolean; testID?: string; landscape?: boolean }) {
  const headers = useAuthHeaders();
  if (!headers) return <View testID={p.testID} className="aspect-[9/16] max-h-96 items-center justify-center self-center rounded-lg bg-black"><ActivityIndicator /></View>;
  return <Video key={p.src} {...p} headers={headers} />;
}

function Audio({ src, headers, testID }: { src: string; headers: Record<string, string>; testID?: string }) {
  const player = useAudioPlayer({ uri: src, headers });
  const st = useAudioPlayerStatus(player);
  const toggle = () => {
    if (st.playing) return player.pause();
    if (st.didJustFinish || (st.duration > 0 && st.currentTime >= st.duration - 0.05)) void player.seekTo(0);
    player.play();
  };
  return (
    <View testID={testID} className="flex-row items-center gap-2">
      <Button small icon={st.playing ? Pause : Play} label={st.playing ? 'Dừng' : 'Nghe'} onPress={toggle} />
      <Text className="text-xs tabular-nums text-slate-500">{mmss(st.currentTime)} / {st.isLoaded ? mmss(st.duration) : '…'}</Text>
    </View>
  );
}

export function AudioView({ src, testID }: { src: string; testID?: string }) {
  const headers = useAuthHeaders();
  if (!headers) return <ActivityIndicator testID={testID} />;
  return <Audio key={src} src={src} headers={headers} testID={testID} />;
}

let queue: Promise<void> = Promise.resolve();

async function saveOne(src: string, name: string): Promise<void> {
  const file = new File(Paths.cache, saveName(name));
  try {
    toast(`Đang tải ${file.name}…`, { type: 'info' });
    await File.downloadFileAsync(src, file, { headers: await authHeaders(), idempotent: true });
    if (!(await Sharing.isAvailableAsync())) {
      toast('Điện thoại không mở được bảng chia sẻ — tải trên bản web của studio.', { type: 'warn', ms: 8000 });
      return;
    }
    await Sharing.shareAsync(file.uri, { mimeType: mimeOf(file.name), dialogTitle: file.name });
  } catch (e) {
    toast(`Không tải được ${file.name}: ${(e as Error).message}`, { type: 'error', ms: 8000 });
  }
}

/** The studio's file → the app's cache (device token as a header) → the system share sheet (Lưu vào Files / Drive /
 * gửi qua app khác). One at a time: "tải nhiều" opens the sheets one after the other. */
export function download(src: string, name: string): Promise<void> {
  queue = queue.then(() => saveOne(src, name));
  return queue;
}

/** Opening a picture of the studio full screen: on the phone the picture is already shown in the page. */
export function openFile(src: string): void {
  void src;
}
