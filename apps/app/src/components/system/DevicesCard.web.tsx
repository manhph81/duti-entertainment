// Web (the studio owner): pair a phone by QR (PLAN U4), list the paired phones, unpair, send a test push.
// The QR holds the deep link duti://pair?u=…&c=…; the phone's camera opens it in the app. The code is shown too, to type
// on the phone when the camera cannot read the screen. A code is good for 10 minutes and works once.
import { BellRing, QrCode, Smartphone, Trash2 } from 'lucide-react-native';
import { useState } from 'react';
import { Image, Text, View } from 'react-native';

import type { DevicePairing, PairedDevice } from '@/api/types';
import { SkeletonText } from '@/components/skeleton';
import { Button, Card, Input, Label } from '@/components/ui';
import { useHydrated } from '@/lib/hydrated';
import { isLoopback } from '@/lib/pairing';
import { useDevices, useStartPairing, useTestPush, useUnpairDevice } from '@/queries/devices';
import { confirm, toast } from '@/stores/feedback';

const when = (t: number) => new Date(t * 1000).toLocaleString('vi-VN');

function Pairing({ p }: { p: DevicePairing }) {
  return (
    <View className="flex-row flex-wrap items-start gap-4" testID="device-pairing">
      {p.qr_svg ? (
        <Image source={{ uri: `data:image/svg+xml;utf8,${encodeURIComponent(p.qr_svg)}` }} style={{ width: 200, height: 200 }}
          accessibilityLabel="Mã QR ghép điện thoại" testID="device-qr" />
      ) : null}
      <View className="min-w-0 flex-1 gap-1">
        <Text className="text-sm text-slate-700 dark:text-slate-300">
          {p.qr_svg ? 'Mở camera của điện thoại (đã cài app Duti), quét mã QR.' : 'Máy chưa có thư viện vẽ QR (segno): trên điện thoại mở app Duti → Ghép với studio, nhập:'}
        </Text>
        <Text className="text-xs text-slate-500">Địa chỉ studio: {p.gateway}</Text>
        <Text className="font-mono text-2xl font-bold tracking-widest text-slate-900 dark:text-slate-100" testID="device-code">
          {p.code.slice(0, 4)}-{p.code.slice(4)}
        </Text>
        <Text className="text-xs text-slate-500">Hết hạn lúc {when(p.expires_at)} · dùng được 1 lần.</Text>
      </View>
    </View>
  );
}

function Row({ d }: { d: PairedDevice }) {
  const unpair = useUnpairDevice();
  const remove = async () => {
    if (!(await confirm({ title: `Gỡ ${d.name}?`, text: 'Điện thoại này không vào được studio nữa, cũng không nhận thông báo.', confirmLabel: 'Gỡ', danger: true }))) return;
    unpair.mutate(d.id, { onError: (e) => toast(e.message, { type: 'error' }) });
  };
  return (
    <View className="flex-row flex-wrap items-center gap-2 border-t border-slate-100 py-2 dark:border-slate-800" testID={`device-${d.id}`}>
      <Smartphone size={16} color="#64748b" />
      <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">{d.name}</Text>
      <Text className="text-xs text-slate-500">
        {d.platform} · ghép {when(d.created_at)} · dùng lần cuối {when(d.last_used)} · {d.push ? 'có thông báo' : 'chưa bật thông báo'}
      </Text>
      <View className="ml-auto"><Button small kind="danger" icon={Trash2} label="Gỡ" busy={unpair.isPending} onPress={remove} testID={`device-unpair-${d.id}`} /></View>
    </View>
  );
}

export function DevicesCard() {
  const list = useDevices();
  const start = useStartPairing();
  const push = useTestPush();
  // the page is built without a `location` (SSG): the address of this tab only after hydration, else the built page
  // (no address, no loopback warning) and the first client paint differ — React error #418 on Trạng thái
  const hydrated = useHydrated();
  const [typed, setGateway] = useState<string | null>(null);
  const gateway = typed ?? (hydrated ? (globalThis.location?.origin ?? '') : '');
  const local = isLoopback(gateway);
  const begin = () =>
    start.mutate(gateway, { onError: (e) => toast(e.message, { type: 'error', ms: 8000 }) });
  const test = () =>
    push.mutate(undefined, {
      onSuccess: (r) => toast(r.sent ? `Đã gửi tới ${r.sent} điện thoại.` : 'Chưa có điện thoại nào bật thông báo.', { type: r.sent ? 'success' : 'warn' }),
      onError: (e) => toast(e.message, { type: 'error' }),
    });
  const devices = list.data ?? [];
  return (
    <Card title="Điện thoại (app Duti)" icon={Smartphone} testID="devices-card">
      <View className="gap-3">
        <Label text="Địa chỉ studio điện thoại sẽ dùng">
          <Input value={gateway} onChangeText={setGateway} autoCapitalize="none" testID="device-gateway" />
        </Label>
        {local ? (
          <Text className="text-xs text-amber-600 dark:text-amber-300" testID="device-loopback">
            Đây là địa chỉ của chính máy studio, điện thoại không mở được. Dùng địa chỉ tunnel của cổng 8080 (đăng nhập từ xa) hoặc địa chỉ hosting.
          </Text>
        ) : null}
        <View className="flex-row flex-wrap gap-3">
          <Button kind="primary" icon={QrCode} label={start.data ? 'Tạo mã mới' : 'Ghép điện thoại'} busy={start.isPending} onPress={begin} testID="device-pair" />
          {devices.length ? <Button icon={BellRing} label="Gửi thông báo thử" busy={push.isPending} onPress={test} testID="device-test-push" /> : null}
        </View>
        {start.data ? <Pairing p={start.data} /> : null}
        {list.data ? (
          devices.length ? devices.map((d) => <Row key={d.id} d={d} />) : <Text className="text-sm text-slate-500" testID="devices-empty">Chưa ghép điện thoại nào.</Text>
        ) : list.error ? <Text className="text-sm text-red-500">{list.error.message}</Text> : <SkeletonText lines={2} />}
      </View>
    </Card>
  );
}
