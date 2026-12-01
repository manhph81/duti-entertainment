// Port of tests/ui/unit.mjs "hướng dẫn tạo app đăng bài: safe markdown + the page" (names + asserts kept, on the block
// tree instead of HTML) + Duti Paint's voice manifest.
import type { PublishGuide } from '@/api/types';

import { voiceInfo, GAME_SANDBOX } from '../game';
import { headings, parseMarkdown, type Block, type Span } from '../markdown';
import { allReady, anchorOf, guideLink, pasteValues, platformLines } from '../publishSetup';

const md = [
  '# Tiêu đề <script>', '', 'Đoạn **đậm** và *nghiêng* với `code <b>` và https://example.com/a.', '',
  '1. **Bước một** [link](https://x.test/p?a=1&b=2)', '   - con A', '   - con B', '     ```bash', '     ./run.sh', '     ```',
  '', '2. Bước hai [nội bộ](PLAN.md) · [icon](../site/app-icon-1024.png) · [thư mục](../site/)', '   > Lưu ý *quan trọng*',
  '', '| A | B |', '|---|---|', '| `x|y` | [l](javascript:alert(1)) |', '', '---', '## Mục 2 — Facebook', '### Con',
].join('\n');
const tree = parseMarkdown(md, guideLink);

/** every span / block of the tree, flat */
function walk(bs: Block[], spans: Span[] = [], all: Block[] = []): { spans: Span[]; all: Block[] } {
  for (const b of bs) {
    all.push(b);
    if (b.t === 'h' || b.t === 'p') spans.push(...b.spans);
    if (b.t === 'table') [...b.head, ...b.rows.flat()].forEach((c) => spans.push(...c));
    if (b.t === 'quote') walk(b.blocks, spans, all);
    if (b.t === 'list') b.items.forEach((it) => walk(it, spans, all));
  }
  return { spans, all };
}
const { spans, all } = walk(tree);
const text = spans.map((s) => s.text).join('|');

test('md escapes', () => {
  const h = tree[0] as Extract<Block, { t: 'h' }>;
  expect(h.t).toBe('h');
  expect(h.spans[0]!.text).toBe('Tiêu đề <script>');                       // text, never markup
  expect(spans.find((s) => s.t === 'code' && s.text === 'code <b>')).toBeTruthy();
});

test('md inline', () => {
  expect(spans.find((s) => s.text === 'đậm')?.b).toBe(true);
  expect(spans.find((s) => s.text === 'nghiêng')?.i).toBe(true);
  expect(spans.find((s) => s.t === 'link' && s.href === 'https://example.com/a')).toBeTruthy();
});

test('md nested list + code', () => {
  const lists = all.filter((b): b is Extract<Block, { t: 'list' }> => b.t === 'list');
  expect(lists.some((l) => !l.ordered && l.items.length === 2)).toBe(true);
  expect(all.find((b) => b.t === 'code' && b.text === './run.sh')).toBeTruthy();
});

test('md one ordered list across a blank line', () => {
  const ol = all.filter((b) => b.t === 'list' && b.ordered);
  expect(ol).toHaveLength(1);
  expect((ol[0] as Extract<Block, { t: 'list' }>).items).toHaveLength(2);
});

test('md link https', () => {
  expect(spans.find((s) => s.t === 'link' && s.text === 'link')?.href).toBe('https://x.test/p?a=1&b=2');
});

test('md relative link → text', () => {
  expect(text).toContain('nội bộ');
  expect(spans.find((s) => s.href === 'PLAN.md')).toBeUndefined();
});

test('md site links', () => {
  expect(spans.find((s) => s.text === 'icon')).toMatchObject({ t: 'link', href: '/api/publish/guide/file/app-icon-1024.png', download: true });
  expect(spans.find((s) => s.text === 'thư mục')).toMatchObject({ t: 'link', href: '/api/publish/guide/site.zip', download: true });
});

test('md quote', () => {
  const q = all.find((b) => b.t === 'quote');
  expect(q).toBeTruthy();
  expect(spans.find((s) => s.text === 'quan trọng')?.i).toBe(true);
});

test('md table keeps code pipe, drops js link', () => {
  const t = all.find((b): b is Extract<Block, { t: 'table' }> => b.t === 'table')!;
  expect(t.rows[0]![0]![0]).toMatchObject({ t: 'code', text: 'x|y' });
  expect(spans.some((s) => (s.href ?? '').startsWith('javascript:'))).toBe(false);
});

test('md heading id + hr', () => {
  expect(all.find((b) => b.t === 'h' && b.id === 'md-muc-2-facebook')).toBeTruthy();
  expect(all.find((b) => b.t === 'hr')).toBeTruthy();
});

test('headings', () => {
  const hs = headings(md);
  expect(hs).toHaveLength(2);
  expect(hs[0]!.id).toBe('md-muc-2-facebook');
  expect(hs[1]!.level).toBe(3);
});

test('md bold around code (**`github.io`**)', () => {
  const p = parseMarkdown('Tên miền **`github.io`** nhé')[0] as Extract<Block, { t: 'p' }>;
  expect(p.spans.find((s) => s.t === 'code')).toMatchObject({ text: 'github.io', b: true });
});

const g: PublishGuide = {
  markdown: md, public_url: null, public_port: 8081, site_files: ['app-icon-1024.png'],
  redirects: { facebook: 'http://localhost:8080/api/publish/oauth/facebook/callback', tiktok: 'https://<địa chỉ public>/publish/oauth/tiktok/callback' },
  status: {
    youtube: { label: 'YouTube Shorts', app: true, missing: [], connected: true, account: { name: 'Kênh' } },
    facebook: { label: 'Facebook Reels', app: false, missing: ['FACEBOOK_PAGE_ID'], connected: false },
    tiktok: { label: 'TikTok', app: true, missing: [], connected: false },
  },
} as unknown as PublishGuide;

test('guide status', () => {
  const st = g.status;
  expect(platformLines('youtube', st.youtube!, g).map((l) => l.text)).toContain('✓ đã kết nối · Kênh');
  expect(platformLines('facebook', st.facebook!, g)[0]!.text).toContain('thiếu FACEBOOK_PAGE_ID');
  expect(platformLines('tiktok', st.tiktok!, g).map((l) => l.text).join()).toContain('chưa có địa chỉ public');
  expect(pasteValues(g).find((v) => v.label.startsWith('TikTok'))!.note).toContain('cổng 8081 → Public');
  expect(allReady(g)).toBe(false);
});

test('guide values', () => {
  const vs = pasteValues(g);
  expect(vs.find((v) => v.value === 'http://localhost:8080/api/publish/oauth/facebook/callback')).toBeTruthy();
  expect(vs.find((v) => v.value.includes('<địa chỉ public>'))).toBeTruthy();
});

test('guide: real TikTok redirect once the address is set', () => {
  const set = { ...g, public_url: 'https://ab-8081.asse.devtunnels.ms', redirects: { ...g.redirects, tiktok: 'https://ab-8081.asse.devtunnels.ms/publish/oauth/tiktok/callback' } };
  expect(platformLines('tiktok', set.status.tiktok!, set).map((l) => l.text)).toContain('✓ có địa chỉ public');
  const tk = pasteValues(set).find((v) => v.label.startsWith('TikTok'))!;
  expect(tk.value).toBe('https://ab-8081.asse.devtunnels.ms/publish/oauth/tiktok/callback');
  expect(tk.note).toContain('thêm Redirect URI mới');
});

test('guide toc', () => {
  const ids = all.filter((b): b is Extract<Block, { t: 'h' }> => b.t === 'h').map((b) => b.id);
  expect(anchorOf('md-muc-2-facebook', ids)).toBe('md-muc-2-facebook');
  expect(anchorOf('facebook', ['md-1-youtube', 'md-2-facebook-reels'])).toBe('md-2-facebook-reels');
  expect(anchorOf('tiktok', ids)).toBeNull();
});

test('game voice manifest', () => {
  const info = voiceInfo('// made by …\nwindow.DUTI_VOICE = {\n "voice": "Trúc Ly",\n "files": {"a": "1.mp3", "b": "2.mp3"}\n};\n');
  expect(info).toEqual({ voice: 'Trúc Ly', count: 2 });
  expect(voiceInfo('nope')).toBeNull();
  expect(GAME_SANDBOX).not.toContain('allow-same-origin');
});
