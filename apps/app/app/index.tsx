// `/ui/` → the default screen. Old links `/ui/#/videos/0003` (LINE messages, bookmarks) land here too: the hash is
// only known in the browser, so the redirect happens after mount (the static page shows the skeleton meanwhile).
import { useRouter } from 'expo-router';
import { useEffect } from 'react';
import { View } from 'react-native';

import { DEFAULT_PATH, pathFromLegacyHash } from '@/components/shell/nav';
import { SkeletonTable } from '@/components/skeleton';

export default function Index() {
  const router = useRouter();
  useEffect(() => {
    router.replace((pathFromLegacyHash(globalThis.location?.hash) ?? DEFAULT_PATH) as never);
  }, [router]);
  return (
    <View className="p-6">
      <SkeletonTable rows={6} />
    </View>
  );
}
