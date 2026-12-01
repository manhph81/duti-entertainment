// Port of tests/ui/unit.mjs "karaoke: scored take" / "karaoke: scoring / empty" / "karaoke: rescore button" (names kept).
import { fireEvent, render, screen } from '@testing-library/react-native';

import type { BeatTake } from '@/api/types';

import { TakeCard, TakeList } from '../Takes';

jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }), useLocalSearchParams: () => ({}) }));
jest.mock('@/queries/beat', () => ({ useTakeAct: () => ({ mutate: jest.fn(), mutateAsync: jest.fn(), isPending: false }) }));

const id = 'ngã-3';
const scored = {
  n: 3, created_at: '2026-12-01T09:00:00', start_s: 10, duration_s: 60, has_mix: true, scored_at: 'y',
  score: {
    total: 72, pitch: null, rhythm: 80, completeness: 60, pitched: false, offset_ms: -250, comment: 'Bài rap', from_s: 10, to_s: 70,
    worst: [{ from_s: 30, to_s: 35, text: 'chưa hát đoạn này' }], chart: { step_s: 0.1, from_s: 10, ref: [60, 61], take: [60, 60] },
  },
} as unknown as BeatTake;

test('karaoke: scored take', async () => {
  const onSeek = jest.fn();
  await render(<TakeCard id={id} t={scored} onScore={jest.fn()} onSeek={onSeek} />);
  expect(screen.getByText('72')).toBeTruthy();
  expect(screen.getByText(/Cao độ/)).toBeTruthy();
  expect(screen.getByText(/250 ms/)).toBeTruthy();
  await fireEvent.press(screen.getByText(/0:30/));                 // "Cần luyện ▶ 0:30" plays the mix from there
  expect(onSeek).toHaveBeenCalledWith(3, 30);
});

test('karaoke: scoring / empty', async () => {
  await render(<TakeCard id={id} t={{ ...scored, score: null, scoring: true }} onScore={jest.fn()} />);
  expect(screen.getByText(/Đang chấm/)).toBeTruthy();
  await render(<TakeList id={id} takes={[]} onScore={jest.fn()} />);
  expect(screen.getByText(/Chưa hát/)).toBeTruthy();
});

test('karaoke: rescore button', async () => {
  const onScore = jest.fn();
  await render(<TakeCard id={id} t={scored} onScore={onScore} />);
  await fireEvent.press(screen.getByTestId('take-rescore-3'));
  expect(onScore).toHaveBeenCalledWith(scored);
  await render(<TakeCard id={id} t={{ ...scored, scoring: true }} onScore={onScore} />);
  expect(screen.queryByTestId('take-rescore-3')).toBeNull();
});
