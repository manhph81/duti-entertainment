// Session state of the app (ADR-0034 §3). Never the token itself: web = httponly cookie, native = expo-secure-store.
// Not persisted.
import { create } from 'zustand';

export type SessionStatus = 'unknown' | 'open' | 'expired';

interface SessionState {
  status: SessionStatus;
  /** native only: the paired gateway (public address), set by device pairing (PLAN U4) */
  gatewayUrl: string | null;
  opened: () => void;
  expired: () => void;
  setGateway: (url: string | null) => void;
}

export const useSession = create<SessionState>()((set) => ({
  status: 'unknown',
  gatewayUrl: null,
  opened: () => set({ status: 'open' }),
  expired: () => set({ status: 'expired' }),
  setGateway: (url) => set({ gatewayUrl: url && /^https?:\/\//.test(url) ? url : null }),   // http(s) only (rule 10)
}));
