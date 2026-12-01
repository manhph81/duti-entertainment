import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { requestRecordingPermissionsAsync, useAudioPlayer, useAudioRecorder } from 'expo-audio';

import type { BeatItem } from '@/api/types';
import { resetAuthHeaders } from '@/lib/authHeaders';
import { saveDeviceToken } from '@/lib/deviceToken';
import { canRecord } from '@/lib/karaokeAudio';

import { LyricsNow, SingPanel } from '../SingPanel';

const mockUpload = jest.fn(async () => ({ n: 3 }));
jest.mock('@/queries/beat', () => ({
  useBeatLyrics: () => ({ data: { lyrics: { offset_s: 0, lines: [{ start: 1, end: 3, text: 'một hai ba' }, { start: 4, end: 6, text: 'bốn năm' }] } } }),
  useTakeAct: () => ({ mutateAsync: mockUpload, mutate: jest.fn(), isPending: false }),
}));
jest.mock('@/lib/localFile', () => ({ readLocalFile: jest.fn(async (_u: string, name: string) => ({ name })) }));

const it_ = { id: 'b1', has_karaoke_audio: true, result: { at: 'v1' }, karaoke: { pitch: true } } as unknown as BeatItem;

function stable() {
  const player = { play: jest.fn(), pause: jest.fn(), seekTo: jest.fn(async () => {}), currentTime: 12, volume: 1 };
  const recorder = { uri: 'file:///cache/rec.m4a', currentTime: 0, prepareToRecordAsync: jest.fn(async () => {}), record: jest.fn(), stop: jest.fn(async () => {}) };
  (useAudioPlayer as jest.Mock).mockReturnValue(player);
  (useAudioRecorder as jest.Mock).mockReturnValue(recorder);
  return { player, recorder };
}

beforeEach(async () => {
  mockUpload.mockClear();
  await saveDeviceToken('dev-token');
  resetAuthHeaders();
});

test('the phone sings: beat with the device token, mic recorded, take (.m4a) sent with its song start (U4)', async () => {
  const { player, recorder } = stable();
  const onTake = jest.fn();
  const startRef = { current: null as (() => void) | null };
  await render(<SingPanel it={it_} onTake={onTake} startRef={startRef} />);
  await waitFor(() => expect(screen.getByTestId('sing-start')).toBeTruthy());
  expect((useAudioPlayer as jest.Mock).mock.calls.at(-1)[0]).toEqual({
    uri: expect.stringContaining('/api/beat/b1/file/karaoke_audio?v=v1'), headers: { Authorization: 'Bearer dev-token' },
  });
  expect(canRecord()).toBe(true);
  expect(startRef.current).toBeInstanceOf(Function);

  await fireEvent.press(screen.getByTestId('sing-start'));
  await waitFor(() => expect(recorder.record).toHaveBeenCalled());
  expect(requestRecordingPermissionsAsync).toHaveBeenCalled();
  expect(player.play).toHaveBeenCalled();

  recorder.currentTime = 9;
  await fireEvent.press(screen.getByTestId('sing-stop'));
  await waitFor(() => expect(onTake).toHaveBeenCalledWith({ n: 3 }));
  expect(recorder.stop).toHaveBeenCalled();
  expect(mockUpload).toHaveBeenCalledWith(expect.objectContaining({ do: 'upload', start: 12, name: expect.stringMatching(/^take-\d+\.m4a$/) }));
});

test('a take under 2 s or a cancelled one is not sent; no mic permission → no recording', async () => {
  const { recorder } = stable();
  await render(<SingPanel it={it_} onTake={jest.fn()} startRef={{ current: null }} />);
  await waitFor(() => expect(screen.getByTestId('sing-start')).toBeTruthy());
  await fireEvent.press(screen.getByTestId('sing-start'));
  await waitFor(() => expect(screen.getByTestId('sing-stop')).toBeTruthy());
  recorder.currentTime = 1;
  await fireEvent.press(screen.getByTestId('sing-stop'));
  await fireEvent.press(screen.getByTestId('sing-start'));
  await waitFor(() => expect(screen.getByTestId('sing-cancel')).toBeTruthy());
  recorder.currentTime = 30;
  await fireEvent.press(screen.getByTestId('sing-cancel'));
  expect(mockUpload).not.toHaveBeenCalled();

  (requestRecordingPermissionsAsync as jest.Mock).mockResolvedValueOnce({ granted: false });
  recorder.record.mockClear();
  await fireEvent.press(screen.getByTestId('sing-start'));
  await waitFor(() => expect(requestRecordingPermissionsAsync).toHaveBeenCalledTimes(4));
  expect(recorder.record).not.toHaveBeenCalled();
});

test('lyrics follow the song time: current line, then the next one', async () => {
  const lines = [{ start: 1, end: 3, text: 'một hai ba' }, { start: 4, end: 6, text: 'bốn năm' }];
  await render(<LyricsNow lines={lines as never} t={2} />);
  expect(screen.getByText(/một/)).toBeTruthy();
  expect(screen.getByText(/bốn/)).toBeTruthy();
});
