// Headers for native players / downloads of the paired studio's files (PLAN U4): `Authorization: Bearer <device token>`.
// Web: none (the browser sends the session cookie). The token is read from expo-secure-store once and kept in this
// module only (never in a store, a log or a URL); pairing / unpairing calls resetAuthHeaders().
import { useEffect, useState } from 'react';

import { readDeviceToken } from '@/lib/deviceToken';

let cached: Promise<Record<string, string>> | null = null;

export function authHeaders(): Promise<Record<string, string>> {
  cached ??= readDeviceToken().then((t): Record<string, string> => (t ? { Authorization: `Bearer ${t}` } : {}));
  return cached;
}

export function resetAuthHeaders(): void {
  cached = null;
}

/** the headers once read (null while reading) */
export function useAuthHeaders(): Record<string, string> | null {
  const [h, setH] = useState<Record<string, string> | null>(null);
  useEffect(() => {
    let live = true;
    void authHeaders().then((x) => { if (live) setH(x); });
    return () => { live = false; };
  }, []);
  return h;
}
