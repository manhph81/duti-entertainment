// Pairing this phone with a studio (PLAN U4). The QR holds `duti://pair?u=<studio address>&c=<code>`: the phone's own
// camera opens it in the app (app/pair.tsx), so the app needs no camera library. The device token goes only to
// expo-secure-store (lib/deviceToken), never to a store or a log.
import { Platform } from 'react-native';

import { claimDevice, registerPushToken, unpairSelf } from '@/api/devices';
import { resetAuthHeaders } from '@/lib/authHeaders';
import { forgetDeviceToken, forgetGateway, readSavedGateway, saveDeviceToken, saveGateway } from '@/lib/deviceToken';
import { registerPush } from '@/lib/push';
import { useSession } from '@/stores/session';

/** what the owner may type: case and dashes do not matter (same as services/bff/repo.py norm_code) */
export const normCode = (code: string) => code.toUpperCase().replace(/[^A-Z0-9]/g, '');

export function cleanGateway(url: string): string {
  return url.trim().replace(/\/+$/, '');
}

/** null when the form can be sent, else what to fix */
export function pairError(gateway: string, code: string): string | null {
  if (!/^https?:\/\/[^\s/]+/.test(cleanGateway(gateway))) return 'Địa chỉ studio phải bắt đầu bằng http:// hoặc https://';
  if (normCode(code).length < 6) return 'Nhập mã ghép (8 ký tự) hiện dưới mã QR';
  return null;
}

/** a studio address the phone cannot reach (the owner opened the page on the studio machine itself) */
export function isLoopback(url: string): boolean {
  return /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])(:|\/|$)/i.test(url);
}

export async function pairThisPhone(gateway: string, code: string, name: string): Promise<void> {
  const err = pairError(gateway, code);
  if (err) throw new Error(err);
  const base = cleanGateway(gateway);
  const session = useSession.getState();
  const before = session.gatewayUrl;
  session.setGateway(base);
  try {
    const got = await claimDevice(normCode(code), name.trim() || 'Điện thoại', Platform.OS);
    await saveDeviceToken(got.token);
    await saveGateway(base);
    resetAuthHeaders();
  } catch (e) {
    useSession.getState().setGateway(before);
    throw e;
  }
  await enablePush();
}

/** ask for notifications and give the Expo push token to the studio; a refusal only means no push */
export async function enablePush(): Promise<boolean> {
  try {
    const token = await registerPush();
    if (!token) return false;
    await registerPushToken(token);
    return true;
  } catch {
    return false;
  }
}

export async function unpairThisPhone(): Promise<void> {
  try {
    await unpairSelf();
  } finally {                                                   // gateway down: still forget it on this phone
    await forgetDeviceToken();
    await forgetGateway();
    resetAuthHeaders();
    useSession.getState().setGateway(null);
  }
}

/** app start (native): the studio this phone was paired with */
export async function restorePairing(): Promise<void> {
  const url = await readSavedGateway();
  if (url) useSession.getState().setGateway(url);
}
