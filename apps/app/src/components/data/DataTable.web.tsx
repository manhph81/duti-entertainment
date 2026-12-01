// Web: a table of rows (one page at a time, at most 100 rows — paging keeps it small, ADR-0034 §4).
import { Pressable, Text, View } from 'react-native';

import { cellClass, type DataTableProps } from './columns';

export function DataTable<T>({ columns, rows, rowKey, onRowPress, dimmed, empty }: DataTableProps<T>) {
  if (rows.length === 0 && empty) return <>{empty}</>;
  return (
    <View className={`overflow-hidden rounded-xl border border-slate-200 dark:border-slate-800 ${dimmed ? 'opacity-60' : ''}`}
      testID="data-table" role="table">
      <View className="flex-row gap-3 bg-slate-50 px-3 py-2 md:gap-4 md:px-4 dark:bg-slate-900" role="row">
        {columns.map((c) => (
          <Text key={c.key} role="columnheader"
            className={`${cellClass(c)} text-xs font-semibold uppercase text-slate-500 dark:text-slate-400`}>
            {c.title}
          </Text>
        ))}
      </View>
      {rows.map((r) => (
        <Pressable key={rowKey(r)} role="row" disabled={!onRowPress} onPress={() => onRowPress?.(r)}
          className="flex-row items-center gap-3 border-t border-slate-100 px-3 py-3 md:gap-4 md:px-4 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-900">
          {columns.map((c) => (
            <View key={c.key} role="cell" className={cellClass(c)}>
              {c.render(r)}
            </View>
          ))}
        </Pressable>
      ))}
    </View>
  );
}
