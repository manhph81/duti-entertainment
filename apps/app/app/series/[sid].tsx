// One series (SeriesView.js detail): head + actions, Agent chat boxes, the outline, the episodes as videos, auto-publish
// (PB8), the plan editor, then the story bible or the shared research. Polls while it plans / runs / waits on the agent
// (lib/series seriesPoll). One page rendered at build time serves every id; the id is read in the client.
import { useLocalSearchParams } from 'expo-router';
import { BookOpen, Clapperboard, ListOrdered, MessageSquare, NotebookPen, Search } from 'lucide-react-native';
import { ScrollView, View } from 'react-native';

import type { SeriesActionBody } from '@/api/types';
import { ChatPlanBox, ChatRunBox, OutlineBox } from '@/components/series/boxes';
import { PlanEditor } from '@/components/series/PlanEditor';
import { PublishSchedule } from '@/components/series/PublishSchedule';
import { SeriesHeader } from '@/components/series/SeriesHeader';
import { ResearchPool, StoryBible, Timeline } from '@/components/series/parts';
import { SkeletonText, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Card } from '@/components/ui';
import { planEditable, planKey } from '@/lib/series';
import { useSeries, useSeriesAct } from '@/queries/series';
import { toast, useTaskLogWindow } from '@/stores/feedback';

export default function SeriesDetail() {
  const { sid = '' } = useLocalSearchParams<{ sid: string }>();
  const q = useSeries(sid);
  const act = useSeriesAct(sid);
  const showLog = useTaskLogWindow((x) => x.show);
  const skeleton = useSkeleton(q.isPending);
  const d = q.data;

  const run = (body: SeriesActionBody) => act.mutate(body, {
    onSuccess: (r) => {
      if (r.reply) toast(r.reply, { type: 'success', ms: 6000 });
      if (r.task) showLog(r.task.id);
    },
    onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
  });

  if (!d) {
    return (
      <ScrollView className="flex-1" contentContainerClassName="p-3 md:p-6">
        <View className="mx-auto w-full max-w-5xl gap-5">
          {q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
            : skeleton ? <><Card title="Series"><SkeletonText lines={6} /></Card><Card title="Kế hoạch"><SkeletonText lines={8} /></Card></> : null}
        </View>
      </ScrollView>
    );
  }
  const s = d.series;
  const story = s.settings.mode === 'story';
  return (
    <ScrollView className="flex-1" contentContainerClassName="p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <View className="mx-auto w-full max-w-5xl gap-5">
        <View className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <SeriesHeader d={d} act={run} busy={act.isPending} />
        </View>
        {d.agent_chat ? <Card title="Agent chat" icon={MessageSquare}><ChatRunBox d={d} /></Card> : null}
        {d.plan_chat && !d.agent_chat ? <Card title="Agent chat" icon={MessageSquare}><ChatPlanBox d={d} /></Card> : null}
        <Card title={story ? 'Phác thảo' : 'Dàn ý'} icon={NotebookPen}><OutlineBox key={s.outline ?? ''} d={d} act={run} busy={act.isPending} /></Card>
        {s.episodes.some((e) => e.job) ? <Card title="Các tập" icon={Clapperboard}><Timeline d={d} eps={s.episodes} /></Card> : null}
        {s.episodes.length ? <PublishSchedule sid={s.id} /> : null}
        {s.episodes.length ? (
          <Card title={`Kế hoạch ${s.episodes.length} tập`} icon={ListOrdered}>
            <PlanEditor key={planKey(s)} d={d} editable={planEditable(d)} />
          </Card>
        ) : null}
        {story ? (
          <Card title={`Bối cảnh truyện (${d.story?.characters?.length ?? 0} nhân vật)`} icon={BookOpen}><StoryBible b={d.story} /></Card>
        ) : (
          <Card title={`Research chung (${d.research?.facts?.length ?? 0} fact)`} icon={Search}><ResearchPool facts={d.research?.facts ?? []} /></Card>
        )}
      </View>
    </ScrollView>
  );
}
