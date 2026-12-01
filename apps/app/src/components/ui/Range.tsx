// iOS / Android: − / + buttons (no slider module in the app yet).
import { Pressable, Text, View } from 'react-native';

export function Range({ value, min, max, step, onChange, label, testID }: {
  value: number; min: number; max: number; step: number; onChange: (v: number) => void; label: string; testID?: string;
}) {
  const to = (v: number) => onChange(Math.min(max, Math.max(min, Math.round(v / step) * step)));
  return (
    <View className="flex-1 flex-row items-center gap-2" testID={testID} accessibilityLabel={label}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${label} −`} onPress={() => to(value - step * 2)} className="rounded border border-slate-300 px-2 dark:border-slate-700">
        <Text className="text-slate-700 dark:text-slate-300">−</Text>
      </Pressable>
      <Text className="min-w-10 text-center font-mono text-xs text-slate-600 dark:text-slate-300">{value.toFixed(2)}</Text>
      <Pressable accessibilityRole="button" accessibilityLabel={`${label} +`} onPress={() => to(value + step * 2)} className="rounded border border-slate-300 px-2 dark:border-slate-700">
        <Text className="text-slate-700 dark:text-slate-300">+</Text>
      </Pressable>
    </View>
  );
}
