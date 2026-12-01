import { animPagePath, onGateway, originOf, parseState, seekLineScript, seekScript, staysOnStudio, viewportScript } from '@/lib/webview';

test('the WebView stays on the paired studio (ADR-0045)', () => {
  const gw = 'https://abc-8080.devtunnels.ms/';
  expect(originOf(gw)).toBe('https://abc-8080.devtunnels.ms');
  expect(onGateway(gw, '/remote/device?t=x')).toBe('https://abc-8080.devtunnels.ms/remote/device?t=x');
  expect(staysOnStudio(gw, 'https://abc-8080.devtunnels.ms/ui/duti_pain.html')).toBe(true);
  expect(staysOnStudio(gw, 'about:blank')).toBe(true);
  expect(staysOnStudio(gw, 'https://evil.example/')).toBe(false);
  expect(staysOnStudio(gw, 'https://abc-8080.devtunnels.ms.evil.example/')).toBe(false);
  expect(staysOnStudio(gw, 'intent://x')).toBe(false);
});

test('episode page path matches the server rule; scripts only carry numbers', () => {
  expect(animPagePath('0007', 12)).toBe('/api/anim/jobs/0007/page/index.html?preview=1&v=12');
  expect(animPagePath('0007')).toBe('/api/anim/jobs/0007/page/index.html?preview=1');
  expect(viewportScript(1080)).toContain("width=1080");
  expect(seekScript(Number.NaN)).toContain('p.seek(0)');
  expect(seekLineScript(2, 3)).toContain("getElementById('s2a3')");
  expect(seekLineScript(null, null)).toContain("getElementById('s0a0')");
  expect(parseState('{"now":1.5,"len":30,"playing":true}')).toEqual({ now: 1.5, len: 30, playing: true });
  expect(parseState('nope')).toBeNull();
  expect(parseState('{"now":"x"}')).toBeNull();
});
