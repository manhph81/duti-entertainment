import axios from 'axios';
import MockAdapter from 'axios-mock-adapter';

import { saveDeviceToken } from '@/lib/deviceToken.native';
import { useSession } from '@/stores/session';

import { ApiError, createClient, detailText } from '../client';

describe('web client (cookie session, like ui/js/api.js)', () => {
  let global_: MockAdapter;
  beforeEach(() => {
    useSession.setState({ status: 'unknown', gatewayUrl: null });
    global_ = new MockAdapter(axios);                  // GET /api/session goes through the default instance
  });
  afterEach(() => global_.restore());

  test('opens the session once, then calls the API', async () => {
    const http = createClient({ web: true });
    const api = new MockAdapter(http);
    global_.onGet('/api/session').reply(200, { ok: true });
    api.onGet('/status').reply(200, { ui_version: 3 });
    await expect(http.get('/status').then((r) => r.data)).resolves.toEqual({ ui_version: 3 });
    await http.get('/status');
    expect(global_.history.get).toHaveLength(1);
    expect(useSession.getState().status).toBe('open');
  });

  test('401 → re-opens the session ONCE and repeats the call', async () => {
    const http = createClient({ web: true });
    const api = new MockAdapter(http);
    global_.onGet('/api/session').reply(200, { ok: true });
    api.onGet('/jobs').replyOnce(401, { detail: 'token' }).onGet('/jobs').replyOnce(200, { items: [] });
    await expect(http.get('/jobs').then((r) => r.data)).resolves.toEqual({ items: [] });
    expect(global_.history.get).toHaveLength(2);       // first open + the re-open after 401
  });

  test('401 twice → ApiError and the session is marked expired (no loop)', async () => {
    const http = createClient({ web: true });
    const api = new MockAdapter(http);
    global_.onGet('/api/session').reply(200, { ok: true });
    api.onGet('/jobs').reply(401, { detail: 'token' });
    await expect(http.get('/jobs')).rejects.toMatchObject({ status: 401 });
    expect(api.history.get).toHaveLength(2);
    expect(useSession.getState().status).toBe('expired');
  });

  test('409 [feature_disabled] → ApiError.code (ADR-0011 layer 3)', async () => {
    const http = createClient({ web: true });
    const api = new MockAdapter(http);
    global_.onGet('/api/session').reply(200, { ok: true });
    api.onPost('/ollama/unload').reply(409, { detail: '[feature_disabled] Ollama chỉ chạy ở local' });
    const e = await http.post('/ollama/unload').catch((x: unknown) => x);
    expect(e).toBeInstanceOf(ApiError);
    expect(e).toMatchObject({ status: 409, code: 'feature_disabled' });
  });

  test('gateway unreachable → status 0 with a readable message', async () => {
    const http = createClient({ web: true });
    const api = new MockAdapter(http);
    global_.onGet('/api/session').reply(200, { ok: true });
    api.onGet('/status').networkError();
    await expect(http.get('/status')).rejects.toMatchObject({ status: 0, message: 'Không kết nối được gateway' });
  });
});

describe('native client (device token)', () => {
  beforeEach(() => useSession.setState({ status: 'unknown', gatewayUrl: null }));

  test('not paired → refused before any request', async () => {
    const http = createClient({ web: false });
    const api = new MockAdapter(http);
    await expect(http.get('/status')).rejects.toMatchObject({ message: 'Chưa ghép thiết bị với studio' });
    expect(api.history.get).toHaveLength(0);
  });

  test('paired → Bearer token from secure store, base URL of the gateway, token never logged', async () => {
    const logs = jest.spyOn(console, 'log').mockImplementation(() => {});
    const warns = jest.spyOn(console, 'warn').mockImplementation(() => {});
    await saveDeviceToken('dev-secret-123');
    useSession.getState().setGateway('https://studio.example.test/');
    const http = createClient({ web: false });
    const api = new MockAdapter(http);
    api.onGet('/status').reply((cfg) => [200, { auth: cfg.headers?.Authorization, base: cfg.baseURL }]);
    const { data } = await http.get('/status');
    expect(data).toEqual({ auth: 'Bearer dev-secret-123', base: 'https://studio.example.test/api' });
    const printed = JSON.stringify([...logs.mock.calls, ...warns.mock.calls]);
    expect(printed).not.toContain('dev-secret-123');
    logs.mockRestore();
    warns.mockRestore();
  });

  test('a gateway address that is not http(s) is refused', () => {
    useSession.getState().setGateway('javascript:alert(1)');
    expect(useSession.getState().gatewayUrl).toBeNull();
  });
});

test('detailText: FastAPI 422 list → readable text (never [object Object])', () => {
  expect(detailText([{ loc: ['body', 'topic'], msg: 'Field required' }, { loc: ['body'], msg: 'bad' }])).toBe('topic: Field required · bad');
  expect(detailText([])).toBe('Dữ liệu gửi lên không hợp lệ');
  expect(detailText({ message: 'x' })).toBe('x');
  expect(detailText('plain')).toBe('plain');
});
