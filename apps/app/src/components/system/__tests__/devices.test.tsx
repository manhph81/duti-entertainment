import { fireEvent, render, screen } from '@testing-library/react-native';

import type { DevicePairing, PairedDevice } from '@/api/types';

import { DevicesCard } from '../DevicesCard.web';

let mockDevices: PairedDevice[] | undefined;
let mockPairing: DevicePairing | undefined;
const mockStart = jest.fn();
jest.mock('@/queries/devices', () => ({
  useDevices: () => ({ data: mockDevices }),
  useStartPairing: () => ({ mutate: mockStart, data: mockPairing, isPending: false }),
  useTestPush: () => ({ mutate: jest.fn(), isPending: false }),
  useUnpairDevice: () => ({ mutate: jest.fn(), isPending: false }),
}));

const phone: PairedDevice = { id: 'd1', name: 'iPhone của N', platform: 'ios', created_at: 1, last_used: 2, push: true };

test('Điện thoại card: pair button, code + QR, paired list, loopback warning', async () => {
  mockDevices = [];
  mockPairing = undefined;
  await render(<DevicesCard />);
  expect(screen.getByText('Chưa ghép điện thoại nào.')).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId('device-gateway'), 'http://127.0.0.1:8080');
  expect(screen.getByTestId('device-loopback')).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId('device-gateway'), 'https://abc-8080.devtunnels.ms');
  expect(screen.queryByTestId('device-loopback')).toBeNull();
  await fireEvent.press(screen.getByTestId('device-pair'));
  expect(mockStart.mock.calls[0][0]).toBe('https://abc-8080.devtunnels.ms');

  mockDevices = [phone];
  mockPairing = { code: 'ABCDEFGH', expires_at: 100, gateway: 'https://abc-8080.devtunnels.ms', link: 'duti://pair?u=x&c=ABCDEFGH', qr_svg: '<svg/>' };
  await render(<DevicesCard />);
  expect(screen.getByTestId('device-code').props.children.join('')).toBe('ABCD-EFGH');
  expect(screen.getByTestId('device-qr')).toBeTruthy();
  expect(screen.getByText('iPhone của N')).toBeTruthy();
  expect(screen.getByText(/có thông báo/)).toBeTruthy();
  expect(screen.getByTestId('device-test-push')).toBeTruthy();

  mockPairing = { ...mockPairing, qr_svg: null };                 // segno not installed: the code to type
  await render(<DevicesCard />);
  expect(screen.queryByTestId('device-qr')).toBeNull();
  expect(screen.getByText(/segno/)).toBeTruthy();
});
