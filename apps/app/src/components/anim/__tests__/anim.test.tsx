// Port of tests/ui/unit.mjs "anim: characters …" / "anim: production" / "anim: episode editor" (names kept; the pure
// parts are in src/lib/__tests__/anim.test.ts).
import { fireEvent, render, screen } from '@testing-library/react-native';

import type { AnimLine, AnimOverview } from '@/api/types';
import { useFeedback } from '@/stores/feedback';

import { CharactersTab } from '../Characters';
import { LinesTable, withSpeaker } from '../Lines';
import { ProductionTab } from '../Production';

const mockRun = jest.fn(async () => null);
const mockPrompt = jest.fn();
const mockCreate = jest.fn();
const mockPush = jest.fn();

jest.mock('expo-router', () => ({ useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn() }), useLocalSearchParams: () => ({}) }));
jest.mock('@/components/jobs/TaskLogHost', () => ({ useRunTask: () => ({ pending: false, run: mockRun }) }));
jest.mock('@/queries/anim', () => ({
  useSetPuppet: () => ({ mutate: jest.fn(), isPending: false }),
  useSheetPrompt: () => ({ mutate: mockPrompt, isPending: false }),
  useSheetAnswer: () => ({ mutate: jest.fn(), isPending: false }),
  useNewAnim: () => ({ mutate: mockCreate, isPending: false }),
  usePromptDir: () => ({ data: mockPromptDir.current }),
  useSetPromptDir: () => ({ mutate: mockSetDir, isPending: false }),
  useFsDirs: (path: string | null) => ({ data: mockDirs(path), isLoading: false, error: null }),
}));
const mockPromptDir: { current: { path: string | null; source: string; editable: boolean } } = {
  current: { path: '/mnt/c/PROMPT', source: 'local', editable: true },
};
const mockSetDir = jest.fn();
const mockDirs = (path: string | null) => (path === null
  ? { path: null, parent: null, images: 0, dirs: [{ name: 'Ổ C:', path: '/mnt/c' }] }
  : path === '/mnt/c'
    ? { path, parent: '/mnt', images: 0, dirs: [{ name: 'PROMPT', path: '/mnt/c/PROMPT' }] }
    : { path, parent: '/mnt/c', images: 3, dirs: [] });
jest.mock('@/queries/library', () => ({ useChannels: () => ({ data: { channels: [{ id: 'hoat-hinh', name: 'Hoạt hình' }] } }) }));
jest.mock('@/queries/series', () => ({ useEnableSeriesPublish: () => ({ mutate: jest.fn(), isPending: false }) }));
jest.mock('@/queries/channels', () => ({ usePublishAccounts: () => ({ data: undefined }) }));

beforeEach(() => { mockRun.mockClear(); mockPrompt.mockClear(); mockCreate.mockClear(); mockPush.mockClear(); });

const ov: AnimOverview = {
  puppets: [
    { id: 'niblet', name: 'Niblet', status: 'approved', voice: 'Trúc Ly', preview_v: 5, compare_v: 0 },
    { id: 'biscuit', name: 'Biscuit', status: 'approved', voice: 'Thùy Dung', preview_v: 5, compare_v: 0 },
    { id: 'frost', name: 'Frost', status: 'draft', voice: null, preview_v: 7, compare_v: 7, species: 'tuần lộc <con>' },
  ],
  voices: [{ id: 'Trúc Ly', label: 'Trúc Ly' }],
  sheets: [{ name: 'goc25.jpg', puppet: 'frost', busy: false }, { name: 'goc8.jpg', puppet: null, busy: true }],
  sheet_error: null, prompt_dir: '/mnt/c/PROMPT', engine: 'chat', backgrounds: ['park', 'room'],
  jobs: [{ id: '0031', topic: 'Hamster', cast: ['niblet', 'biscuit'], aspect: '9:16', done: 5, total: 9,
    next: { stage: 'proposal', status: 'awaiting_human', by: 'agent' }, state: null, final: true, episode: null }],
  series: [], samples: {}, tasks: [],
};

test('anim: characters (chat engine)', async () => {
  await render(<CharactersTab d={ov} />);
  expect(screen.getByText('NHÁP')).toBeTruthy();
  expect(screen.getByText('Duyệt')).toBeTruthy();                   // only the draft has it
  expect(screen.getByText('tuần lộc <con>')).toBeTruthy();
  expect(screen.getByText('So với bảng gốc')).toBeTruthy();
  expect(screen.getByText('⏳ đang vẽ…')).toBeTruthy();
  expect(screen.getByText('✓ frost')).toBeTruthy();
  await fireEvent.press(screen.getByText('Vẽ lại'));
  expect(mockPrompt).toHaveBeenCalledWith({ name: 'goc25.jpg', note: '' }, expect.anything());   // the agent chat: its task, no studio task
  expect(mockRun).not.toHaveBeenCalled();
});

test('anim: pick the PROMPT folder in the app (ADR-0035)', async () => {
  mockSetDir.mockClear();
  mockPromptDir.current = { path: null, source: 'none', editable: true };
  await render(<CharactersTab d={{ ...ov, prompt_dir: null, sheets: [] }} />);
  expect(screen.getByTestId('prompt-dir-path').props.children).toBe('Chưa chọn thư mục PROMPT');
  expect(screen.queryByTestId('prompt-dir-clear')).toBeNull();          // nothing chosen in the app yet
  await fireEvent.press(screen.getByTestId('prompt-dir-pick'));
  expect(screen.getByTestId('folder-use').props.accessibilityState).toMatchObject({ disabled: true });   // a starting point is no folder
  await fireEvent.press(screen.getByTestId('folder-Ổ C:'));
  await fireEvent.press(screen.getByTestId('folder-PROMPT'));
  expect(screen.getByText('3 ảnh trong thư mục này')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('folder-use'));
  expect(mockSetDir).toHaveBeenCalledWith('/mnt/c/PROMPT', expect.anything());
  await fireEvent.changeText(screen.getByTestId('folder-typed'), '  D:\\ve\\PROMPT ');
  await fireEvent.press(screen.getByTestId('folder-open'));
  expect(screen.getByTestId('folder-current').props.children).toBe('D:\\ve\\PROMPT');
});

test('anim: PROMPT folder from .env is locked', async () => {
  mockPromptDir.current = { path: '/mnt/d/P', source: 'env', editable: false };
  await render(<CharactersTab d={ov} />);
  expect(screen.queryByTestId('prompt-dir-pick')).toBeNull();
  expect(screen.getByText('Đang dùng STUDIO_PROMPT_DIR trong .env — xoá dòng đó để chọn trên app.')).toBeTruthy();
  mockPromptDir.current = { path: '/mnt/c/PROMPT', source: 'local', editable: true };
});

test('anim: characters (claude → task)', async () => {
  await render(<CharactersTab d={{ ...ov, engine: 'claude' }} />);
  await fireEvent.press(screen.getByText('Vẽ lại'));
  expect(mockRun).toHaveBeenCalledWith('anim_character', { sheet: 'goc25.jpg', engine: 'claude', force: '1' }, expect.objectContaining({ title: 'Vẽ lại nhân vật' }));
});

test('anim: listen to a voice (to read first)', async () => {
  await render(<CharactersTab d={ov} />);
  await fireEvent.press(screen.getByTestId('listen-niblet'));          // no try of "Trúc Ly" yet → read one line
  expect(mockRun).toHaveBeenCalledWith('tts_try', { voice: 'Trúc Ly', text: 'Chào cậu, tớ là Niblet đây! Hôm nay mình đi chơi nhé?' });
  await fireEvent.press(screen.getByTestId('listen-frost'));           // no voice picked
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Chọn một giọng trước.');
});

test('anim: production', async () => {
  await render(<ProductionTab d={ov} />);
  expect(screen.getByText('chờ duyệt: proposal')).toBeTruthy();
  expect(screen.getByText('🎬 có video')).toBeTruthy();
  expect(screen.getByTestId('cast-frost').props.accessibilityState).toMatchObject({ disabled: true });
  await fireEvent.changeText(screen.getByTestId('anim-topic'), 'Vì sao hamster phồng má?');
  await fireEvent.press(screen.getByTestId('anim-create'));
  expect(mockCreate).not.toHaveBeenCalled();                           // no cast yet
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Chọn 2–4 nhân vật.');
  await fireEvent.press(screen.getByTestId('cast-niblet'));
  await fireEvent.press(screen.getByTestId('cast-biscuit'));
  await fireEvent.press(screen.getByTestId('anim-create'));
  expect(mockCreate.mock.calls[0]![0]).toEqual({ kind: 'video', body: {
    topic: 'Vì sao hamster phồng má?', audience: null, duration: 60, channel: 'hoat-hinh', pipeline: 'animation', cast: ['niblet', 'biscuit'], aspect: '9:16', auto_approve: true, publish_auto: null,
  } });
  await fireEvent.press(screen.getByText('Xem + sửa'));
  expect(mockPush).toHaveBeenCalledWith('/anim/job/0031');
});

test('anim: series episode count 3–10 checked while typing', async () => {
  await render(<ProductionTab d={ov} />);
  await fireEvent.press(screen.getByTestId('anim-kind'));
  await fireEvent.press(screen.getByText('Series nhiều tập'));
  expect(screen.queryByTestId('anim-episodes-error')).toBeNull();          // default 3
  await fireEvent.changeText(screen.getByTestId('anim-episodes'), '2');
  expect(screen.getByTestId('anim-episodes-error')).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId('anim-episodes'), '11');
  expect(screen.getByTestId('anim-episodes-error')).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId('anim-topic'), 'Chim trĩ');
  await fireEvent.press(screen.getByTestId('cast-niblet'));
  await fireEvent.press(screen.getByTestId('cast-biscuit'));
  const before = mockCreate.mock.calls.length;
  await fireEvent.press(screen.getByTestId('anim-create'));
  expect(mockCreate.mock.calls.length).toBe(before);                        // not created, not clamped
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Series cần 3–10 tập (muốn ít hơn: chọn “1 video”).');
  await fireEvent.changeText(screen.getByTestId('anim-episodes'), '5');
  expect(screen.queryByTestId('anim-episodes-error')).toBeNull();
});

const cast = [
  { puppet: 'niblet', name: 'Niblet', voice: 'Trúc Ly', poses: ['rest', 'wave'], expressions: ['happy', 'stuffed'] },
  { puppet: 'biscuit', name: 'Biscuit', voice: 'Thùy Dung', poses: ['rest', 'point'], expressions: ['surprised'] },
];
const lines: AnimLine[] = [
  { id: 'l01', who: 'biscuit', narration: 'Ê <Niblet>!', subtitle_text: 'Ê <Niblet>!', emotion: 'surprised', pose: 'point', action: 'hop', scene: 0, line: 0, voice_s: 2.8, voice_ok: true },
  { id: 'l02', who: 'niblet', narration: 'hai cái túi', subtitle_text: '2 cái túi', emotion: 'stuffed', pose: 'wave', action: null, scene: 0, line: 1, voice_ok: false },
];

test('anim: episode editor', async () => {
  const onChange = jest.fn();
  await render(<LinesTable lines={lines} cast={cast} drafts={{}} disabled={false} onChange={onChange} />);
  expect(screen.getByDisplayValue('Ê <Niblet>!')).toBeTruthy();
  expect(screen.getByDisplayValue('2 cái túi')).toBeTruthy();          // its own subtitles box (numbers as digits)
  expect(screen.getByText('má phồng')).toBeTruthy();
  expect(screen.getByText('nhảy')).toBeTruthy();
  expect(screen.getByText(/chưa có giọng/)).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId('words-l01'), 'Ê Niblet ơi!');
  expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ id: 'l01', narration: 'Ê Niblet ơi!' }));
  // a new speaker: a face / arm he does not have becomes his first one
  const d = withSpeaker({ id: 'l01', who: 'biscuit', narration: 'x', subtitle_text: 'x', emotion: 'surprised', pose: 'rest', action: 'hop' }, cast, 'niblet');
  expect(d).toMatchObject({ who: 'niblet', emotion: 'happy', pose: 'rest', action: 'hop' });
});
