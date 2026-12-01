import { Pressable, Text, View } from 'react-native';

import { PAGE_SIZES, pageWindow, type PageInfo } from './paging';

interface Props extends PageInfo {
  onPage: (page: number) => void;
  onSize?: (size: number) => void;
  /** a new page is loading: the buttons stay, the table keeps the previous page dimmed */
  busy?: boolean;
}

/** Page buttons + page size + total (ADR-0034 §4). Nothing when everything fits on one page and no size choice. */
export function Pagination({ page, pages, size, total, onPage, onSize, busy }: Props) {
  if (pages <= 1 && !onSize) return null;
  const btn = 'min-w-9 items-center rounded-md px-2 py-1.5';
  return (
    <View className="flex-row flex-wrap items-center justify-between gap-3 px-1 py-3" accessibilityRole="toolbar">
      <Text className="text-sm text-slate-500 dark:text-slate-400">{total} mục</Text>
      <View className="flex-row items-center gap-1" accessibilityLabel={`Trang ${page} / ${pages}`}>
        <Pressable accessibilityRole="button" accessibilityLabel="Trang trước" disabled={page <= 1 || busy}
          onPress={() => onPage(page - 1)} className={`${btn} ${page <= 1 ? 'opacity-40' : ''}`}>
          <Text className="text-slate-700 dark:text-slate-200">‹</Text>
        </Pressable>
        {pageWindow(page, pages).map((n, i) =>
          n === null ? (
            <Text key={`gap${i}`} className="px-1 text-slate-400">…</Text>
          ) : (
            <Pressable key={n} accessibilityRole="button" accessibilityLabel={`Trang ${n}`}
              accessibilityState={{ selected: n === page }} disabled={n === page || busy} onPress={() => onPage(n)}
              className={`${btn} ${n === page ? 'bg-brand-600' : ''}`}>
              <Text className={n === page ? 'font-semibold text-white' : 'text-slate-700 dark:text-slate-200'}>{n}</Text>
            </Pressable>
          ),
        )}
        <Pressable accessibilityRole="button" accessibilityLabel="Trang sau" disabled={page >= pages || busy}
          onPress={() => onPage(page + 1)} className={`${btn} ${page >= pages ? 'opacity-40' : ''}`}>
          <Text className="text-slate-700 dark:text-slate-200">›</Text>
        </Pressable>
      </View>
      {onSize ? (
        <View className="flex-row items-center gap-1">
          {PAGE_SIZES.map((s) => (
            <Pressable key={s} accessibilityRole="button" accessibilityLabel={`${s} mục mỗi trang`}
              accessibilityState={{ selected: s === size }} onPress={() => onSize(s)}
              className={`rounded-md px-2 py-1 ${s === size ? 'bg-slate-200 dark:bg-slate-700' : ''}`}>
              <Text className="text-sm text-slate-600 dark:text-slate-300">{s}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}
    </View>
  );
}
