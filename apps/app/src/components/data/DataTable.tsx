// iOS / Android: rows in a FlashList (only what is on screen is drawn, ADR-0034 §4). Web: DataTable.web.tsx.
import { FlashList } from '@shopify/flash-list';
import { Pressable, Text, View } from 'react-native';

import type { DataTableProps } from './columns';

export function DataTable<T>({ columns, rows, rowKey, onRowPress, dimmed, empty }: DataTableProps<T>) {
  if (rows.length === 0 && empty) return <>{empty}</>;
  return (
    <View className={`flex-1 ${dimmed ? 'opacity-60' : ''}`} testID="data-table">
      <FlashList
        data={rows as T[]}
        keyExtractor={rowKey}
        renderItem={({ item }) => (
          <Pressable accessibilityRole={onRowPress ? 'button' : undefined} disabled={!onRowPress}
            onPress={() => onRowPress?.(item)}
            className="gap-1 border-b border-slate-100 px-4 py-3 dark:border-slate-800">
            {columns.map((c) => (
              <View key={c.key} className="flex-row gap-2">
                <Text className="w-28 text-xs text-slate-500 dark:text-slate-400">{c.title}</Text>
                <View className="flex-1">{c.render(item)}</View>
              </View>
            ))}
          </Pressable>
        )}
      />
    </View>
  );
}
