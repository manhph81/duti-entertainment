// "Máy local: online / offline" (ADR-0014, PLAN G8.7): on hosting, the voice / image / music steps need the studio
// machine connected as media worker. Hidden where this process has the media models itself (the studio machine).
import { Text, View } from 'react-native';

import { useWorkers } from '@/queries/system';

export function WorkersPill() {
  const { data } = useWorkers();
  if (!data?.needed) return null;
  const names = data.workers.map((w) => w.identity).join(', ');
  return (
    <View className="flex-row flex-wrap items-center gap-2" testID="workers-pill">
      <View className={`rounded-full px-3 py-1 ${data.online ? 'bg-emerald-100 dark:bg-emerald-900' : 'bg-amber-100 dark:bg-amber-900'}`}>
        <Text className={`text-xs font-semibold ${data.online ? 'text-emerald-700 dark:text-emerald-200' : 'text-amber-700 dark:text-amber-200'}`}>
          {data.online ? `Máy local: online (${data.workers.length})` : 'Máy local: offline'}
        </Text>
      </View>
      <Text className="text-xs text-slate-500">
        {data.online ? names : 'Giọng đọc / ảnh / nhạc chờ máy: uv run python -m services.orchestrator.media_worker --connect <địa chỉ Temporal>'}
      </Text>
    </View>
  );
}
