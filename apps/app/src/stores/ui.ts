// UI-only state (ADR-0034 §3): theme (like localStorage 'studio-theme' of the old UI, default dark), the side menu,
// the phone menu drawer, the job drawer. Only the theme is saved on the device. `skipHydration`: nothing touches
// storage while the web pages are rendered at build time (SSG, ADR-0034 §6) — the root layout calls `rehydrate()`
// after mount.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

export type Theme = 'dark' | 'light';

interface UiState {
  theme: Theme;
  /** wide window: side menu folded away by the user */
  sidebarCollapsed: boolean;
  /** phone: menu drawer open (always closed at build time and after each navigation) */
  menuOpen: boolean;
  drawerJob: string | null;
  setTheme: (t: Theme) => void;
  toggleSidebar: () => void;
  setMenuOpen: (open: boolean) => void;
  openJob: (id: string | null) => void;
}

export const useUi = create<UiState>()(
  persist(
    (set) => ({
      theme: 'dark',
      sidebarCollapsed: false,
      menuOpen: false,
      drawerJob: null,
      setTheme: (theme) => set({ theme }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setMenuOpen: (menuOpen) => set({ menuOpen }),
      openJob: (drawerJob) => set({ drawerJob }),
    }),
    {
      name: 'studio-theme',
      storage: createJSONStorage(() => AsyncStorage),
      partialize: (s) => ({ theme: s.theme }),
      skipHydration: true,
    },
  ),
);
