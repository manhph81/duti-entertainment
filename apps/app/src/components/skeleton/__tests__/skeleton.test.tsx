import { act, render, renderHook, screen } from '@testing-library/react-native';

import { SkeletonTable } from '../Skeleton';
import { firstShown, markHydrated, MIN_SHOWN_MS, SHOW_AFTER_MS, useSkeleton } from '../useSkeleton';

const tick = (ms: number) => act(() => jest.advanceTimersByTime(ms));

beforeEach(() => jest.useFakeTimers());
afterEach(() => {
  jest.useRealTimers();
  markHydrated(false);
});

test('first render of the app (static page + hydration): skeleton at once', async () => {
  markHydrated(false);
  const { result } = await renderHook(() => useSkeleton(true));
  expect(result.current).toBe(true);
});

test('later screens: skeleton only after 150 ms, kept 300 ms once shown', async () => {
  markHydrated(true);
  const { result, rerender } = await renderHook(({ p }: { p: boolean }) => useSkeleton(p), { initialProps: { p: true } });
  expect(result.current).toBe(false);
  await tick(SHOW_AFTER_MS);
  expect(result.current).toBe(true);
  await rerender({ p: false });
  expect(result.current).toBe(true);                         // data came back fast: still shown (no flicker)
  await tick(MIN_SHOWN_MS);
  expect(result.current).toBe(false);
});

test('fast answer: no skeleton at all', async () => {
  markHydrated(true);
  const { result, rerender } = await renderHook(({ p }: { p: boolean }) => useSkeleton(p), { initialProps: { p: true } });
  await tick(SHOW_AFTER_MS - 50);
  await rerender({ p: false });
  await tick(1000);
  expect(result.current).toBe(false);
});

test('a background refetch (data already there) never brings the skeleton back', async () => {
  markHydrated(true);
  const { result, rerender } = await renderHook(({ p }: { p: boolean }) => useSkeleton(p), { initialProps: { p: false } });
  await rerender({ p: false });                               // isPending stays false while isFetching
  await tick(1000);
  expect(result.current).toBe(false);
});

test('SkeletonTable: one "Đang tải" label for screen readers', async () => {
  await render(<SkeletonTable rows={3} columns={2} />);
  expect(screen.getByLabelText('Đang tải')).toBeTruthy();
  expect(screen.queryAllByTestId('skeleton')).toHaveLength(0);               // the pieces are hidden from screen readers
  expect(screen.getAllByTestId('skeleton', { includeHiddenElements: true })).toHaveLength(6);
});

test('a screen rendered from the static HTML keeps its skeleton even when it hydrates after the root layout', () => {
  // async route: its chunk hydrates after the root layout mounted (markHydrated already called); while React
  // hydrates it (server snapshot) the skeleton must stay, or the first client render differs from the HTML (#418)
  expect(firstShown(true, { hydrating: true, hydrated: true })).toBe(true);
  expect(firstShown(true, { hydrating: false, hydrated: false })).toBe(true);   // native: first launch
  expect(firstShown(true, { hydrating: false, hydrated: true })).toBe(false);   // screen opened later: wait 150 ms
  expect(firstShown(false, { hydrating: true, hydrated: false })).toBe(false);  // data already there
});
