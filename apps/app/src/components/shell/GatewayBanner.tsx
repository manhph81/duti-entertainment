import { Text, View } from 'react-native';

import { useStatus } from '@/queries/system';
import { useSession } from '@/stores/session';

/**
 * The gateway cannot be reached / the session ended: one banner for the whole app (like statusError of the old
 * UI). Screens keep the data they already have — this is not a skeleton and not an error card.
 */
export function GatewayBanner() {
  const { error, data } = useStatus();
  const session = useSession((s) => s.status);
  if (session === 'expired') {
    return (
      <View accessibilityRole="alert" className="bg-amber-100 px-4 py-2 dark:bg-amber-900">
        <Text className="text-sm text-amber-900 dark:text-amber-100">Phiên làm việc đã hết — tải lại trang để mở phiên mới.</Text>
      </View>
    );
  }
  if (!error) return null;
  return (
    <View accessibilityRole="alert" className="bg-red-100 px-4 py-2 dark:bg-red-950">
      <Text className="text-sm text-red-800 dark:text-red-200">
        {error.message || 'Không kết nối được gateway'}
        {data ? ' · đang hiện dữ liệu lần trước' : ''}
      </Text>
    </View>
  );
}
