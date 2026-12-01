// Root layout: providers + the shell (Sidebar, Topbar, gateway banner). Rendered at build time for the web with the
// skeleton of each screen (ADR-0034 §6); everything that needs the browser / device runs in the effect below.
import '../global.css';

import { QueryClientProvider } from '@tanstack/react-query';
import { Slot, usePathname } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { colorScheme } from 'nativewind';
import { useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';

import { FeedbackHost } from '@/components/feedback/FeedbackHost';
import { TaskLogHost } from '@/components/jobs/TaskLogHost';
import { GatewayBanner } from '@/components/shell/GatewayBanner';
import { PairingBoot } from '@/components/shell/PairingBoot';
import { Sidebar } from '@/components/shell/Sidebar';
import { Topbar } from '@/components/shell/Topbar';
import { markHydrated } from '@/components/skeleton';
import { makeQueryClient } from '@/queries/client';
import { setupQueryManagers } from '@/queries/setup';
import { useUi } from '@/stores/ui';

void SplashScreen.preventAutoHideAsync().catch(() => {});   // native: keep the splash until the shell is ready

export default function RootLayout() {
  const [queryClient] = useState(() => makeQueryClient());
  const theme = useUi((s) => s.theme);
  const sidebarCollapsed = useUi((s) => s.sidebarCollapsed);
  const menuOpen = useUi((s) => s.menuOpen);
  const setMenuOpen = useUi((s) => s.setMenuOpen);
  const path = usePathname();

  useEffect(() => {
    markHydrated();
    void useUi.persist.rehydrate();
    const stop = setupQueryManagers();
    void SplashScreen.hideAsync().catch(() => {});
    return stop;
  }, []);

  useEffect(() => {
    colorScheme.set(theme);
  }, [theme]);

  // the drawer closes after each navigation
  useEffect(() => {
    setMenuOpen(false);
  }, [path, setMenuOpen]);

  // Which menu shows is decided by CSS breakpoints (`md`, WIDE_MIN), not by JS: the static web page is the same for
  // every width and the browser picks. Wide: the side menu beside the content (the user may fold it). Phone: no
  // side menu; the button opens the drawer over the content.
  return (
    <QueryClientProvider client={queryClient}>
      <View className="flex-1 flex-row bg-slate-50 dark:bg-slate-900">
        <View className={sidebarCollapsed ? 'hidden' : 'hidden shrink-0 md:flex'}>
          <Sidebar />
        </View>
        <View className="min-w-0 flex-1">
          <Topbar />
          <GatewayBanner />
          <PairingBoot />
          <View className="flex-1">
            <Slot />
          </View>
        </View>
        {menuOpen ? (
          <View testID="menu-drawer" className="absolute inset-0 z-50 flex-row md:hidden">
            <View className="max-w-[85%]">
              <Sidebar />
            </View>
            <Pressable accessibilityRole="button" accessibilityLabel="Đóng menu" onPress={() => setMenuOpen(false)}
              className="flex-1 bg-black/50" />
          </View>
        ) : null}
        <FeedbackHost />
        <TaskLogHost />
      </View>
    </QueryClientProvider>
  );
}
