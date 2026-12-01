import * as SecureStore from 'expo-secure-store';

import { claimDevice, registerPushToken, unpairSelf } from '@/api/devices';
import { isLoopback, normCode, pairError, pairThisPhone, restorePairing, unpairThisPhone } from '@/lib/pairing';
import { registerPush } from '@/lib/push';
import { useSession } from '@/stores/session';

jest.mock('@/api/devices', () => ({
  claimDevice: jest.fn(),
  registerPushToken: jest.fn(async () => ({ ok: true })),
  unpairSelf: jest.fn(async () => ({ ok: true })),
}));

const claim = claimDevice as jest.Mock;

beforeEach(() => {
  jest.clearAllMocks();
  useSession.setState({ gatewayUrl: null });
});

test('code and address checks (same rules as services/bff/repo.py)', () => {
  expect(normCode('abcd-efgh')).toBe('ABCDEFGH');
  expect(pairError('https://studio.example.test/', 'ABCD-EFGH')).toBeNull();
  expect(pairError('studio.example.test', 'ABCDEFGH')).toMatch(/http/);
  expect(pairError('javascript:alert(1)', 'ABCDEFGH')).toMatch(/http/);
  expect(pairError('https://s.test', 'AB')).toMatch(/8 ký tự/);
  expect(isLoopback('http://127.0.0.1:8080')).toBe(true);
  expect(isLoopback('http://localhost/ui')).toBe(true);
  expect(isLoopback('https://abc-8080.devtunnels.ms')).toBe(false);
});

test('pairing keeps the token only in the secure store and remembers the studio', async () => {
  claim.mockResolvedValue({ device: { id: 'd1' }, token: 'secret-device-token' });
  (registerPush as jest.Mock).mockResolvedValueOnce('ExponentPushToken[abcdefghijkl]');
  await pairThisPhone('https://studio.example.test/', 'abcd-efgh', ' Máy N ');
  expect(claim).toHaveBeenCalledWith('ABCDEFGH', 'Máy N', expect.any(String));
  expect(useSession.getState().gatewayUrl).toBe('https://studio.example.test');
  expect(SecureStore.setItemAsync).toHaveBeenCalledWith('duti.device_token', 'secret-device-token');
  expect(SecureStore.setItemAsync).toHaveBeenCalledWith('duti.gateway', 'https://studio.example.test');
  expect(registerPushToken).toHaveBeenCalledWith('ExponentPushToken[abcdefghijkl]');
  expect(JSON.stringify(useSession.getState())).not.toContain('secret-device-token');

  useSession.setState({ gatewayUrl: null });
  await restorePairing();
  expect(useSession.getState().gatewayUrl).toBe('https://studio.example.test');
});

test('a wrong code leaves the phone as it was; unpair forgets everything even when the studio is down', async () => {
  useSession.setState({ gatewayUrl: 'https://old.example.test' });
  claim.mockRejectedValue(new Error('Mã ghép sai'));
  await expect(pairThisPhone('https://new.example.test', 'ABCDEFGH', '')).rejects.toThrow('Mã ghép sai');
  expect(useSession.getState().gatewayUrl).toBe('https://old.example.test');

  (unpairSelf as jest.Mock).mockRejectedValueOnce(new Error('down'));
  await expect(unpairThisPhone()).rejects.toThrow('down');
  expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith('duti.device_token');
  expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith('duti.gateway');
  expect(useSession.getState().gatewayUrl).toBeNull();
});
