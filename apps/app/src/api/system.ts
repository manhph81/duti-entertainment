import { get, send } from './client';
import type {
  CapabilitiesResponse, ClaudeApiStatus, WorkersStatus, CreativePlan, EffectiveEngine, PublicUrlState, ServiceState, StatusResponse,
} from './types';

export const getStatus = () => get<StatusResponse>('/status');
export const getCapabilities = () => get<CapabilitiesResponse>('/capabilities');

/** RPC services run by the gateway */
export const getServices = () => get<{ services: Record<string, ServiceState> }>('/services');

/** the address VS Code → Ports gave (no restart); line = also set the LINE webhook to it and let LINE call it once */
export const setPublicUrl = (url: string, line: boolean) => send<PublicUrlState>('put', '/public-url', { url, line });

/** stop studio work running outside this gateway (capability ops.machine) */
export const stopOrphan = (pid: number) =>
  send<{ reply: string }>('post', `/orphans/${encodeURIComponent(String(pid))}/stop`);

/** Engine & model defaults (config/studio.yaml → creative) */
export const setCreative = (body: CreativePlan) =>
  send<{ creative: CreativePlan; stages: Record<string, EffectiveEngine> }>('put', '/config/creative', body);

/** Claude API (ADR-0013): on / off, budget caps, spent — the owner turns it on with a budget */
export const getClaudeApi = () => get<ClaudeApiStatus>('/config/claude-api');
export const setClaudeApi = (body: { enabled: boolean; daily_budget_usd: number; monthly_budget_usd: number }) =>
  send<ClaudeApiStatus>('put', '/config/claude-api', body);

/** media workers connected to hosting (ADR-0014) — the pill */
export const getWorkers = () => get<WorkersStatus>('/workers');
