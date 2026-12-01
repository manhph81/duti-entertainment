import { Link } from 'expo-router';
import { Text, View } from 'react-native';

import { DEFAULT_PATH } from '@/components/shell/nav';

export default function NotFound() {
  return (
    <View className="gap-2 p-6">
      <Text className="text-lg font-semibold text-slate-800 dark:text-slate-100">Không có trang này</Text>
      <Link href={DEFAULT_PATH as never} className="text-brand-600 underline">
        Về Video của tôi
      </Link>
    </View>
  );
}
