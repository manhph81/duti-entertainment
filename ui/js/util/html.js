// html`` tagged template: every interpolated value is HTML-escaped (topics, captions and file names come from
// model output and LINE messages), except values wrapped in raw() or produced by another html`` call.
// Arrays are joined, null/undefined/false render as nothing.

const SAFE = Symbol('safe');

export function raw(s) {
  return { [SAFE]: true, toString: () => String(s ?? '') };
}

export function escape(v) {
  return String(v)
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

function render(v) {
  if (v === null || v === undefined || v === false) return '';
  if (Array.isArray(v)) return v.map(render).join('');
  if (typeof v === 'object' && v[SAFE]) return v.toString();
  return escape(v);
}

export function html(strings, ...values) {
  let out = strings[0];
  values.forEach((v, i) => { out += render(v) + strings[i + 1]; });
  return raw(out);
}

// Class list helper: cls('a', cond && 'b', {c: true}) → "a b c"
export function cls(...parts) {
  return parts.flatMap((p) => (p && typeof p === 'object' ? Object.keys(p).filter((k) => p[k]) : [p]))
    .filter(Boolean).join(' ');
}
