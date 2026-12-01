// Series (SeriesView.js list): the list first; the create form after "Tạo series" (/series?new=1 opens it, ?channel=<id>
// = that channel's series + pre-picked on the form — "Tạo series cho kênh này" on a channel page).
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ListVideo, Plus, X } from 'lucide-react-native';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { SeriesForm } from '@/components/series/SeriesForm';
import { SeriesCard } from '@/components/series/parts';
import { SkeletonCard, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, Card, PageHeader, TextLink } from '@/components/ui';
import { useSeriesPage } from '@/queries/series';

export default function SeriesList() {
  const params = useLocalSearchParams<{ channel?: string; new?: string }>();
  const router = useRouter();
  const channel = params.channel ?? '';
  const [showForm, setShowForm] = useState(params.new === '1');
  const q = useSeriesPage(channel);
  const skeleton = useSkeleton(q.isPending);
  const list = q.data?.items;
  const open = <Button kind="primary" icon={Plus} label="Tạo series" onPress={() => setShowForm(true)} testID="series-new" />;
  return (
    <ScrollView className="flex-1" contentContainerClassName="p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <View className="mx-auto w-full max-w-5xl gap-5">
        <PageHeader title="Series video" right={showForm ? undefined : open}
          subtitle="1 chủ đề lớn → N tập nối nhau (tập trước kết bằng câu hỏi của tập sau). Model lập kế hoạch: research chung + danh sách tập (series truyện: nhân vật, bối cảnh + diễn biến từng tập); bạn duyệt 1 lần rồi các tập chạy như video thường." />
        {showForm ? (
          <Card title="Tạo series mới" icon={ListVideo} testID="series-new-card"
            right={<Button small icon={X} label="Đóng" onPress={() => setShowForm(false)} />}>
            <SeriesForm channel={channel} estimate={q.data?.estimate} />
          </Card>
        ) : null}
        {channel ? (
          <View className="flex-row items-center gap-3 rounded-lg border border-brand-500/30 bg-brand-500/5 px-3 py-2">
            <Text className="text-sm text-slate-700 dark:text-slate-300">📺 Series của kênh</Text>
            <TextLink label={channel} onPress={() => router.push(`/channels/${channel}` as never)} />
            <View className="flex-1" />
            <TextLink small label="Xem tất cả" onPress={() => router.setParams({ channel: '' } as never)} />
          </View>
        ) : null}
        {list ? (list.length ? (
          <View testID="series-list" className="flex-row flex-wrap gap-3">
            {list.map((c) => <View key={c.id} className="w-full md:w-[48%] xl:w-[32%]"><SeriesCard c={c} /></View>)}
          </View>
        ) : (
          <View className="items-center gap-3 py-8">
            <EmptyState title={channel ? 'Kênh này chưa có series nào.' : 'Chưa có series nào.'} />
            {showForm ? null : <Button kind="primary" icon={Plus} label="Tạo series đầu tiên" onPress={() => setShowForm(true)} />}
          </View>
        )) : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
          : skeleton ? <View className="flex-row flex-wrap gap-3">{[0, 1, 2].map((i) => <View key={i} className="w-full md:w-[32%]"><SkeletonCard /></View>)}</View> : null}
      </View>
    </ScrollView>
  );
}
