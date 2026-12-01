import { render, screen, waitFor } from '@testing-library/react-native';
import { useAudioPlayer } from 'expo-audio';
import { File } from 'expo-file-system';
import * as Sharing from 'expo-sharing';
import { useVideoPlayer } from 'expo-video';

import { pickerTypes } from '@/components/ui/FilePick';
import { resetAuthHeaders } from '@/lib/authHeaders';
import { saveDeviceToken } from '@/lib/deviceToken';
import { mimeOf, saveName } from '@/lib/saveName';

import { AudioView, download, VideoView } from '../Media';

test('phone players stream the studio file with the device token as a header (U4)', async () => {
  await saveDeviceToken('dev-token');
  resetAuthHeaders();
  await render(<VideoView src="https://studio.example.test/api/jobs/0007/file/final.mp4" testID="v" />);
  await waitFor(() => expect(useVideoPlayer).toHaveBeenCalled());
  expect((useVideoPlayer as jest.Mock).mock.calls[0][0]).toEqual({
    uri: 'https://studio.example.test/api/jobs/0007/file/final.mp4', headers: { Authorization: 'Bearer dev-token' },
  });
  await render(<AudioView src="https://studio.example.test/api/music/file/a.mp3" testID="a" />);
  await waitFor(() => expect(useAudioPlayer).toHaveBeenCalled());
  expect((useAudioPlayer as jest.Mock).mock.calls[0][0].headers).toEqual({ Authorization: 'Bearer dev-token' });
  expect(screen.getByText('Nghe')).toBeTruthy();
});

test('document picker filters on MIME types, any file when only extensions are given', () => {
  expect(pickerTypes('audio/*,.mp3, image/png')).toEqual(['audio/*', 'image/png']);
  expect(pickerTypes('.txt,.md,.docx')).toEqual(['*/*']);
});

test('download on the phone: studio file → cache with the device token → share sheet, one at a time (U4)', async () => {
  await saveDeviceToken('dev-token');
  resetAuthHeaders();
  const url = 'https://studio.example.test/api/jobs/0007/file/final.mp4?dl=1';
  await Promise.all([download(url, 'video-0007.mp4'), download('https://studio.example.test/api/beat/b/file/beat', 'Bài/hát?.mp3')]);
  const dl = File.downloadFileAsync as unknown as jest.Mock;
  expect(dl.mock.calls[0][0]).toBe(url);
  expect(dl.mock.calls[0][1].uri).toBe('file:///cache/video-0007.mp4');
  expect(dl.mock.calls[0][2]).toEqual({ headers: { Authorization: 'Bearer dev-token' }, idempotent: true });
  expect(Sharing.shareAsync).toHaveBeenNthCalledWith(1, 'file:///cache/video-0007.mp4', { mimeType: 'video/mp4', dialogTitle: 'video-0007.mp4' });
  expect(Sharing.shareAsync).toHaveBeenNthCalledWith(2, 'file:///cache/Bài_hát_.mp3', { mimeType: 'audio/mpeg', dialogTitle: 'Bài_hát_.mp3' });

  dl.mockRejectedValueOnce(new Error('UnableToDownload 404'));
  (Sharing.shareAsync as jest.Mock).mockClear();
  await download(url, 'x.mp4');
  expect(Sharing.shareAsync).not.toHaveBeenCalled();
});

test('file names the phone accepts; MIME for the share sheet', () => {
  expect(saveName('a/b:c?.mp3')).toBe('a_b_c_.mp3');
  expect(saveName('  ')).toBe('file');
  expect(saveName('..hidden')).toBe('hidden');
  const long = saveName(`${'x'.repeat(200)}.wav`);
  expect(long).toHaveLength(120);
  expect(long.endsWith('.wav')).toBe(true);
  expect(mimeOf('take-3.webm')).toBe('audio/webm');
  expect(mimeOf('lyrics.lrc')).toBe('text/plain');
  expect(mimeOf('x.bin')).toBe('application/octet-stream');
});
