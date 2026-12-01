import { useIsFetching } from '@tanstack/react-query';
import { usePathname } from 'expo-router';
import { Menu, Moon, Sun } from 'lucide-react-native';
import { Dimensions, Pressable, Text, View } from 'react-native';

import { useCapabilities } from '@/queries/system';
import { useUi } from '@/stores/ui';

import { findNav, menuButtonAction } from './nav';

/**
 * Title + breadcrumbs, profile, theme. A background refetch shows only the thin bar at the bottom (never a
 * skeleton, ADR-0034 §5).
 */
export function Topbar() {
  const path = usePathname();
  const nav = findNav(path);
  const fetching = useIsFetching() > 0;
  const theme = useUi((s) => s.theme);
  const setTheme = useUi((s) => s.setTheme);
  const toggleSidebar = useUi((s) => s.toggleSidebar);
  const setMenuOpen = useUi((s) => s.setMenuOpen);
  const { data: caps } = useCapabilities();
  // width read at press time (no width in the render: the static web page is the same for every screen)
  const onMenu = () =>
    menuButtonAction(Dimensions.get('window').width) === 'collapse' ? toggleSidebar() : setMenuOpen(true);

  return (
    <View className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950">
      <View className="h-14 flex-row items-center gap-3 px-3 md:px-4">
        <Pressable accessibilityRole="button" accessibilityLabel="Ẩn / hiện menu" onPress={onMenu}
          hitSlop={8} className="p-1">
          <Menu size={20} color="#64748b" />
        </Pressable>
        <View className="min-w-0 flex-1">
          {nav ? <Text className="text-xs text-slate-400">{nav.group}</Text> : null}
          <Text numberOfLines={1} className="text-base font-semibold text-slate-800 dark:text-slate-100" accessibilityRole="header">
            {nav?.label ?? 'Duti Studio'}
          </Text>
        </View>
        {caps ? (
          <Text className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            {caps.profile}
          </Text>
        ) : null}
        <Pressable accessibilityRole="button" accessibilityLabel="Đổi giao diện sáng / tối"
          onPress={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? <Sun size={20} color="#94a3b8" /> : <Moon size={20} color="#64748b" />}
        </Pressable>
      </View>
      <View testID="fetching-bar" className={`h-0.5 ${fetching ? 'bg-brand-500' : 'bg-transparent'}`} />
    </View>
  );
}
