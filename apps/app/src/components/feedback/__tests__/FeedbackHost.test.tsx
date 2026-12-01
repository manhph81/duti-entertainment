import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { Text } from 'react-native';

import { Dialog } from '@/components/ui';
import { confirm, toast, useFeedback } from '@/stores/feedback';

import { FeedbackHost } from '../FeedbackHost';

// every MOUNTED Modal is a "rn-modal" (shown or not): on the web a Modal's <body> layer is made when it mounts
jest.mock('react-native/Libraries/Modal/Modal', () => {
  const React = jest.requireActual<typeof import('react')>('react');
  const View = jest.requireActual('react-native/Libraries/Components/View/View').default;
  const M = ({ children, visible = true }: { children: React.ReactNode; visible?: boolean }) =>
    React.createElement(View, { testID: 'rn-modal' }, visible ? children : null);
  return { __esModule: true, default: M };
});

const modals = () => screen.queryAllByTestId('rn-modal').length;

// Đăng bài #0054 (2026-12-09): on the web the Modal MOUNTED last is on top. The confirm Modal was mounted with the app,
// so "Đăng ngay" asked behind the open Đăng bài dialog and nothing seemed to happen. Each one is mounted when shown now.
test('the confirm Modal is mounted only when asked (so it is the newest layer, above an open dialog)', async () => {
  await render(<><Dialog open title="Đăng bài #0054" onClose={jest.fn()}><Text>hộp đăng</Text></Dialog><FeedbackHost /></>);
  expect(modals()).toBe(1);                                                    // the dialog only
  let answer: Promise<boolean> = Promise.resolve(false);
  await act(async () => { answer = confirm({ title: 'Đăng lên YouTube?', confirmLabel: 'Đăng' }); });
  expect(modals()).toBe(2);
  expect(screen.getByText('Đăng lên YouTube?')).toBeTruthy();
  await fireEvent.press(screen.getByText('Đăng'));
  await expect(answer).resolves.toBe(true);
  expect(modals()).toBe(1);
});

test('a toast shows while a dialog is open; a closed Dialog mounts no Modal', async () => {
  await render(<><Dialog open={false} title="x" onClose={jest.fn()}><Text>x</Text></Dialog><FeedbackHost /></>);
  expect(modals()).toBe(0);
  await act(async () => { toast('Đang kiểm tra lại lựa chọn — chờ một chút rồi bấm Đăng.', { type: 'warn' }); });
  expect(screen.getByTestId('toast-warn')).toBeTruthy();
  act(() => useFeedback.setState({ toasts: [] }));
});
