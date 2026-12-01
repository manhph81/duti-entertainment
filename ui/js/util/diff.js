// Line diff (LCS) for the "so sánh phiên bản" view: [{t: '=' | '-' | '+', line}]. Big inputs fall back to a plain
// "all removed / all added" so the page never hangs.
const MAX = 1500;

export function lineDiff(a, b) {
  const x = String(a ?? '').split('\n');
  const y = String(b ?? '').split('\n');
  if (x.length * y.length > MAX * MAX) return [...x.map((line) => ({ t: '-', line })), ...y.map((line) => ({ t: '+', line }))];
  const n = x.length;
  const m = y.length;
  const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i -= 1) for (let j = m - 1; j >= 0; j -= 1) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (x[i] === y[j]) { out.push({ t: '=', line: x[i] }); i += 1; j += 1; } else if (L[i + 1][j] >= L[i][j + 1]) { out.push({ t: '-', line: x[i] }); i += 1; } else { out.push({ t: '+', line: y[j] }); j += 1; }
  }
  while (i < n) out.push({ t: '-', line: x[i++] });
  while (j < m) out.push({ t: '+', line: y[j++] });
  return out;
}

// keep only changed lines + `ctx` lines around them; long unchanged runs become "…"
export function compact(ops, ctx = 2) {
  const keep = ops.map((o, k) => o.t !== '=' || ops.slice(Math.max(0, k - ctx), k + ctx + 1).some((p) => p.t !== '='));
  const out = [];
  ops.forEach((o, k) => { if (keep[k]) out.push(o); else if (out.length && out[out.length - 1].t !== '…') out.push({ t: '…', line: '' }); });
  return out;
}
