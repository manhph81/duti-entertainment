// A small, safe Markdown parser for the studio's own docs (docs/PUBLISH-SETUP.md), port of ui/js/util/markdown.js. It
// returns a tree of blocks + inline spans (no HTML — React Native draws them): # headings, paragraphs, - / 1. lists
// (nested by indent), > quotes, ``` code blocks, | tables |, ---, `code`, **bold**, *italic*, [links](…) and bare
// https:// URLs. Links: http(s) open outside; `link(href)` may map others (../site/x.png → a download); the rest stay
// plain text.

/** a run of text: plain, `code` or a link; b / i = inside **bold** / *italic* */
export interface Span {
  t: 'text' | 'code' | 'link';
  text: string;
  href?: string;
  download?: boolean;
  b?: boolean;
  i?: boolean;
}

export type Block =
  | { t: 'h'; level: number; id: string; spans: Span[] }
  | { t: 'p'; spans: Span[] }
  | { t: 'code'; text: string }
  | { t: 'hr' }
  | { t: 'table'; head: Span[][]; rows: Span[][][] }
  | { t: 'quote'; blocks: Block[] }
  | { t: 'list'; ordered: boolean; start: number; items: Block[][] };

export type LinkMap = (href: string) => { href: string; download?: boolean } | null;

const LIST = /^(\s*)([-*]|\d+[.)])\s+(.*)$/;
const indentOf = (s: string) => s.length - s.trimStart().length;

export function slug(text: string): string {
  return String(text).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'muc';
}

function splitRow(line: string): string[] {
  const cells: string[] = [];
  let cur = '';
  let code = false;
  for (const ch of line.trim().replace(/^\|/, '').replace(/\|$/, '')) {
    if (ch === '`') code = !code;
    if (ch === '|' && !code) { cells.push(cur.trim()); cur = ''; } else cur += ch;
  }
  cells.push(cur.trim());
  return cells;
}

// As the source: `code`, links and bare URLs become placeholders first (nothing inside them is parsed), then **bold** /
// *italic* run over the whole line (so **`github.io`** is bold code), then the placeholders come back.
const HOLD = /\u0000(\d+)\u0000/g;

export function inline(text: string, link: LinkMap = () => null): Span[] {
  const held: Span[] = [];
  const hold = (s: Span) => { held.push(s); return `\u0000${held.length - 1}\u0000`; };
  let s = String(text).replace(/`([^`]+)`/g, (_m, c: string) => hold({ t: 'code', text: c }));
  s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_m, label: string, href: string) => {
    if (/^https?:\/\//i.test(href)) return hold({ t: 'link', text: label, href });
    const mapped = link(href);
    return mapped ? hold({ t: 'link', text: label, href: mapped.href, ...(mapped.download ? { download: true } : {}) }) : label;
  });
  s = s.replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:!?])/g, (_m, pre: string, url: string) => `${pre}${hold({ t: 'link', text: url, href: url })}`);

  const out: Span[] = [];
  const emit = (part: string, style: { b?: boolean; i?: boolean }) => {
    let last = 0;
    for (const m of part.matchAll(HOLD)) {
      if (m.index > last) out.push({ t: 'text', text: part.slice(last, m.index), ...style });
      out.push({ ...held[Number(m[1])]!, ...style });
      last = m.index + m[0].length;
    }
    if (last < part.length) out.push({ t: 'text', text: part.slice(last), ...style });
  };
  const re = /\*\*([^*]+?)\*\*|(^|[^*\w])\*([^*\s][^*]*?)\*(?!\*)/g;
  let last = 0;
  for (const m of s.matchAll(re)) {
    const lead = m[1] === undefined ? (m[2] ?? '') : '';
    const start = m.index + lead.length;
    if (start > last) emit(s.slice(last, start), {});
    if (m[1] !== undefined) emit(m[1], { b: true });
    else emit(m[3]!, { i: true });
    last = m.index + m[0].length;
  }
  if (last < s.length) emit(s.slice(last), {});
  return out;
}

function blocks(lines: string[], link: LinkMap, out: Block[]): Block[] {
  let i = 0;
  const para: string[] = [];
  const flush = () => { if (para.length) { out.push({ t: 'p', spans: inline(para.join(' '), link) }); para.length = 0; } };
  while (i < lines.length) {
    const line = lines[i]!;
    const t = line.trim();
    if (!t) { flush(); i += 1; continue; }
    if (t.startsWith('```')) {
      flush();
      const ind = indentOf(line);
      const code: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i]!.trim().startsWith('```')) { code.push(lines[i]!.slice(Math.min(ind, indentOf(lines[i]!)))); i += 1; }
      i += 1;
      out.push({ t: 'code', text: code.join('\n') });
      continue;
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(t);
    if (h && indentOf(line) === 0) {
      flush();
      out.push({ t: 'h', level: h[1]!.length, id: `md-${slug(h[2]!)}`, spans: inline(h[2]!, link) });
      i += 1;
      continue;
    }
    if (/^-{3,}$/.test(t)) { flush(); out.push({ t: 'hr' }); i += 1; continue; }
    if (t.startsWith('|') && i + 1 < lines.length && /^\|?\s*:?-{2,}/.test(lines[i + 1]!.trim())) {
      flush();
      const head = splitRow(t).map((c) => inline(c, link));
      const rows: Span[][][] = [];
      i += 2;
      while (i < lines.length && lines[i]!.trim().startsWith('|')) { rows.push(splitRow(lines[i]!).map((c) => inline(c, link))); i += 1; }
      out.push({ t: 'table', head, rows });
      continue;
    }
    if (t.startsWith('>')) {
      flush();
      const q: string[] = [];
      while (i < lines.length && lines[i]!.trim().startsWith('>')) { q.push(lines[i]!.trim().replace(/^>\s?/, '')); i += 1; }
      out.push({ t: 'quote', blocks: blocks(q, link, []) });
      continue;
    }
    const li = LIST.exec(line);
    if (li) {
      flush();
      const base = li[1]!.length;
      const ordered = /\d/.test(li[2]!);
      const items: Block[][] = [];
      while (i < lines.length) {
        if (!lines[i]!.trim()) {                                       // a blank line between two items of this list
          let j = i;
          while (j < lines.length && !lines[j]!.trim()) j += 1;
          const n = j < lines.length ? LIST.exec(lines[j]!) : null;
          if (!n || n[1]!.length !== base || /\d/.test(n[2]!) !== ordered) break;
          i = j;
        }
        const m = LIST.exec(lines[i]!);
        if (!m || m[1]!.length !== base || /\d/.test(m[2]!) !== ordered) break;
        const content = base + m[2]!.length + 1;
        const body = [m[3]!];
        i += 1;
        while (i < lines.length && (!lines[i]!.trim() || indentOf(lines[i]!) >= content
          || (indentOf(lines[i]!) > base && !LIST.exec(lines[i]!)))) {
          if (!lines[i]!.trim() && (i + 1 >= lines.length || (lines[i + 1]!.trim() && indentOf(lines[i + 1]!) < content))) break;
          body.push(lines[i]!.slice(Math.min(content, indentOf(lines[i]!))));
          i += 1;
        }
        items.push(blocks(body, link, []));
      }
      out.push({ t: 'list', ordered, start: ordered ? Number(li[2]!.replace(/\D/g, '')) : 1, items });
      continue;
    }
    para.push(t);
    i += 1;
  }
  flush();
  return out;
}

export function parseMarkdown(md: string | null | undefined, link: LinkMap = () => null): Block[] {
  return blocks(String(md ?? '').replace(/\r\n?/g, '\n').split('\n'), link, []);
}

/** [{level, text, id}] of the ## / ### headings (table of contents) */
export function headings(md: string | null | undefined): { level: number; text: string; id: string }[] {
  return String(md ?? '').split('\n').map((l) => /^(#{2,3})\s+(.*)$/.exec(l)).filter((m): m is RegExpExecArray => !!m)
    .map((m) => ({ level: m[1]!.length, text: m[2]!.replace(/[`*]/g, ''), id: `md-${slug(m[2]!)}` }));
}
