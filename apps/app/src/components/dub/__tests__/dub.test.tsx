// Lồng tiếng truyện (ADR-0059, STORY-DUB-PLAN D6): the form sends the story-dub body and opens the job; a "chỉ dùng riêng"
// video turns Tự đăng off; /dub?beat=<id> (button on Tách beat) opens with that song; Danh sách keeps the story-dub jobs.
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { useFeedback } from '@/stores/feedback';

import Dub from '../../../../app/dub';

const mockReplace = jest.fn();
const mockMutate = jest.fn();
const mockRun = jest.fn();
let mockParams: Record<string, string> = {};

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: mockReplace, back: jest.fn(), setParams: jest.fn() }),
  useLocalSearchParams: () => mockParams,
}));
jest.mock('@/queries/beat', () => ({
  useBeats: () => ({ data: { status: {}, installing: false, items: [
    { id: '20261201-101010-abcd', title: 'Mưa đêm', created_at: '', busy: false, has_source: true, has_beat: true, has_video: true,
      source: { kind: 'youtube', duration_s: 60 } },
    { id: '20261201-101010-ffff', title: 'File nhạc', created_at: '', busy: false, has_source: true, has_beat: true, has_video: false,
      source: { kind: 'file' } },
  ] } }),
}));
jest.mock('@/queries/library', () => ({
  useChannels: () => ({ data: { default: null, channels: [] } }),
  useMusic: () => ({ data: [{ name: 'lofi-dem.wav', size: 1, mtime: 1, duration_s: 150 }] }),
  useVoices: () => ({ data: { tts: { provider: 'vieneu', voice: 'Trúc Ly' }, lists: { vieneu: { voices: [{ id: 'Bình' }] }, zerotts: { voices: [{ id: 'zero_linh', label: 'Zero Linh' }] } },
    samples: [{ provider: 'vieneu', voice: 'Bình', name: 'binh-1', mtime: 5, audio_s: 7 }] } }),
}));
jest.mock('@/queries/jobs', () => ({
  useCreateJob: () => ({ mutate: mockMutate, isPending: false }),
  useJobs: () => ({ isPending: false, data: { items: [
    { id: '0031', topic: 'Cô dâu', view: 'review', pipeline: 'story-dub', done: 1, total: 6, updated: 1 },
    { id: '0030', topic: 'Não ngủ', view: 'done', pipeline: 'shorts-viral', done: 9, total: 9, updated: 1 },
  ], total: 2, page: 1, pages: 1 } }),
}));
jest.mock('@/queries/system', () => ({ useTaskOff: () => '' }));
jest.mock('@/queries/channels', () => ({ usePublishAccounts: () => ({ data: { platforms: {} } }) }));
jest.mock('@/components/jobs/TaskLogHost', () => ({ useRunTask: () => ({ pending: false, run: mockRun }) }));

const STORY = '# Cô dâu bỏ trốn\n\nAnh ấy đi rồi. Cô khóc!\n\nHai giờ sáng, cô gọi lại.';

beforeEach(() => {
  mockParams = {};
  mockMutate.mockReset();
  mockReplace.mockReset();
  mockRun.mockReset();
});

test('Tạo: story + YouTube link + licence → POST /api/jobs story-dub body, the job opens', async () => {
  await render(<Dub />);
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(mockMutate).not.toHaveBeenCalled();
  expect(useFeedback.getState().toasts.at(-1)?.text).toMatch(/Tiêu đề truyện/);

  await fireEvent.changeText(screen.getByTestId('dub-story'), STORY);
  expect(screen.getByTestId('dub-topic').props.value).toBe('Cô dâu bỏ trốn');      // "# Title" fills the title
  expect(screen.getByTestId('dub-estimate').props.children).toMatch(/16 âm tiết · 4 câu · 3 đoạn · ≈ 6 giây giọng đọc/);
  await fireEvent.changeText(screen.getByTestId('dub-link'), 'https://youtu.be/dQw4w9WgXcQ');
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Chọn nguồn quyền dùng của video.');

  await fireEvent.press(screen.getByText('Video của tôi'));
  await fireEvent.press(screen.getByTestId('dub-aspect'));
  await fireEvent.press(screen.getByText('16:9 ngang (YouTube)'));
  await fireEvent.press(screen.getByTestId('dub-fit'));
  await fireEvent.press(screen.getByText('Cắt giữa'));
  await fireEvent.press(screen.getByTestId('dub-voice'));
  await fireEvent.press(screen.getByText('Bình'));
  await fireEvent.press(screen.getByTestId('dub-subtitles'));
  for (let i = 0; i < 3; i += 1) await fireEvent.press(screen.getByTestId('dub-music-down'));
  expect(screen.getByTestId('dub-music-db').props.children).toBe('-15 dB');
  await fireEvent.changeText(screen.getByTestId('dub-start'), '4');
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(mockMutate.mock.calls[0][0]).toEqual({
    topic: 'Cô dâu bỏ trốn', pipeline: 'story-dub', story: STORY, aspect: '16:9', voice: 'Bình', channel: null, auto_approve: false,
    dub: { link: 'https://youtu.be/dQw4w9WgXcQ', licence: 'mine', fit_mode: 'crop', music_db: -15, subtitles: false, start_s: 4 },
    publish_auto: null,
  });
  mockMutate.mock.calls[0][1].onSuccess({ job: '0031', reply: '🎬 Đã nhận job #0031', notes: [] });
  expect(mockReplace).toHaveBeenCalledWith('/videos/0031');
});

test('Tạo: Đọc thử reads the first paragraph with the picked voice; the latest try of that voice plays', async () => {
  await render(<Dub />);
  await fireEvent.changeText(screen.getByTestId('dub-story'), 'Đoạn một.\n\nĐoạn hai.');
  await fireEvent.press(screen.getByTestId('dub-voice'));
  await fireEvent.press(screen.getByText('Bình'));
  expect(screen.getByTestId('dub-voice-sample')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('dub-voice-try'));
  expect(mockRun).toHaveBeenCalledWith('tts_try', { provider: 'vieneu', voice: 'Bình', text: 'Đoạn một.' });
});

test('Tạo: "chỉ dùng riêng" turns Tự đăng off (never posted) and sends no publish_auto', async () => {
  await render(<Dub />);
  await fireEvent.press(screen.getByTestId('auto-publish-on'));
  expect(screen.getByTestId('auto-publish-youtube')).toBeTruthy();
  await fireEvent.press(screen.getByText('Chỉ dùng riêng (không đăng)'));
  expect(screen.queryByTestId('auto-publish-on')).toBeNull();
  expect(screen.getByTestId('auto-publish-off')).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId('dub-story'), STORY);
  await fireEvent.changeText(screen.getByTestId('dub-link'), 'https://youtu.be/dQw4w9WgXcQ');
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(mockMutate.mock.calls[0][0].dub.licence).toBe('private');
  expect(mockMutate.mock.calls[0][0].publish_auto).toBeNull();
  await fireEvent.press(screen.getByText('Có giấy phép'));                     // licensed again: the box is back, off
  expect(screen.getByTestId('auto-publish-on').props.accessibilityState.checked).toBe(false);
});

test('Tạo: /dub?beat=<id> picks that Tách beat song; a 1-minute video under a long story warns about the loops', async () => {
  mockParams = { beat: '20261201-101010-abcd' };
  await render(<Dub />);
  await waitFor(() => expect(screen.getByTestId('dub-beat')).toBeTruthy());
  expect(screen.getByText('Mưa đêm · 1:00 · có video')).toBeTruthy();
  expect(screen.queryByText(/File nhạc/)).toBeNull();                            // a file without video is not offered
  await fireEvent.changeText(screen.getByTestId('dub-story'), `# Dài\n\n${'một hai ba bốn năm. '.repeat(200)}`);
  expect(screen.getByTestId('dub-loops').props.children).toMatch(/lặp ≈ \d+ vòng/);
  await fireEvent.press(screen.getByText('Video của tôi'));
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(mockMutate.mock.calls[0][0].dub).toEqual({ beat_id: '20261201-101010-abcd', licence: 'mine', fit_mode: 'blur', music_db: -12, subtitles: true });
  expect(mockMutate.mock.calls[0][0].topic).toBe('Dài');
});

test('Danh sách: only the story-dub jobs', async () => {
  mockParams = { tab: 'danh-sach' };
  await render(<Dub />);
  expect(screen.getByText('#0031')).toBeTruthy();
  expect(screen.queryByText('#0030')).toBeNull();
});

test('Tạo: nhạc nền = nhạc thư viện sends the track (ADR-0061); tiếng của video is the default', async () => {
  await render(<Dub />);
  await fireEvent.changeText(screen.getByTestId('dub-story'), STORY);
  await fireEvent.changeText(screen.getByTestId('dub-link'), 'https://youtu.be/dQw4w9WgXcQ');
  await fireEvent.press(screen.getByText('Video của tôi'));
  expect(screen.queryByTestId('dub-music-track')).toBeNull();
  await fireEvent.press(screen.getByText('Nhạc thư viện'));
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(mockMutate.mock.calls[0][0].dub).toMatchObject({ music: 'library' });             // no track: the studio picks
  expect(mockMutate.mock.calls[0][0].dub.music_track).toBeUndefined();
  await fireEvent.press(screen.getByTestId('dub-music-track'));
  await fireEvent.press(screen.getByText('lofi-dem.wav · 2:30'));
  expect(screen.getByTestId('dub-music-play')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(mockMutate.mock.calls[1][0].dub).toMatchObject({ music: 'library', music_track: 'lofi-dem.wav', music_db: -12 });
  await fireEvent.press(screen.getByText('Tiếng của video'));
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(mockMutate.mock.calls[2][0].dub.music).toBeUndefined();
});

test('Tạo: an English story (ADR-0062) — counted in words, the Kokoro voices, language in the body', async () => {
  await render(<Dub />);
  await fireEvent.press(screen.getByTestId('dub-language'));
  await fireEvent.press(screen.getByText('🇬🇧 English'));
  await fireEvent.changeText(screen.getByTestId('dub-story'), '# The letter\n\nMia waited three years. She did not open it.');
  expect(screen.getByTestId('dub-estimate').props.children).toMatch(/11 từ · 3 câu · 2 đoạn/);
  await fireEvent.press(screen.getByTestId('dub-voice'));
  expect(screen.queryByText('Bình')).toBeNull();                       // no Vietnamese voice for an English story
  await fireEvent.press(screen.getByText('am_puck · nam, Mỹ, tinh nghịch'));
  await fireEvent.changeText(screen.getByTestId('dub-link'), 'https://youtu.be/dQw4w9WgXcQ');
  await fireEvent.press(screen.getByText('Video của tôi'));
  await fireEvent.press(screen.getByTestId('dub-submit'));
  expect(mockMutate.mock.calls[0][0]).toMatchObject({ topic: 'The letter', pipeline: 'story-dub', language: 'en', voice: 'am_puck' });
});

test('Tạo: giọng đọc hiển thị đủ các thư viện (VieNeu-TTS, ZeroTTS, Kokoro · English) và đọc thử đúng provider', async () => {
  await render(<Dub />);
  await fireEvent.press(screen.getByTestId('dub-voice'));
  expect(screen.getByText('VieNeu-TTS')).toBeTruthy();
  expect(screen.getByText('Bình')).toBeTruthy();
  expect(screen.getByText('ZeroTTS')).toBeTruthy();
  expect(screen.getByText('Zero Linh')).toBeTruthy();
  expect(screen.getByText('Kokoro · English')).toBeTruthy();
  expect(screen.getByText('af_heart · nữ, Mỹ (mặc định)')).toBeTruthy();
  await fireEvent.press(screen.getByText('Zero Linh'));
  await fireEvent.press(screen.getByTestId('dub-voice-try'));
  expect(mockRun).toHaveBeenCalledWith('tts_try', { provider: 'zerotts', voice: 'zero_linh' });
});
