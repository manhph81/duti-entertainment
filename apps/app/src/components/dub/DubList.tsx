// Tab "Danh sách" of Lồng tiếng truyện: the story-dub jobs (newest first) → the usual job page (approve, post there).
import { useRouter } from 'expo-router';
import { Text, View } from 'react-native';

import { JobTable } from '@/components/jobs/lists';
import { SkeletonTable, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Card, TextLink } from '@/components/ui';
import { cardsKnowPipeline, dubCards } from '@/lib/dub';
import { useDubJobs } from '@/queries/dub';

export function DubList() {
  const router = useRouter();
  const q = useDubJobs();
  const skeleton = useSkeleton(q.isPending);
  const items = q.data?.items;
  // an older gateway: GET /api/jobs cards do not say their pipeline — the list cannot be told apart here
  const unknown = !!items?.length && !cardsKnowPipeline(items);
  return (
    <Card title="Job lồng tiếng truyện" testID="dub-list">
      {q.data ? (
        unknown ? (
          <View className="gap-2" testID="dub-list-unknown">
            <Text className="text-sm text-slate-600 dark:text-slate-400">Gateway này chưa cho biết loại của từng job — xem các job ở Video của tôi.</Text>
            <TextLink label="Mở Video của tôi" onPress={() => router.push('/videos' as never)} />
          </View>
        ) : <JobTable jobs={dubCards(items)} empty="Chưa có job lồng tiếng truyện nào — tạo ở tab Tạo." />
      ) : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <SkeletonTable rows={4} columns={4} /> : null}
    </Card>
  );
}
