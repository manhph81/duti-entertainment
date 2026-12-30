// Panels of a music-lyric job (ADR-0065): the lines are edited and saved, typing survives a reload of the same lines.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import * as api from '@/api/dub';
import type { JobDetail, MusicLyricWords } from '@/api/types';
import { card, job } from '@/lib/__tests__/fixtures';
import { keys } from '@/queries/keys';

import { MusicLyricStepPanel } from '../MusicLyricSteps';

jest.mock('@/api/dub');
jest.mock('../JobPanels', () => ({ RenderPanel: () => null }));
const mocked = jest.mocked(api);

const WORDS: MusicLyricWords = { source: 'whisper', lines: [{ start: 1, end: 3, text: 'Màn đêm đến' }, { start: 4, end: 6, text: 'cùng bầu trời' }] };
const detail = (look = {}): JobDetail => ({
  ...job(), card: card({ id: '0068', state: null }), tasks: [], brief: { music_lyric: look },
} as unknown as JobDetail);

function show(d: JobDetail, stage: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const ui = (x: JobDetail) => <QueryClientProvider client={qc}><MusicLyricStepPanel d={x} stage={stage} /></QueryClientProvider>;
  return { qc, ui, view: render(ui(d)) };
}

beforeEach(() => jest.resetAllMocks());

test('edited lines are saved with their times; the same lines read again keep the typing', async () => {
  mocked.lyricWords.mockImplementation(async () => structuredClone(WORDS));
  mocked.saveLyricWords.mockResolvedValue({ reply: 'đã lưu' });
  const { qc, view } = show(detail(), 'align');
  await view;
  await fireEvent.changeText(await screen.findByTestId('ml-line-1'), 'cùng cả bầu trời');
  await act(async () => { await qc.invalidateQueries({ queryKey: keys.jobs.all }); });
  expect(screen.getByTestId('ml-line-1').props.value).toBe('cùng cả bầu trời');
  await fireEvent.press(screen.getByTestId('ml-words-save'));
  await waitFor(() => expect(mocked.saveLyricWords).toHaveBeenCalledWith('0068', {
    lines: [{ start: 1, end: 3, text: 'Màn đêm đến' }, { start: 4, end: 6, text: 'cùng cả bầu trời' }],
  }));
});

test('a load error is shown, not "chưa có lời"', async () => {
  mocked.lyricWords.mockRejectedValue(new Error('gateway tắt'));
  await show(detail(), 'align').view;
  expect(await screen.findByText('gateway tắt')).toBeTruthy();
  expect(screen.queryByText('Chưa có lời đã khớp')).toBeNull();
});

test('render: the look of the job is what is applied', async () => {
  mocked.saveLyricStyle.mockResolvedValue({ reply: 'ok' });
  await show(detail({ lyric_style: 'pop_center', lyric_pos: 'top', strip_accents: true }), 'render').view;
  await fireEvent.press(screen.getByTestId('ml-style-save'));
  await waitFor(() => expect(mocked.saveLyricStyle).toHaveBeenCalledWith('0068', { lyric_style: 'pop_center', lyric_pos: 'top', strip_accents: true }));
});
