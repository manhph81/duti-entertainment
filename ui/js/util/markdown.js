// A small, safe Markdown → HTML for the studio's own docs (docs/PUBLISH-SETUP.md shown in the UI). Everything is
// escaped first; only these come out as tags: # headings, paragraphs, - / 1. lists (nested by indent), > quotes,
// ``` code blocks (with a copy button), | tables |, ---, `code`, **bold**, *italic*, [links](…) and bare https:// URLs.
// Links: http(s) → new tab; `link(href)` may map others (e.g. ../site/x.png → a download); the rest stay plain text.

import { escape, raw } from './html.js';

const LIST = /^(\s*)([-*]|\d+[.)])\s+(.*)$/;
const indentOf = (s) => s.length - s.trimStart().length;

export function slug(text) {
  return String(text).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'muc';
}

function splitRow(line) {
  const cells = [];
  let cur = '';
  let code = false;
  for (const ch of line.trim().replace(/^\|/, '').replace(/\|$/, '')) {
    if (ch === '`') code = !code;
    if (ch === '|' && !code) { cells.push(cur.trim()); cur = ''; } else cur += ch;
  }
  cells.push(cur.trim());
  return cells;
}

export function inline(text, link = () => null) {
  const codes = [];
  let s = String(text).replace(/`([^`]+)`/g, (_m, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  s = escape(s);
  const anchors = [];
  const keep = (htmlStr) => { anchors.push(htmlStr); return `\u0001${anchors.length - 1}\u0001`; };
  s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_m, label, href) => {
    const url = href.replace(/&amp;/g, '&');
    if (/^https?:\/\//i.test(url)) return keep(`<a href="${escape(url)}" target="_blank" rel="noopener noreferrer" class="text-indigo-500 hover:underline">${label}</a>`);
    const mapped = link(url);
    return mapped ? keep(`<a href="${escape(mapped.href)}"${mapped.download ? ' download' : ''} class="text-indigo-500 hover:underline">${label}</a>`) : label;
  });
  s = s.replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:!?])/g, (_m, pre, url) => `${pre}${keep(`<a href="${url}" target="_blank" rel="noopener noreferrer" class="text-indigo-500 hover:underline">${url}</a>`)}`);
  s = s.replace(/\*\*([^*]+?)\*\*/g, '<strong>$1</strong>').replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\*)/g, '$1<em>$2</em>');
  s = s.replace(/\u0001(\d+)\u0001/g, (_m, i) => anchors[+i]);
  return s.replace(/\u0000(\d+)\u0000/g, (_m, i) => `<code class="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-800 text-[0.9em] break-all">${escape(codes[+i])}</code>`);
}

function blocks(lines, link, out) {
  let i = 0;
  const para = [];
  const flush = () => { if (para.length) { out.push(`<p class="my-2 leading-relaxed">${inline(para.join(' '), link)}</p>`); para.length = 0; } };
  while (i < lines.length) {
    const line = lines[i];
    const t = line.trim();
    if (!t) { flush(); i += 1; continue; }
    if (t.startsWith('```')) {
      flush();
      const ind = indentOf(line);
      const code = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) { code.push(lines[i].slice(Math.min(ind, indentOf(lines[i])))); i += 1; }
      i += 1;
      const body = code.join('\n');
      out.push(`<div class="relative my-2"><pre class="p-3 pr-16 rounded-lg bg-gray-950 text-gray-100 text-xs overflow-x-auto"><code>${escape(body)}</code></pre>`
        + `<button type="button" data-action="copy-code" data-text="${escape(body)}" class="absolute top-2 right-2 px-2 py-0.5 rounded text-[11px] bg-white/10 hover:bg-white/20 text-gray-100">Chép</button></div>`);
      continue;
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(t);
    if (h && indentOf(line) === 0) {
      flush();
      const n = h[1].length;
      const size = ['', 'text-2xl', 'text-xl', 'text-base', 'text-sm'][n];
      out.push(`<h${n} id="md-${slug(h[2])}" data-heading="${n}" class="${size} font-semibold mt-6 mb-2 text-gray-900 dark:text-gray-100 scroll-mt-4">${inline(h[2], link)}</h${n}>`);
      i += 1;
      continue;
    }
    if (/^-{3,}$/.test(t)) { flush(); out.push('<hr class="my-6 border-gray-200 dark:border-gray-800">'); i += 1; continue; }
    if (t.startsWith('|') && i + 1 < lines.length && /^\|?\s*:?-{2,}/.test(lines[i + 1].trim())) {
      flush();
      const head = splitRow(t);
      const rows = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith('|')) { rows.push(splitRow(lines[i])); i += 1; }
      out.push(`<div class="my-3 overflow-x-auto"><table class="w-full text-xs border-collapse"><thead><tr>${head.map((c) => `<th class="text-left font-semibold px-2 py-1.5 border-b border-gray-300 dark:border-gray-700">${inline(c, link)}</th>`).join('')}</tr></thead>`
        + `<tbody>${rows.map((r) => `<tr>${r.map((c) => `<td class="align-top px-2 py-1.5 border-b border-gray-200 dark:border-gray-800">${inline(c, link)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
      continue;
    }
    if (t.startsWith('>')) {
      flush();
      const q = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) { q.push(lines[i].trim().replace(/^>\s?/, '')); i += 1; }
      const inner = [];
      blocks(q, link, inner);
      out.push(`<blockquote class="my-2 pl-3 border-l-4 border-amber-500/60 bg-amber-500/5 py-1 pr-2 rounded-r">${inner.join('')}</blockquote>`);
      continue;
    }
    const li = LIST.exec(line);
    if (li) {
      flush();
      const base = li[1].length;
      const ordered = /\d/.test(li[2]);
      const items = [];
      while (i < lines.length) {
        if (!lines[i].trim()) {                                        // a blank line between two items of this list
          let j = i;
          while (j < lines.length && !lines[j].trim()) j += 1;
          const n = j < lines.length ? LIST.exec(lines[j]) : null;
          if (!n || n[1].length !== base || /\d/.test(n[2]) !== ordered) break;
          i = j;
        }
        const m = LIST.exec(lines[i]);
        if (!m || m[1].length !== base || /\d/.test(m[2]) !== ordered) break;
        const content = base + m[2].length + 1;
        const body = [m[3]];
        i += 1;
        while (i < lines.length && (!lines[i].trim() || indentOf(lines[i]) >= content
          || (indentOf(lines[i]) > base && !LIST.exec(lines[i])))) {
          if (!lines[i].trim() && (i + 1 >= lines.length || (lines[i + 1].trim() && indentOf(lines[i + 1]) < content))) break;
          body.push(lines[i].slice(Math.min(content, indentOf(lines[i]))));
          i += 1;
        }
        const inner = [];
        blocks(body, link, inner);
        items.push(`<li class="my-1">${inner.join('').replace(/^<p class="my-2 leading-relaxed">([\s\S]*?)<\/p>/, '$1')}</li>`);
      }
      const start = ordered ? Number(li[2].replace(/\D/g, '')) : 1;
      out.push(ordered ? `<ol class="list-decimal pl-6 my-2"${start !== 1 ? ` start="${start}"` : ''}>${items.join('')}</ol>` : `<ul class="list-disc pl-6 my-2">${items.join('')}</ul>`);
      continue;
    }
    para.push(t);
    i += 1;
  }
  flush();
  return out;
}

export function renderMarkdown(md, { link } = {}) {
  return raw(blocks(String(md || '').replace(/\r\n?/g, '\n').split('\n'), link || (() => null), []).join(''));
}

// [{level, text, id}] of the ## / ### headings (table of contents)
export function headings(md) {
  return String(md || '').split('\n').map((l) => /^(#{2,3})\s+(.*)$/.exec(l)).filter(Boolean)
    .map((m) => ({ level: m[1].length, text: m[2].replace(/[`*]/g, ''), id: `md-${slug(m[2])}` }));
}
