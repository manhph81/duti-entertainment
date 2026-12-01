// App start (PLAN U4): the phone goes back to the studio it was paired with, and a tap on a notification opens its job.
// Web: both are no-ops (lib/deviceToken.ts, lib/push.ts).
import { useRouter, type Href } from 'expo-router';
import { useEffect } from 'react';

import { restorePairing } from '@/lib/pairing';
import { onPushOpen } from '@/lib/push';

export function PairingBoot() {
  const router = useRouter();
  useEffect(() => {
    void restorePairing().catch(() => {});
    return onPushOpen((url) => router.push(url as Href));
  }, [router]);
  return null;
}
