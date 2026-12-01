// iOS / Android: this phone's pairing (PLAN U4) — which studio, turn notifications on, unpair. Pairing a new phone is
// done from the studio's web page (DevicesCard.web.tsx); a phone cannot pair another one.
import { useRouter } from 'expo-router';
import { BellRing, LogOut, Smartphone } from 'lucide-react-native';
import { Text, View } from 'react-native';

import { Button, Card } from '@/components/ui';
import { enablePush } from '@/lib/pairing';
import { useUnpairThisPhone } from '@/queries/devices';
import { confirm, toast } from '@/stores/feedback';
import { useSession } from '@/stores/session';

export function DevicesCard() {
  const gateway = useSession((s) => s.gatewayUrl);
  const unpair = useUnpairThisPhone();
  const router = useRouter();
  const leave = async () => {
    if (!(await confirm({ title: 'Gỡ ghép điện thoại này?', text: 'Cần quét mã QR mới để vào lại studio.', confirmLabel: 'Gỡ ghép', danger: true }))) return;
    unpair.mutate(undefined, { onSettled: () => router.replace('/pair') });
  };
  const push = async () => {
    toast((await enablePush()) ? 'Đã bật thông báo.' : 'Chưa bật được thông báo (chưa cho phép, hoặc bản app chưa build bằng EAS).', { type: 'info' });
  };
  return (
    <Card title="Điện thoại này" icon={Smartphone} testID="devices-card">
      <View className="gap-3">
        <Text className="text-sm text-slate-700 dark:text-slate-300" testID="device-gateway">
          {gateway ? `Đã ghép với ${gateway}` : 'Chưa ghép với studio nào.'}
        </Text>
        <View className="flex-row flex-wrap gap-3">
          {gateway ? <Button icon={BellRing} label="Bật thông báo" onPress={push} testID="device-push" /> : null}
          {gateway ? <Button kind="danger" icon={LogOut} label="Gỡ ghép" busy={unpair.isPending} onPress={leave} testID="device-unpair-self" />
            : <Button kind="primary" label="Ghép với studio" onPress={() => router.push('/pair')} testID="device-go-pair" />}
        </View>
      </View>
    </Card>
  );
}
