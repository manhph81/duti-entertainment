// Làm hoạt hình 2D (AnimView.js, docs/ANIMATION-PLAN.md A6–A7): flat 2D puppet cartoons made on this machine (HyperFrames).
//   /anim?tab=san-xuat   topic → 1 video or a series, cast, format; the cartoon jobs   (components/anim/Production)
//   /anim?tab=nhan-vat   characters: from the PROMPT design sheets, voice, approve     (components/anim/Characters)
//   /anim?tab=phong      backgrounds as 9:16 / 16:9 show them                            (components/anim/Production)
//   /anim/job/<id>       watch an episode, change its lines, voices, render            (app/anim/job/[id].tsx)
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Clapperboard, Drama, Image as ImageIcon, type LucideIcon } from 'lucide-react-native';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { CharactersTab } from '@/components/anim/Characters';
import { BackgroundsTab, ProductionTab } from '@/components/anim/Production';
import { SkeletonCard, useSkeleton } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { PageHeader } from '@/components/ui';
import { ANIM_TABS, animTab, type AnimTab } from '@/lib/anim';
import { useHydrated } from '@/lib/hydrated';
import { useAnim } from '@/queries/anim';

const ICON: Record<AnimTab, LucideIcon> = { 'san-xuat': Clapperboard, 'nhan-vat': Drama, phong: ImageIcon };

export default function Anim() {
  const { tab: raw } = useLocalSearchParams<{ tab?: string }>();
  const tab = animTab(useHydrated() ? raw : undefined);
  const router = useRouter();
  const q = useAnim();
  const skeleton = useSkeleton(q.isPending);
  const d = q.data;
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-4 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <PageHeader title="Làm hoạt hình 2D" subtitle="Nhân vật rối 2D phẳng nói qua lại, giọng riêng từng nhân vật, dựng và render trên máy này (HyperFrames)." />
      <View accessibilityRole="tablist" className="flex-row gap-1 border-b border-slate-200 dark:border-slate-800">
        {ANIM_TABS.map((t) => {
          const on = t.id === tab;
          const Icon = ICON[t.id];
          return (
            <Pressable key={t.id} accessibilityRole="tab" accessibilityState={{ selected: on }} onPress={() => router.setParams({ tab: t.id })} testID={`tab-${t.id}`}
              className={`-mb-px flex-row items-center gap-1.5 border-b-2 px-3 py-2 ${on ? 'border-indigo-500' : 'border-transparent'}`}>
              <Icon size={16} color={on ? '#6366f1' : '#64748b'} />
              <Text className={`text-sm ${on ? 'font-medium text-indigo-600 dark:text-indigo-300' : 'text-slate-500'}`}>{t.label}</Text>
            </Pressable>
          );
        })}
      </View>
      {d ? (tab === 'nhan-vat' ? <CharactersTab d={d} /> : tab === 'phong' ? <BackgroundsTab d={d} /> : <ProductionTab d={d} />)
        : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <SkeletonCard /> : null}
    </ScrollView>
  );
}
