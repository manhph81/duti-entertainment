// iOS / Android: the device token (pairing by QR, PLAN U4) lives only in expo-secure-store (AGENTS.md rule 10),
// never in a zustand store, AsyncStorage or a log.
import * as SecureStore from 'expo-secure-store';

const KEY = 'duti.device_token';
const GATEWAY = 'duti.gateway';

export async function readDeviceToken(): Promise<string | null> {
  return SecureStore.getItemAsync(KEY);
}

export async function saveDeviceToken(token: string): Promise<void> {
  await SecureStore.setItemAsync(KEY, token);
}

export async function forgetDeviceToken(): Promise<void> {
  await SecureStore.deleteItemAsync(KEY);
}

/** the paired studio's address (not a secret; kept with the token so both go together) */
export async function readSavedGateway(): Promise<string | null> {
  return SecureStore.getItemAsync(GATEWAY);
}

export async function saveGateway(url: string): Promise<void> {
  await SecureStore.setItemAsync(GATEWAY, url);
}

export async function forgetGateway(): Promise<void> {
  await SecureStore.deleteItemAsync(GATEWAY);
}
