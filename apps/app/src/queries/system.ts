import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { getCapabilities, getClaudeApi, getWorkers, getServices, getStatus, setClaudeApi, setCreative, setPublicUrl, stopOrphan } from '@/api/system';
import type { CapabilitiesResponse } from '@/api/types';

import { POLL } from './intervals';
import { keys } from './keys';

/** GET /api/status every 5 s (the shell: gateway reachable, runner, quota). */
export const useStatus = () =>
  useQuery({ queryKey: keys.status, queryFn: getStatus, refetchInterval: POLL.status, retry: false });

/** GET /api/capabilities — what this profile can do (ADR-0011 layer 4: hide what is off). */
export const useCapabilities = () =>
  useQuery({ queryKey: keys.capabilities, queryFn: getCapabilities, staleTime: 60_000 });

/** true / false once known, undefined while loading — hide a button only when the answer is "off". */
export function useCapability(name: string): boolean | undefined {
  const { data } = useCapabilities();
  return data ? (data.capabilities[name]?.enabled ?? false) : undefined;
}

/** the capability a background task needs (GET /api/capabilities tasks; kinds not listed: core.studio) */
export const taskCapability = (caps: CapabilitiesResponse | undefined, kind: string) => caps?.tasks?.[kind] ?? 'core.studio';

/** why a capability is off ("" when on or not known yet) — layer 4: hide the feature, say why */
export function offReason(caps: CapabilitiesResponse | undefined, cap: string): string {
  const c = caps?.capabilities[cap];
  if (!caps || !c || c.enabled) return '';
  return c.reason || `Tính năng ${cap} đang tắt ở bản ${caps.profile}.`;
}

/** why this capability is off here, "" when it is on (or still loading) */
export function useCapOff(cap: string): string {
  return offReason(useCapabilities().data, cap);
}

/** why the task `kind` cannot run here (its capability is off), "" when it can */
export function useTaskOff(kind: string): string {
  const { data } = useCapabilities();
  return offReason(data, taskCapability(data, kind));
}

/** RPC services of the gateway, every 5 s on the Trạng thái page */
export const useServices = () =>
  useQuery({ queryKey: keys.services, queryFn: getServices, refetchInterval: POLL.status, retry: false, select: (d) => d.services });

export function useSetPublicUrl() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { url: string; line: boolean }) => setPublicUrl(v.url, v.line),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.status }),
  });
}

export function useStopOrphan() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: stopOrphan, onSettled: () => qc.invalidateQueries({ queryKey: keys.status }) });
}

export function useSetCreative() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: setCreative, onSuccess: () => qc.invalidateQueries({ queryKey: keys.library.engines }) });
}

/** Claude API on / off + budget and what was spent (ADR-0013, G8.6) — spent moves while jobs run: every 30 s */
export const useClaudeApi = () =>
  useQuery({ queryKey: keys.claudeApi, queryFn: getClaudeApi, refetchInterval: 30_000 });

export function useSetClaudeApi() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: setClaudeApi,
    onSuccess: (d) => {
      qc.setQueryData(keys.claudeApi, d);
      void qc.invalidateQueries({ queryKey: keys.capabilities });            // ai.claude_api on / off
      void qc.invalidateQueries({ queryKey: keys.library.engines });         // engine claude available or not
    },
  });
}

/** media worker presence (ADR-0014, G8.7): the orchestrator refreshes it every 15 s */
export const useWorkers = () =>
  useQuery({ queryKey: keys.workers, queryFn: getWorkers, refetchInterval: POLL.status, retry: false });
