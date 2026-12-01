// What stands in for a feature this deploy profile turned off (ADR-0011 layer 4): the button / form is hidden, the reason
// (config/capabilities.yaml disabled_reason) is shown instead. reason "" → render nothing.
import { Ban } from 'lucide-react-native';
import { Text, View } from 'react-native';

export function CapOff({ reason, what, testID = 'cap-off' }: { reason: string; what?: string; testID?: string }) {
  if (!reason) return null;
  return (
    <View testID={testID} className="flex-row items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/5 p-2">
      <Ban size={14} color="#d97706" style={{ marginTop: 2 }} />
      <Text className="min-w-0 flex-1 text-xs text-slate-700 dark:text-slate-200">{what ? <Text className="font-semibold">{what}: </Text> : null}{reason}</Text>
    </View>
  );
}
