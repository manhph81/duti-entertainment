import { fireEvent, render, screen } from '@testing-library/react-native';

import { SeriesForm } from '../SeriesForm';

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }),
}));
jest.mock('@/queries/library', () => ({
  useChannels: () => ({ data: { default: null, channels: [] } }),
  useCharacters: () => ({ data: [] }),
  useMusic: () => ({ data: [] }),
  useVoices: () => ({
    data: {
      tts: { provider: 'vieneu', voice: 'Bình' },
      lists: {
        vieneu: { voices: [{ id: 'lan', label: 'Lan (nữ)' }] },
        zerotts: { voices: [{ id: 'zero_linh', label: 'Zero Linh' }] },
      },
    },
  }),
  useEngines: () => ({ data: undefined }),
}));
jest.mock('@/queries/series', () => ({
  useCreateSeries: () => ({ mutate: jest.fn(), isPending: false }),
  useEnableSeriesPublish: () => ({ mutateAsync: jest.fn() }),
  useOutlineSkill: () => ({}),
}));
jest.mock('@/queries/channels', () => ({
  usePublishAccounts: () => ({ data: { platforms: {} } }),
}));

test('SeriesForm: giọng đọc hiển thị đủ các thư viện (VieNeu-TTS, ZeroTTS, Kokoro · English)', async () => {
  await render(<SeriesForm estimate={undefined} />);
  await fireEvent.press(screen.getByTestId('series-voice'));
  expect(screen.getByText('VieNeu-TTS')).toBeTruthy();
  expect(screen.getByText('Lan (nữ)')).toBeTruthy();
  expect(screen.getByText('ZeroTTS')).toBeTruthy();
  expect(screen.getByText('Zero Linh')).toBeTruthy();
  expect(screen.getByText('Kokoro · English')).toBeTruthy();
  expect(screen.getByText('af_heart · nữ, Mỹ (mặc định)')).toBeTruthy();
});
