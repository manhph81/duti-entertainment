// A route whose real screen comes in a later Track UI step: says which step, and links the same page of the old UI
// (served at /ui-legacy/ while both exist, ADR-0010 §4).
import { Platform, Pressable, Text, View } from 'react-native';

import { findNav } from './nav';

export function ScreenPlaceholder({ path }: { path: string }) {
  const nav = findNav(path);
  const legacy = `/ui-legacy/#${path}`;
  return (
    <View className="gap-3 p-6" testID="screen-placeholder">
      <Text className="text-lg font-semibold text-slate-800 dark:text-slate-100">{nav?.label ?? path}</Text>
      <Text className="text-slate-600 dark:text-slate-300">
        Màn này đang được chuyển sang app mới (PLAN Track UI, bước {nav?.phase ?? 'U1–U3'}).
      </Text>
      {Platform.OS === 'web' ? (
        <Pressable accessibilityRole="link" onPress={() => globalThis.location?.assign(legacy)}>
          <Text className="text-brand-600 underline">Mở màn này ở giao diện cũ</Text>
        </Pressable>
      ) : (
        <Text className="text-slate-500">Trong lúc chờ, dùng bản web ở máy studio.</Text>
      )}
    </View>
  );
}
