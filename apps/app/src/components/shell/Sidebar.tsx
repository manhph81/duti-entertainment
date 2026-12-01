import { Link, usePathname } from 'expo-router';
import { ScrollView, Text, View } from 'react-native';

import { useJobCounts } from '@/queries/jobs';

import { NAV } from './nav';

/** Menu (same as the old Sidebar). The count next to "Video của tôi" comes from the 15 s poll; none at build time. */
export function Sidebar() {
  const path = usePathname();
  const { data: counts } = useJobCounts();
  // The fixed width sits on a plain View: a ScrollView grows (flex-grow 1 on the web) and would split the row
  // with the content. The parent (a column: side slot or drawer) gives the height; flex-1 fills it to the bottom.
  return (
    <View testID="sidebar"
      className="w-64 flex-1 border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950">
      <ScrollView className="flex-1" contentContainerClassName="gap-4 p-3" accessibilityRole="menu">
        <Text className="px-2 py-1 text-lg font-bold text-brand-600">Duti Studio</Text>
        {NAV.map((g) => (
          <View key={g.group} className="gap-0.5">
            <Text className="px-2 pb-1 text-xs font-semibold uppercase text-slate-400">{g.group}</Text>
            {g.items.map((item) => {
              const active = path === item.path || path.startsWith(`${item.path}/`);
              const Icon = item.icon;
              return (
                <Link key={item.id} href={item.path as never} accessibilityRole="menuitem"
                  accessibilityState={{ selected: active }}
                  className={`flex-row items-center gap-2 rounded-lg px-2 py-2 ${active ? 'bg-brand-50 dark:bg-brand-900' : ''}`}>
                  <View className="flex-row items-center gap-2">
                    <Icon size={18} color={active ? '#4f46e5' : '#64748b'} />
                    <Text className={`flex-1 text-sm ${active ? 'font-semibold text-brand-700 dark:text-white' : 'text-slate-700 dark:text-slate-300'}`}>
                      {item.label}
                    </Text>
                    {item.id === 'videos' && counts ? (
                      <Text className="text-xs text-slate-400">{counts.all}</Text>
                    ) : item.badge ? (
                      <Text className="rounded bg-brand-500 px-1 text-[10px] font-bold text-white">{item.badge}</Text>
                    ) : null}
                  </View>
                </Link>
              );
            })}
          </View>
        ))}
      </ScrollView>
    </View>
  );
}
