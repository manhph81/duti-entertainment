// Line diff (LCS) for "so sánh phiên bản" (ui/js/util/diff.js): [{t: '=' | '-' | '+', line}]. Big inputs fall back to a
// plain "all removed / all added" so the page never hangs.
export type DiffOp = { t: '=' | '-' | '+' | '…'; line: string };

const MAX = 1500;

export function lineDiff(a: string | null | undefined, b: string | null | undefined): DiffOp[] {
  const x = String(a ?? '').split('\n');
  const y = String(b ?? '').split('\n');
  if (x.length * y.length > MAX * MAX) return [...x.map((line) => ({ t: '-' as const, line })), ...y.map((line) => ({ t: '+' as const, line }))];
  const n = x.length;
  const m = y.length;
  const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i -= 1) {
    for (let j = m - 1; j >= 0; j -= 1) L[i]![j] = x[i] === y[j] ? L[i + 1]![j + 1]! + 1 : Math.max(L[i + 1]![j]!, L[i]![j + 1]!);
  }
  const out: DiffOp[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (x[i] === y[j]) { out.push({ t: '=', line: x[i]! }); i += 1; j += 1; }
    else if (L[i + 1]![j]! >= L[i]![j + 1]!) { out.push({ t: '-', line: x[i]! }); i += 1; }
    else { out.push({ t: '+', line: y[j]! }); j += 1; }
  }
  while (i < n) out.push({ t: '-', line: x[i++]! });
  while (j < m) out.push({ t: '+', line: y[j++]! });
  return out;
}

/** keep only changed lines + `ctx` lines around them; long unchanged runs become "…" */
export function compact(ops: DiffOp[], ctx = 2): DiffOp[] {
  const keep = ops.map((o, k) => o.t !== '=' || ops.slice(Math.max(0, k - ctx), k + ctx + 1).some((p) => p.t !== '='));
  const out: DiffOp[] = [];
  ops.forEach((o, k) => {
    if (keep[k]) out.push(o);
    else if (out.length && out[out.length - 1]!.t !== '…') out.push({ t: '…', line: '' });
  });
  return out;
}

/** a .json file pretty-printed (so a one-line JSON still compares line by line); anything else as it is */
export function pretty(rel: string, text: string): string {
  if (!rel.endsWith('.json')) return text;
  try { return JSON.stringify(JSON.parse(text), null, 2); } catch { return text; }
}

/** the file a version is compared on: its first .json / .md */
export const compareFile = (files: string[] | undefined) => (files ?? []).find((f) => /\.(json|md)$/.test(f)) ?? null;
