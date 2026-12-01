// The job page card of tự đăng (ADR-0036): "Duyệt & đăng" asks first, then approves; nothing for a job without it.
import { fireEvent, render, screen } from '@testing-library/react-native';

import type { AutoPublishView } from '@/api/types';
import { useFeedback } from '@/stores/feedback';

import { AutoPublishCard } from '../AutoPublishCard';

const mockAct = jest.fn();
const mockView: { current: AutoPublishView | undefined } = { current: undefined };
jest.mock('@/queries/jobs', () => ({
  usePublishAuto: () => ({ data: mockView.current }),
  usePublishAutoAct: () => ({ mutate: mockAct, isPending: false }),
}));

beforeEach(() => { mockAct.mockReset(); });

test('no card without tự đăng', async () => {
  mockView.current = { job: '0009', enabled: false, state: null };
  await render(<AutoPublishCard job="0009" />);
  expect(screen.queryByTestId('auto-publish-card')).toBeNull();
});

test('waiting: no approve button yet, can be turned off', async () => {
  mockView.current = { job: '0009', enabled: true, state: 'waiting', platforms: ['youtube'] };
  await render(<AutoPublishCard job="0009" />);
  expect(screen.queryByTestId('auto-publish-approve')).toBeNull();
  await fireEvent.press(screen.getByTestId('auto-publish-stop'));
  expect(useFeedback.getState().dialog?.title).toBe('Tắt tự đăng?');
  useFeedback.getState().answer(true);
  await new Promise((r) => setTimeout(r, 0));
  expect(mockAct.mock.calls[0][0]).toBe('stop');
});

test('done: "Duyệt & đăng" confirms, then approves', async () => {
  mockView.current = { job: '0009', enabled: true, state: 'awaiting_approval', done: true, platforms: ['youtube', 'facebook'] };
  await render(<AutoPublishCard job="0009" />);
  expect(screen.getByTestId('auto-publish-line').props.children).toContain('YouTube · Facebook');
  await fireEvent.press(screen.getByTestId('auto-publish-approve'));
  expect(useFeedback.getState().dialog?.title).toBe('Duyệt & đăng?');
  useFeedback.getState().answer(false);                                   // cancelled → nothing sent
  await new Promise((r) => setTimeout(r, 0));
  expect(mockAct).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByTestId('auto-publish-approve'));
  useFeedback.getState().answer(true);
  await new Promise((r) => setTimeout(r, 0));
  expect(mockAct.mock.calls[0][0]).toBe('approve');
});
