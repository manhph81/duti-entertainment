import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { useFeedback } from '@/stores/feedback';

import Create from '../../../../app/create';

const mockReplace = jest.fn();
const mockMutate = jest.fn();

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: mockReplace, back: jest.fn() }),
  useLocalSearchParams: () => ({ channel: 'main' }),
}));
jest.mock('@/queries/library', () => ({
  useChannels: () => ({ data: { default: null, channels: [{ id: 'main', name: 'Kênh chính', defaults: { audience: 'Gen Z', duration_s: 45 } }] } }),
  useCharacters: () => ({ data: [{ id: 'duti', name: 'Duti', voice: 'binh' }] }),
  useMusic: () => ({ data: [{ name: 'lofi.mp3', size: 1, mtime: 1, duration_s: 120 }] }),
  useVoices: () => ({ data: { tts: { provider: 'vieneu', voice: 'Bình' }, lists: { vieneu: { voices: [{ id: 'lan' }] }, zerotts: { voices: [{ id: 'zero_linh', label: 'Zero Linh' }] } } } }),
  useEngines: () => ({ data: undefined }),
}));
jest.mock('@/queries/system', () => ({
  useStatus: () => ({ data: { creative_mode: 'claude', quota: { today: 1, limit: 5 }, gates: ['proposal', 'assets'] } }),
  useCapability: () => mockCapOn,
}));
let mockCapOn = true;
jest.mock('@/queries/anim', () => ({
  useAnim: () => ({ data: { puppets: [
    { id: 'frost', name: 'Frost', status: 'approved', voice: 'Bình', view_box: [0, 0] },
    { id: 'niblet', name: 'Niblet', status: 'approved', voice: 'Lan', view_box: [0, 0] },
    { id: 'zip', name: 'Zip', status: 'draft', voice: '', view_box: [0, 0] }] } }),
}));
jest.mock('@/queries/jobs', () => ({ useCreateJob: () => ({ mutate: mockMutate, isPending: false }) }));
const mockSkill = jest.fn();
jest.mock('@/queries/series', () => ({
  useOutlineSkill: (which: string, open: boolean) => {
    mockSkill(which, open);
    return open ? { data: { name: `${which}.md`, path: `skills/directors/${which}.md`, text: '# Director: truyện ngắn', chars: 22 } } : {};
  },
}));
jest.mock('@/queries/channels', () => ({
  usePublishAccounts: () => ({ data: { platforms: { youtube: { connected: true }, facebook: { connected: true }, tiktok: { connected: false } } } }),
}));

beforeEach(() => {
  mockCapOn = true;
  mockMutate.mockReset();
  mockReplace.mockReset();
});

test('Tạo video: ?channel= pre-fills, a library track is the default music, the body is sent and the job opens', async () => {
  await render(<Create />);
  await waitFor(() => expect(screen.getByTestId('audience').props.value).toBe('Gen Z'));
  expect(screen.getByTestId('duration').props.value).toBe('45');
  expect(screen.getByText(/Hôm nay: 1\/5 video/)).toBeTruthy();
  expect(screen.getByText(/Cổng duyệt: proposal, assets/)).toBeTruthy();

  await fireEvent.press(screen.getByTestId('create-submit'));            // no topic yet
  expect(mockMutate).not.toHaveBeenCalled();
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Chủ đề cần ít nhất 3 ký tự.');

  await fireEvent.changeText(screen.getByTestId('topic'), 'Não làm gì khi ngủ?');
  await fireEvent.press(screen.getByTestId('auto-approve'));
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate.mock.calls[0][0]).toEqual({
    topic: 'Não làm gì khi ngủ?', audience: 'Gen Z', duration: 45, character: null, channel: 'main', music: null, music_track: 'lofi.mp3',
    engine: null, model: null, claude_model: null, voice: null, auto_approve: true, publish_auto: null,
  });
  mockMutate.mock.calls[0][1].onSuccess({ job: '0007', reply: '🎬 Đã nhận job #0007', notes: ['Kênh: main'] });
  expect(mockReplace).toHaveBeenCalledWith('/videos/0007');
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('🎬 Đã nhận job #0007\nKênh: main');
});

test('Tạo video: ô Tự đăng (ADR-0036) — platforms + YouTube privacy go in the body, none ticked is refused', async () => {
  await render(<Create />);
  await waitFor(() => expect(screen.getByTestId('audience').props.value).toBe('Gen Z'));
  await fireEvent.changeText(screen.getByTestId('topic'), 'Não làm gì khi ngủ?');
  expect(screen.queryByTestId('auto-publish-youtube')).toBeNull();          // off by default
  await fireEvent.press(screen.getByTestId('auto-publish-on'));
  expect(screen.getByText('TikTok — chưa kết nối (Hướng dẫn đăng bài)')).toBeTruthy();
  for (const p of ['youtube', 'facebook', 'tiktok']) await fireEvent.press(screen.getByTestId(`auto-publish-${p}`));
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate).not.toHaveBeenCalled();
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Tự đăng: chọn ít nhất một nền tảng.');
  await fireEvent.press(screen.getByTestId('auto-publish-youtube'));
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate.mock.calls[0][0].publish_auto).toEqual({ platforms: ['youtube'] });
});


test('Tạo video: Loại video (ADR-0043) — 📖 Truyện sends mode story, 🎬 Hoạt hình sends the cast + format and hides voice / music', async () => {
  await render(<Create />);
  await waitFor(() => expect(screen.getByTestId('audience').props.value).toBe('Gen Z'));
  await fireEvent.press(screen.getByTestId('video-kind'));
  await fireEvent.press(screen.getByText('📖 Truyện ngắn hư cấu'));
  expect(screen.getByText('Ý tưởng truyện')).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId('topic'), 'Chàng shipper giao nhầm bánh cưới');
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate.mock.calls[0][0]).toMatchObject({ mode: 'story', topic: 'Chàng shipper giao nhầm bánh cưới', music_track: 'lofi.mp3' });

  await fireEvent.press(screen.getByTestId('video-kind'));
  await fireEvent.press(screen.getByText('🎬 Hoạt hình 2D'));
  expect(screen.getByTestId('anim-fields')).toBeTruthy();
  expect(screen.queryByTestId('music-track')).toBeNull();                    // the puppets speak with their own voices
  expect(screen.queryByText('Giọng đọc')).toBeNull();
  await fireEvent.press(screen.getByTestId('create-submit'));                // no cast yet
  expect(mockMutate).toHaveBeenCalledTimes(1);
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Hoạt hình 2D: chọn 2–4 nhân vật.');
  await fireEvent.press(screen.getByTestId('cast-frost'));
  await fireEvent.press(screen.getByTestId('cast-niblet'));
  await fireEvent.press(screen.getByTestId('create-submit'));
  const body = mockMutate.mock.calls[1][0];
  expect(body).toMatchObject({ pipeline: 'animation', cast: ['frost', 'niblet'], aspect: '9:16', topic: 'Chàng shipper giao nhầm bánh cưới' });
  expect(body).not.toHaveProperty('mode');
  expect(body).not.toHaveProperty('music_track');
});

test('Tạo video: sườn kịch bản & nhân vật (ADR-0048) — optional, sent when typed, too long refused, hidden for a cartoon', async () => {
  await render(<Create />);
  await waitFor(() => expect(screen.getByTestId('audience').props.value).toBe('Gen Z'));
  expect(screen.getByText('Sườn kịch bản & nhân vật (tuỳ chọn)')).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId('topic'), 'Não làm gì khi ngủ?');
  await fireEvent.changeText(screen.getByTestId('create-outline-text'), 'x'.repeat(12001));
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate).not.toHaveBeenCalled();
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Sườn kịch bản tối đa 12000 ký tự (đang có 12001).');
  await fireEvent.changeText(screen.getByTestId('create-outline-text'), 'Ý 1: dọn rác\nÝ 2: trí nhớ');
  expect(screen.getByTestId('create-outline-count')).toHaveTextContent('25/12000 ký tự · ≈ 8 âm tiết · đọc ≈ 2 giây');
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate.mock.calls[0][0]).toMatchObject({ topic: 'Não làm gì khi ngủ?', outline: 'Ý 1: dọn rác\nÝ 2: trí nhớ' });

  await fireEvent.press(screen.getByTestId('video-kind'));
  await fireEvent.press(screen.getByText('🎬 Hoạt hình 2D'));
  expect(screen.queryByTestId('create-outline')).toBeNull();
});

test('Tạo video: "Xem prompt mẫu" opens the example outlines of a story (outline-story-single.md), only for 📖 Truyện', async () => {
  await render(<Create />);
  expect(screen.queryByTestId('create-outline-skill')).toBeNull();               // 📚 Kiến thức: no story skill
  await fireEvent.press(screen.getByTestId('video-kind'));
  await fireEvent.press(screen.getByText('📖 Truyện ngắn hư cấu'));
  expect(mockSkill).not.toHaveBeenCalledWith('story_single', true);             // read only when the window opens
  await fireEvent.press(screen.getByTestId('create-outline-skill'));
  expect(mockSkill).toHaveBeenLastCalledWith('story_single', true);
  expect(screen.getByTestId('create-outline-skill-text').props.children).toBe('# Director: truyện ngắn');
  expect(screen.getByText('Sườn mẫu · 📖 Truyện ngắn lẻ')).toBeTruthy();
});

test('Tạo video: 📖 Truyện may run up to 12 minutes (ADR-0050) — presets, machine estimate, body; not for a knowledge video', async () => {
  await render(<Create />);
  await waitFor(() => expect(screen.getByTestId('audience').props.value).toBe('Gen Z'));
  expect(screen.queryByTestId('duration-long')).toBeNull();
  await fireEvent.press(screen.getByTestId('video-kind'));
  await fireEvent.press(screen.getByText('📖 Truyện ngắn hư cấu'));
  expect(screen.queryByTestId('duration-long-estimate')).toBeNull();                 // 45 s: a Short
  await fireEvent.press(screen.getByTestId('duration-long-600'));
  expect(screen.getByTestId('duration').props.value).toBe('600');
  expect(screen.getByTestId('duration-long-estimate').props.children).toContain('≈ 34 ảnh AI');
  await fireEvent.changeText(screen.getByTestId('topic'), 'Chàng shipper giao nhầm bánh cưới');
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate.mock.calls[0][0]).toMatchObject({ mode: 'story', duration: 600 });
});

test('Tạo video: Ngôn ngữ (ADR-0049) — only for 📖 Truyện; English sends language en, lists Kokoro voices, counts words', async () => {
  await render(<Create />);
  await waitFor(() => expect(screen.getByTestId('audience').props.value).toBe('Gen Z'));
  expect(screen.queryByTestId('language')).toBeNull();                           // 📚 Kiến thức: Vietnamese only
  await fireEvent.press(screen.getByTestId('video-kind'));
  await fireEvent.press(screen.getByText('📖 Truyện ngắn hư cấu'));
  await fireEvent.press(screen.getByTestId('language'));
  await fireEvent.press(screen.getByText('🇬🇧 English'));
  await fireEvent.press(screen.getByTestId('voice'));
  expect(screen.queryByText('lan')).toBeNull();                                   // the VieNeu voices are gone
  await fireEvent.press(screen.getByText('bf_emma · nữ, Anh'));
  await fireEvent.press(screen.getByTestId('duration-long-600'));
  expect(screen.getByTestId('duration-long-estimate').props.children).toContain('≈ 1500 từ tiếng Anh lời đọc');
  await fireEvent.changeText(screen.getByTestId('topic'), 'The wrong wedding cake');
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate.mock.calls[0][0]).toMatchObject({ mode: 'story', language: 'en', voice: 'bf_emma', topic: 'The wrong wedding cake' });

  await fireEvent.press(screen.getByTestId('video-kind'));                       // back to a knowledge video: Vietnamese again
  await fireEvent.press(screen.getByText('📚 Kiến thức có nguồn'));
  expect(screen.queryByTestId('language')).toBeNull();
  await fireEvent.changeText(screen.getByTestId('duration'), '60');               // a knowledge video: ≤ 180 s
  await fireEvent.press(screen.getByTestId('create-submit'));
  expect(mockMutate.mock.calls[1][0]).not.toHaveProperty('language');
  expect(mockMutate.mock.calls[1][0].voice).toBeNull();                          // a Kokoro voice is not sent for Vietnamese
});

test('Tạo video: 🎬 Hoạt hình 2D is not offered where the profile cannot render it', async () => {
  mockCapOn = false;
  await render(<Create />);
  await fireEvent.press(screen.getByTestId('video-kind'));
  expect(screen.getByText('📖 Truyện ngắn hư cấu')).toBeTruthy();
  expect(screen.queryByText('🎬 Hoạt hình 2D')).toBeNull();
});

test('Tạo video: giọng đọc hiển thị đủ các thư viện (VieNeu-TTS, ZeroTTS, Kokoro · English)', async () => {
  await render(<Create />);
  await fireEvent.press(screen.getByTestId('voice'));
  expect(screen.getByText('VieNeu-TTS')).toBeTruthy();
  expect(screen.getByText('lan')).toBeTruthy();
  expect(screen.getByText('ZeroTTS')).toBeTruthy();
  expect(screen.getByText('Zero Linh')).toBeTruthy();
  expect(screen.getByText('Kokoro · English')).toBeTruthy();
  expect(screen.getByText('af_heart · nữ, Mỹ (mặc định)')).toBeTruthy();
});
