// Paging shared by every table (ADR-0034 §4). Page sizes = ui/js/components/Pagination.js PAGE_SIZES.
export const PAGE_SIZES = [25, 50, 100] as const;
export const DEFAULT_PAGE_SIZE = 50;

export interface PageInfo {
  page: number;
  pages: number;
  size: number;
  total: number;
}

/** A size from the URL / a select: only the known ones, else the default (same as VideosView). */
export function pageSizeOf(v: unknown): number {
  const n = Number(v);
  return (PAGE_SIZES as readonly number[]).includes(n) ? n : DEFAULT_PAGE_SIZE;
}

/** Paging in the app for lists the API returns whole (beat, music, characters…): same shape as the server's. */
export function clientPage<T>(items: readonly T[], page: number, size: number): { items: T[] } & PageInfo {
  const total = items.length;
  const pages = Math.max(1, Math.ceil(total / size));
  const p = Math.min(Math.max(1, Math.floor(page) || 1), pages);
  return { items: items.slice((p - 1) * size, p * size), page: p, pages, size, total };
}

/** Page numbers to draw: first, last, the current ±1, and gaps (null) — "1 … 4 5 6 … 20". */
export function pageWindow(page: number, pages: number): (number | null)[] {
  const want = new Set([1, pages, page - 1, page, page + 1].filter((n) => n >= 1 && n <= pages));
  const sorted = [...want].sort((a, b) => a - b);
  const out: (number | null)[] = [];
  sorted.forEach((n, i) => {
    const prev = sorted[i - 1];
    if (i > 0 && prev !== undefined && n - prev > 1) out.push(null);
    out.push(n);
  });
  return out;
}
