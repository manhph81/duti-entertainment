// Kênh (ChannelsView, list): one card per profile (library/channels/<id>/channel.json) + "Thêm kênh".
import { useRouter } from 'expo-router';
import { Plus } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import type { ChannelSummary } from '@/api/types';
import { SkeletonCard, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, Chip, Dialog, Input, Label, PageHeader } from '@/components/ui';
import { CHANNEL_ID_RE, ready } from '@/lib/channel';
import { useCreateChannel } from '@/queries/channels';
import { useChannels } from '@/queries/library';
import { toast } from '@/stores/feedback';

function ChannelCard({ c, isDefault, onPress }: { c: ChannelSummary; isDefault: boolean; onPress: () => void }) {
  const v = c.voice ?? {};
  return (
    <Pressable accessibilityRole="link" onPress={onPress} testID={`channel-${c.id}`}
      className="gap-2 rounded-xl border border-slate-200 bg-white p-4 hover:border-brand-500/60 dark:border-slate-800 dark:bg-slate-900">
      <View className="flex-row items-center justify-between gap-2">
        <View className="min-w-0 flex-1">
          <Text numberOfLines={1} className="font-semibold text-slate-900 dark:text-slate-100">
            📺 {c.name || c.id} {c.handle ? <Text className="text-xs font-normal text-slate-500">{c.handle}</Text> : null}
          </Text>
          <Text className="text-[11px] text-slate-500">library/channels/{c.id}</Text>
        </View>
        <View className="flex-row gap-1">
          {c.draft ? <Chip label="nháp" tone="amber" /> : null}
          {isDefault ? <Chip label="mặc định" tone="indigo" /> : null}
        </View>
      </View>
      {c.error ? <Text className="text-xs text-red-500">⚠ {c.error}</Text> : (
        <>
          <Text numberOfLines={2} className="text-xs text-slate-600 dark:text-slate-300">👤 {c.audience ?? ''}</Text>
          <Text numberOfLines={1} className="text-xs text-slate-500">🎙 {v.tone ?? ''}</Text>
          <View className="flex-row flex-wrap items-center gap-1">
            {(c.hashtags ?? []).map((h) => <Text key={h} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">{h}</Text>)}
            {(v.words_never ?? []).length ? <Text className="text-[11px] text-slate-500">· {v.words_never?.length} từ cấm</Text> : null}
          </View>
        </>
      )}
    </Pressable>
  );
}

function NewChannel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const [id, setId] = useState('');
  const [name, setName] = useState('');
  const create = useCreateChannel();
  const submit = () => {
    if (!CHANNEL_ID_RE.test(id)) { toast('Mã kênh: chữ thường a-z, số, - _ (bắt đầu bằng chữ / số, ≤ 40 ký tự).', { type: 'warn' }); return; }
    if (!name.trim()) { toast('Nhập tên kênh.', { type: 'warn' }); return; }
    create.mutate({ id, name: name.trim() }, {
      onSuccess: (c) => {
        onClose();
        setId(''); setName('');
        toast(`Đã tạo kênh ${c.name}. Sửa hồ sơ cho đúng kênh của bạn rồi bấm Lưu.`, { type: 'success', ms: 6000 });
        router.push(`/channels/${c.id}` as never);
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  return (
    <Dialog open={open} onClose={onClose} title="Thêm kênh" testID="new-channel"
      actions={<><Button label="Huỷ" onPress={onClose} /><Button kind="primary" label="Tạo" busy={create.isPending} onPress={submit} testID="new-channel-go" /></>}>
      <View className="gap-3 md:flex-row">
        <View className="md:flex-1">
          <Label text="Mã kênh (a-z, 0-9, - _)" hint="Tên thư mục: library/channels/<mã>. Kênh mặc định là “main” (config channel.default).">
            <Input value={id} onChangeText={(t) => setId(t.trim())} placeholder="vd: main, congnghe" autoCapitalize="none" maxLength={40} testID="new-channel-id" />
          </Label>
        </View>
        <View className="md:flex-1">
          <Label text="Tên kênh"><Input value={name} onChangeText={setName} maxLength={80} placeholder="vd: Ngủ Ngon Mỗi Ngày" testID="new-channel-name" /></Label>
        </View>
      </View>
      <Text className="text-[11px] text-slate-500">Kênh mới có sẵn nội dung mẫu và ở trạng thái nháp (chưa áp dụng cho job nào) — sửa cho đúng kênh của bạn rồi bấm Lưu.</Text>
    </Dialog>
  );
}

export default function Channels() {
  const router = useRouter();
  const q = useChannels();
  const skeleton = useSkeleton(q.isPending);
  const [adding, setAdding] = useState(false);
  const list = q.data?.channels ?? [];
  const usableDefault = list.some((c) => c.id === q.data?.default && ready(c));
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6">
      <PageHeader title="Kênh" subtitle="Hồ sơ dùng chung cho mọi video của kênh: khán giả, giọng điệu, từ cấm, look ảnh, giọng đọc, hashtag. Chi tiết: docs/COMMANDS.md mục 4b."
        right={<Button kind="primary" icon={Plus} label="Thêm kênh" onPress={() => setAdding(true)} testID="add-channel" />} />
      {q.data ? (list.length ? (
        <View className="flex-row flex-wrap gap-4">
          {list.map((c) => (
            <View key={c.id} className="w-full lg:w-[48%] 2xl:w-[31%]">
              <ChannelCard c={c} isDefault={c.id === q.data?.default} onPress={() => router.push(`/channels/${c.id}` as never)} />
            </View>
          ))}
        </View>
      ) : <EmptyState title="Chưa có kênh" hint="Bấm “Thêm kênh”. Kênh đầu tiên lưu xong sẽ là kênh mặc định của mọi video." />)
        : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <View className="gap-4 lg:flex-row"><SkeletonCard /><SkeletonCard /></View> : null}
      {list.length && !usableDefault ? (
        <Text className="text-xs text-amber-600">Chưa có kênh mặc định dùng được: lưu hồ sơ một kênh (bỏ nháp), rồi bấm “Đặt làm mặc định” nếu có nhiều kênh.</Text>
      ) : null}
      <NewChannel open={adding} onClose={() => setAdding(false)} />
    </ScrollView>
  );
}
