import type { ReactNode } from 'react';

export interface Column<T> {
  key: string;
  title: string;
  /** NativeWind width class of the cell, e.g. "w-24" or "flex-1" (default) */
  className?: string;
  /** web table: hidden below `md` (phone) so the main columns keep their room */
  secondary?: boolean;
  render: (row: T) => ReactNode;
}

/** Classes of a web table cell / header: its width, and hidden on a phone when secondary. */
export function cellClass<T>(c: Column<T>): string {
  return `${c.className ?? 'min-w-0 flex-1'}${c.secondary ? ' hidden md:flex' : ''}`;
}

export interface DataTableProps<T> {
  columns: Column<T>[];
  rows: readonly T[];
  rowKey: (row: T) => string;
  onRowPress?: (row: T) => void;
  /** previous page shown while the next loads (keepPreviousData): dimmed, not a skeleton */
  dimmed?: boolean;
  empty?: ReactNode;
}
