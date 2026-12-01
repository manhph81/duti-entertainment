// Steps of a "Lồng tiếng truyện" job (pipeline story-dub, ADR-0059): Nguồn video plays the separated sound + what was
// removed and separates again with another model; Khúc đọc edits the words read (PUT steps/lines); Giọng đọc / Render
// video run their tasks again. A job of another pipeline keeps its own panels.
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import type { DubSource, JobDetail, ScriptSection, StageRow } from '@/api/types';
import { job } from '@/lib/__tests__/fixtures';
import { stageLabel } from '@/lib/format';
import { purposeOf } from '@/lib/job';

import { StepPanel, type JobOps } from '../StepPanel';

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn(), canGoBack: () => false, setParams: jest.fn() }),
  useLocalSearchParams: () => ({}),
}));
jest.mock('@/components/media/Media', () => {
  const { Text } = jest.requireActual('react-native');
  const View = ({ src, testID }: { src: string; testID?: string }) => <Text testID={testID}>{src}</Text>;
  return { AudioView: View, VideoView: View };
});
const src: DubSource = {
  beat_id: '20261201-101010-abcd', video_id: 'dQw4w9WgXcQ', url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ', title: 'Mưa đêm', licence: 'mine',
  separator: { key: 'demucs', label: 'Demucs', at: 'x' }, video: { file: 'assets/source/video.mp4', duration_s: 95, width: 1920, height: 1080 },
  bed: { file: 'assets/source/bed.wav', duration_s: 95 }, removed: 'assets/source/removed.mp3', made_at: '2026-12-09T10:00:00',
};
let mockSource: DubSource | null = src;
jest.mock('@/queries/dub', () => ({
  useDubSource: () => ({ isPending: false, error: null, data: mockSource, refetch: jest.fn() }),
  useDubLines: () => ({ data: { story_sha: 'x', lines: [{ id: 'p01-01', para: 1, syllables: 4, pause_after_s: 0.25 }] } }),
  useSetDubMusic: () => ({ mutate: mockSetMusic, isPending: false }),
}));
const mockSetMusic = jest.fn();
jest.mock('@/queries/library', () => ({ useMusic: () => ({ data: [{ name: 'lofi-dem.wav', size: 1, mtime: 1, duration_s: 150 }] }) }));
const mockSave = jest.fn();
jest.mock('@/queries/jobs', () => ({ useSaveStep: () => ({ mutate: mockSave, isPending: false }) }));
const mockTaskOff = jest.fn((_kind: string) => '');
jest.mock('@/queries/system', () => ({ ...jest.requireActual('@/queries/system'), useTaskOff: (k: string) => mockTaskOff(k) }));
jest.mock('@/stores/feedback', () => ({ ...jest.requireActual('@/stores/feedback'), confirm: jest.fn(async () => true) }));

const STAGES = ['source', 'lines', 'voices', 'align', 'render', 'package'];
const sections = [
  { id: 'p01-01', kind: 'value', start_s: 0, end_s: 2, narration: 'hai giờ sáng', subtitle_text: '2 giờ sáng' },
  { id: 'p01-02', kind: 'value', start_s: 2, end_s: 4, narration: 'cô gọi lại', subtitle_text: 'cô gọi lại' },
] as ScriptSection[];
const dubJob = (done: number, over: Partial<JobDetail> = {}) => job({
  brief: { topic: 'Cô dâu', pipeline: 'story-dub', aspect: '9:16' },
  stages: STAGES.map((stage, i): StageRow => ({ stage, status: i < done ? 'completed' : i === done ? 'awaiting_human' : null })),
  script: { title: 'Cô dâu', duration_s: 4, sections }, ...over,
}, { stage: STAGES[done] ?? null, state: 'waiting_human' });
const ops = (): JobOps => ({ act: jest.fn(async () => {}), run: jest.fn(async () => null), acting: false, running: false });
const panel = async (d: JobDetail, stage: string, o = ops()) => {
  await render(<StepPanel d={d} ops={o} stage={stage} runnerBusy={false} mode="claude" onSelect={jest.fn()} />);
  return o;
};

beforeEach(() => {
  mockSource = src;
  mockSave.mockReset();
  mockSetMusic.mockReset();
  mockTaskOff.mockImplementation(() => '');
});

test('labels + purposes of the story-dub steps', () => {
  expect(stageLabel('source', 'story-dub')).toBe('Nguồn video');
  expect(stageLabel('lines', 'story-dub')).toBe('Khúc đọc');
  expect(stageLabel('render', 'story-dub')).toBe('Render video');
  expect(stageLabel('render')).toBe('Render');
  expect(purposeOf('source', 'story-dub')).toMatch(/tách lời/);
});

test('Nguồn video: the separated sound + what was removed, then separate again with another model (task dub_source)', async () => {
  const o = await panel(dubJob(0), 'source');
  expect(screen.getByTestId('dub-bed').props.children).toBe('/api/jobs/0006/file/assets/source/bed.wav?v=2026-12-09T10:00:00');
  expect(screen.getByTestId('dub-removed').props.children).toMatch(/assets\/source\/removed\.mp3/);
  expect(screen.getByText(/tách bằng Demucs · nguồn: video của tôi/)).toBeTruthy();
  expect(screen.getByTestId('approve')).toBeTruthy();                             // the gate: the person listens, then approves
  await fireEvent.press(screen.getByTestId('dub-source-model'));
  await fireEvent.press(screen.getByText(/^MDX-Net Inst HQ3/));
  await fireEvent.press(screen.getByTestId('dub-run-source'));
  expect(o.run).toHaveBeenCalledWith('dub_source', { job: '0006', model: 'mdx' }, expect.objectContaining({ title: 'Tách lại lời?' }));
});

test('Nguồn video: not made yet → empty state + Tải + tách; the capability off hides the button', async () => {
  mockSource = null;
  const o = await panel(dubJob(0), 'source');
  expect(screen.getByText('Chưa có nguồn video')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('dub-run-source'));
  expect(o.run).toHaveBeenCalledWith('dub_source', { job: '0006', model: 'demucs_ft' }, undefined);
  mockTaskOff.mockImplementation(() => 'Tắt ở bản hosted');
  await panel(dubJob(0), 'source');
  expect(screen.queryByTestId('dub-run-source')).toBeNull();
});

test('Khúc đọc: the story\'s words + the words read; a changed narration is saved through PUT steps/lines', async () => {
  await panel(dubJob(1), 'lines');
  expect(screen.getByText('2 giờ sáng')).toBeTruthy();
  expect(screen.getByText('nghỉ 0.25 s')).toBeTruthy();
  expect(screen.getByTestId('dub-lines-save').props.accessibilityState.disabled).toBe(true);     // nothing changed yet
  await fireEvent.changeText(screen.getByTestId('dub-narration-p01-01'), 'hai giờ sáng nay');
  await fireEvent.press(screen.getByTestId('dub-lines-save'));
  await waitFor(() => expect(mockSave).toHaveBeenCalled());
  const v = mockSave.mock.calls[0][0];
  expect(v.stage).toBe('lines');
  expect(v.data.sections).toEqual([{ ...sections[0], narration: 'hai giờ sáng nay' }, sections[1]]);
});

test('Giọng đọc / Render video: Chạy lại runs dub_voices / dub_render; Khớp chữ is the runner\'s', async () => {
  let o = await panel(dubJob(3), 'voices');
  expect(screen.getByTestId('dub-voice-p01-01').props.children).toMatch(/assets\/voice\/p01-01\.wav/);
  await fireEvent.press(screen.getByTestId('dub-run-voices'));
  expect(o.run).toHaveBeenCalledWith('dub_voices', { job: '0006' });
  await fireEvent.press(screen.getByTestId('dub-run-voices-force'));
  expect(o.run).toHaveBeenCalledWith('dub_voices', { job: '0006', force: '1' }, expect.objectContaining({ title: 'Đọc lại tất cả?' }));
  await panel(dubJob(4), 'align');
  expect(screen.getByTestId('dub-align')).toBeTruthy();
  o = await panel(dubJob(5, { files: { final: 'final.mp4' } }), 'render');
  expect(screen.getByTestId('job-video')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('dub-run-render'));
  expect(o.run).toHaveBeenCalledWith('dub_render', { job: '0006' });
});

test('a runner working on the job: the buttons wait', async () => {
  const d = dubJob(3);
  d.card.state = 'running';
  await render(<StepPanel d={d} ops={ops()} stage="voices" runnerBusy mode="claude" onSelect={jest.fn()} />);
  expect(screen.getByTestId('dub-run-voices').props.accessibilityState.disabled).toBe(true);
});

test('Nguồn video with library music (ADR-0061): the video only — nothing to listen to, nothing to separate', async () => {
  const { bed: _b, separator: _s, removed: _r, ...rest } = src;
  mockSource = { ...rest, music: 'library' };
  await panel(dubJob(0, { brief: { topic: 'Cô dâu', pipeline: 'story-dub', dub: { video_id: 'dQw4w9WgXcQ', licence: 'mine', music: 'library' } } }), 'source');
  expect(screen.getByText(/nhạc nền: nhạc thư viện \(không tách lời\)/)).toBeTruthy();
  expect(screen.queryByTestId('dub-bed')).toBeNull();
  expect(screen.queryByTestId('dub-run-source')).toBeNull();
  expect(screen.getByTestId('dub-video')).toBeTruthy();
});

test('Render video: đổi nhạc nền → PUT dub/music with the library track (ADR-0061)', async () => {
  await panel(dubJob(4, { brief: { topic: 'Cô dâu', pipeline: 'story-dub', dub: { video_id: 'dQw4w9WgXcQ', licence: 'mine', music_db: -15 } } }), 'render');
  expect(screen.getByTestId('dub-music-now').props.children).toBe('Đang dùng: tiếng của video · -15 dB');
  await fireEvent.press(screen.getByTestId('dub-music-open'));
  expect(screen.getByTestId('dub-music-save').props.accessibilityState?.disabled).toBe(true);   // nothing changed yet
  await fireEvent.press(screen.getByText('Nhạc thư viện'));
  await fireEvent.press(screen.getByTestId('dub-music-track'));
  await fireEvent.press(screen.getByText('lofi-dem.wav · 2:30'));
  await fireEvent.press(screen.getByTestId('dub-music-save'));
  await waitFor(() => expect(mockSetMusic).toHaveBeenCalled());
  expect(mockSetMusic.mock.calls[0][0]).toEqual({ music: 'library', music_track: 'lofi-dem.wav', music_db: -15 });
});
