// The only HTTP client of the app (ADR-0034 §1). Same behaviour as the old ui/js/api.js:
//  - web: the API needs the studio_token cookie that GET /api/session sets (same origin, cookie sent by the browser);
//  - a 401 (gateway restarted → new token) re-opens the session ONCE and repeats the call;
//  - opened from another device and the guard says 403 → the remote login page.
// Native (iOS / Android): `Authorization: Bearer <device token>` from expo-secure-store, base URL = the paired gateway.
// Never log a token, a cookie or the Authorization header (AGENTS.md rule 8).
import axios, { AxiosError, create, type AxiosInstance, type InternalAxiosRequestConfig } from 'axios';
import { Platform } from 'react-native';

import { readDeviceToken } from '@/lib/deviceToken';
import { useSession } from '@/stores/session';

export class ApiError extends Error {
  readonly status: number;
  /** `[feature_disabled] …` → `feature_disabled` (ADR-0011 409), else null */
  readonly code: string | null;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
    this.code = /^\[([a-z_]+)\]/.exec(detail)?.[1] ?? null;
  }
}

/** FastAPI's 422 gives a LIST of {loc, msg}: never show "[object Object]" (same as ui/js/api.js detailText). */
export function detailText(detail: unknown): string {
  if (Array.isArray(detail)) {
    const parts = detail.map((d) => {
      if (d && typeof d === 'object') {
        const o = d as { loc?: unknown[]; msg?: string };
        return `${(o.loc ?? []).filter((x) => x !== 'body').join('.')}: ${o.msg ?? ''}`.replace(/^: /, '');
      }
      return String(d);
    });
    return parts.join(' · ') || 'Dữ liệu gửi lên không hợp lệ';
  }
  if (detail && typeof detail === 'object') {
    const o = detail as { message?: string };
    return o.message ?? JSON.stringify(detail);
  }
  return String(detail ?? '');
}

const LOCAL_HOSTS = ['127.0.0.1', 'localhost', '::1', '[::1]'];

/** Opened from another device (the Vercel copy, a dev tunnel): the gateway wants the remote login. */
export function isRemote(host: string | undefined = globalThis.location?.hostname): boolean {
  return !!host && !LOCAL_HOSTS.includes(host);
}

type RetryConfig = InternalAxiosRequestConfig & { _retried?: boolean };

export function createClient({ web = Platform.OS === 'web' }: { web?: boolean } = {}): AxiosInstance {
  const isWeb = web;
  const http = create({ baseURL: isWeb ? '/api' : undefined, withCredentials: isWeb, timeout: 60_000 });
  let session: Promise<void> | null = null;

  const ensureSession = (force = false): Promise<void> => {
    if (!isWeb) return Promise.resolve();                     // native: device token, no cookie session
    if (!session || force) {
      session = axios.get('/api/session', { withCredentials: true }).then(
        () => useSession.getState().opened(),
        (e: AxiosError) => {
          session = null;
          const status = e.response?.status ?? 0;
          if (status === 403 && isRemote()) {
            globalThis.location?.assign('/remote/login');
            throw new ApiError(403, 'Cần đăng nhập từ xa — đang chuyển sang trang đăng nhập');
          }
          useSession.getState().expired();
          throw new ApiError(status, 'Không mở được phiên làm việc (UI chỉ dùng trên máy local)');
        },
      );
    }
    return session;
  };

  http.interceptors.request.use(async (config) => {
    if (isWeb) {
      await ensureSession();
      return config;
    }
    const base = useSession.getState().gatewayUrl;
    if (!base) throw new ApiError(0, 'Chưa ghép thiết bị với studio');
    config.baseURL = `${base.replace(/\/+$/, '')}/api`;
    const token = await readDeviceToken();
    if (token) config.headers.set('Authorization', `Bearer ${token}`);
    return config;
  });

  http.interceptors.response.use(undefined, async (e: AxiosError | ApiError) => {
    if (e instanceof ApiError) throw e;              // refused in the request interceptor (not paired, no session)
    const config = e.config as RetryConfig | undefined;
    const status = e.response?.status ?? 0;
    if (status === 401 && config && !config._retried && isWeb) {
      config._retried = true;
      await ensureSession(true);
      return http.request(config);
    }
    if (status === 0) throw new ApiError(0, 'Không kết nối được gateway');
    const detail = detailText((e.response?.data as { detail?: unknown } | undefined)?.detail ?? e.response?.statusText);
    // the remote session ended (12 h, password changed, gateway restarted): the guard's 403 points at /remote/login
    if (status === 403 && detail.includes('/remote/login') && isWeb && isRemote()) {
      globalThis.location?.assign('/remote/login');
      throw new ApiError(403, 'Phiên đăng nhập từ xa đã hết — đăng nhập lại');
    }
    if (status === 401) useSession.getState().expired();
    throw new ApiError(status, detail);
  });

  return http;
}

export const http = createClient();

/** GET returning the JSON body. */
export async function get<T>(path: string, params?: Record<string, string | number | boolean | undefined>): Promise<T> {
  const clean = params && Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== ''));
  return (await http.get<T>(path, { params: clean })).data;
}

export async function send<T>(method: 'post' | 'put' | 'delete', path: string, body?: unknown): Promise<T> {
  return (await http.request<T>({ method, url: path, data: body })).data;
}

/** PUT a file as application/octet-stream (same as ui/js/api.js upload), with progress 0…1. */
export async function upload<T>(path: string, file: Blob, params: Record<string, string>, onProgress?: (p: number) => void): Promise<T> {
  const res = await http.put<T>(path, file, {
    params,
    headers: { 'Content-Type': 'application/octet-stream' },
    onUploadProgress: (ev) => onProgress?.(ev.total ? ev.loaded / ev.total : 0),
  });
  return res.data;
}

/** GET a file as plain text (no JSON parsing): the version compare reads a .json / .md of the job as it is on disk. */
export async function getText(path: string): Promise<string> {
  return (await http.get<string>(path, { responseType: 'text', transformResponse: (x: unknown) => x })).data;
}

/** GET a static file of the gateway outside /api (a game's voice manifest under /ui/games/) as text: absolute URL, so
 * the /api base is not prefixed; the session / device token still go with it. */
export async function getStaticText(path: string): Promise<string> {
  const origin = Platform.OS === 'web' ? (globalThis.location?.origin ?? '') : (useSession.getState().gatewayUrl ?? '').replace(/\/+$/, '');
  return (await http.get<string>(`${origin}${path}`, { responseType: 'text', transformResponse: (x: unknown) => x, headers: { 'Cache-Control': 'no-cache' } })).data;
}
