// Paired phones (PLAN U4). The owner's list refreshes with the status poll; pairing a phone is a mutation of the phone.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { getDevices, startPairing, testPush, unpairDevice, webSession } from '@/api/devices';
import { pairThisPhone, unpairThisPhone } from '@/lib/pairing';

import { POLL } from './intervals';
import { keys } from './keys';

export const useDevices = () =>
  useQuery({ queryKey: keys.devices, queryFn: getDevices, refetchInterval: POLL.status, retry: false, select: (d) => d.devices });

export const useStartPairing = () => useMutation({ mutationFn: (gateway?: string) => startPairing(gateway) });

export function useUnpairDevice() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: unpairDevice, onSettled: () => qc.invalidateQueries({ queryKey: keys.devices }) });
}

export const useTestPush = () => useMutation({ mutationFn: testPush });

/** the phone: pair with a studio (deep link from the QR, or the address + code typed by hand) */
export function usePairThisPhone() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { gateway: string; code: string; name: string }) => pairThisPhone(v.gateway, v.code, v.name),
    onSuccess: () => qc.invalidateQueries(),                 // every query now goes to the paired studio
  });
}

export function useUnpairThisPhone() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: unpairThisPhone, onSettled: () => qc.clear() });
}

/** a fresh single-use ticket for the phone's WebView each time a page opens (ADR-0045): never cached, never retried */
export const useWebSession = (next: string) =>
  useQuery({ queryKey: keys.webSession(next), queryFn: () => webSession(next), gcTime: 0, staleTime: Infinity, retry: false,
    refetchOnWindowFocus: false, refetchOnReconnect: false });
