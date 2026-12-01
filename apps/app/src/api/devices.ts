// Phones paired with the studio (PLAN U4): services/bff/routes/devices.py.
import { get, send } from './client';
import type { DeviceClaim, DevicePairing, PairedDevice } from './types';

/** owner (web): a single-use code + deep link + QR for `gateway` (the address the phone will use) */
export const startPairing = (gateway?: string) => send<DevicePairing>('post', '/devices/pair', { gateway: gateway || null });
export const getDevices = () => get<{ devices: PairedDevice[] }>('/devices');
export const unpairDevice = (id: string) => send<{ ok: boolean }>('delete', `/devices/${encodeURIComponent(id)}`);
export const testPush = () => send<{ sent: number }>('post', '/devices/test-push');

/** the phone: spend the code (the client sends it to the gateway just set in useSession) */
export const claimDevice = (code: string, name: string, platform: string) =>
  send<DeviceClaim>('post', '/devices/claim', { code, name, platform });
/** the phone: its Expo push token */
export const registerPushToken = (token: string) => send<{ ok: boolean }>('put', '/device/push', { token });
/** the phone unpairs itself */
export const unpairSelf = () => send<{ ok: boolean }>('delete', '/device');
/** the phone: a 60 s single-use ticket; its WebView opens <gateway><url> and lands on `next` with a cookie session
 * (ADR-0045: the game, an episode's page) */
export const webSession = (next: string) => send<{ url: string; expires_in: number }>('post', '/device/web-session', { next });
