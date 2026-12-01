// Lồng tiếng truyện (ADR-0059, docs/STORY-DUB-PLAN.md D6; app only, not in the old ui/): a written story read word for word
// by an AI voice over a YouTube video whose voice was taken out (Tách beat), with karaoke subtitles — one job of pipeline
// story-dub each time, approved and posted on the usual job page.
//   /dub?tab=tao            the form (components/dub/DubForm) · /dub?beat=<id> opens it with that Tách beat song
//   /dub?tab=danh-sach      the story-dub jobs                (components/dub/DubList)
import { useLocalSearchParams, useRouter } from 'expo-router';
import { List, PenLine, type LucideIcon } from 'lucide-react-native';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { DubForm } from '@/components/dub/DubForm';
import { DubList } from '@/components/dub/DubList';
import { PageHeader } from '@/components/ui';
import { DUB_TABS, dubTab, type DubTab } from '@/lib/dub';
import { useHydrated } from '@/lib/hydrated';

const ICON: Record<DubTab, LucideIcon> = { tao: PenLine, 'danh-sach': List };

export default function Dub() {
  const { tab: raw, beat } = useLocalSearchParams<{ tab?: string; beat?: string }>();
  const hydrated = useHydrated();
  const tab = dubTab(hydrated ? raw : undefined);
  const router = useRouter();
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-4 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <PageHeader title="Lồng tiếng truyện"
        subtitle="Truyện viết sẵn + video YouTube (hoặc bài ở Tách beat): studio bỏ lời gốc, giọng AI đọc nguyên văn truyện, lặp / cắt video, phụ đề karaoke — duyệt và đăng ở trang video." />
      <View accessibilityRole="tablist" className="flex-row gap-1 border-b border-slate-200 dark:border-slate-800">
        {DUB_TABS.map((t) => {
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
      {tab === 'danh-sach' ? <DubList /> : <DubForm beat={hydrated && typeof beat === 'string' ? beat : undefined} />}
    </ScrollView>
  );
}
