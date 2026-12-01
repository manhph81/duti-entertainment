// Error and empty are their own states, never a skeleton (ADR-0034 §5).
import { Pressable, Text, View } from 'react-native';

export function ErrorCard({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <View accessibilityRole="alert" testID="error-card" className="gap-2 rounded-xl border border-red-200 bg-red-50 p-4 dark:border-red-900 dark:bg-red-950">
      <Text className="text-sm text-red-800 dark:text-red-200">{msg}</Text>
      {onRetry ? (
        <Pressable accessibilityRole="button" onPress={onRetry} className="self-start rounded-md bg-red-600 px-3 py-1.5">
          <Text className="text-sm font-medium text-white">Thử lại</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <View className="items-center gap-1 rounded-xl border border-dashed border-slate-300 p-8 dark:border-slate-700">
      <Text className="font-medium text-slate-700 dark:text-slate-200">{title}</Text>
      {hint ? <Text className="text-sm text-slate-500 dark:text-slate-400">{hint}</Text> : null}
    </View>
  );
}
