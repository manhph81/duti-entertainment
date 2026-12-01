// Ghép với studio (PLAN U4): opened by the QR's deep link duti://pair?u=<studio>&c=<code> (the phone's camera), or by
// hand: the studio address + the 8-character code shown under the QR. Only the app on a phone can be paired.
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Link2 } from 'lucide-react-native';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { Button, Card, Input, Label, PageHeader } from '@/components/ui';
import { pairError } from '@/lib/pairing';
import { usePairThisPhone } from '@/queries/devices';
import { toast } from '@/stores/feedback';

const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? '';

export default function Pair() {
  const params = useLocalSearchParams<{ u?: string; c?: string }>();
  const router = useRouter();
  const pair = usePairThisPhone();
  const [gateway, setGateway] = useState(() => one(params.u));
  const [code, setCode] = useState(() => one(params.c));
  const [name, setName] = useState('');
  const err = pairError(gateway, code);
  const submit = () =>
    pair.mutate({ gateway, code, name }, {
      onSuccess: () => {
        toast('Đã ghép với studio.', { type: 'success' });
        router.replace('/');
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <PageHeader title="Ghép với studio" subtitle="Quét mã QR trên trang Trạng thái của studio, hoặc nhập địa chỉ + mã." />
      <Card title="Mã ghép" icon={Link2} testID="pair-card">
        <View className="gap-3">
          <Label text="Địa chỉ studio">
            <Input value={gateway} onChangeText={setGateway} autoCapitalize="none" keyboardType="url" placeholder="https://…" testID="pair-gateway" />
          </Label>
          <Label text="Mã (8 ký tự)">
            <Input value={code} onChangeText={setCode} autoCapitalize="characters" placeholder="ABCD-EFGH" testID="pair-code" />
          </Label>
          <Label text="Tên điện thoại (hiện trong danh sách của studio)">
            <Input value={name} onChangeText={setName} placeholder="iPhone của …" testID="pair-name" />
          </Label>
          {err && (gateway || code) ? <Text className="text-xs text-red-500" testID="pair-error">{err}</Text> : null}
          <Button kind="primary" label="Ghép" busy={pair.isPending} disabled={!!err} onPress={submit} testID="pair-submit" />
        </View>
      </Card>
    </ScrollView>
  );
}
