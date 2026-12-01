// Karaoke settings of this device (ADR-0034 §3: app state, saved): the monitor mix (sliders, headphones / speakers,
// speaker delay) and the singer's name — as localStorage studio_karaoke_mix3 / studio_karaoke_singer of the old UI.
// skipHydration (SSG): the sing page calls rehydrate() after mount.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import { cleanMix, MIX_DEFAULT, type Mix } from '@/lib/karaoke';

interface KaraokeState {
  mix: Mix;
  singer: string;
  setMix: (m: Partial<Mix>) => void;
  setSinger: (s: string) => void;
}

export const useKaraoke = create<KaraokeState>()(
  persist(
    (set) => ({
      mix: MIX_DEFAULT,
      singer: '',
      setMix: (m) => set((s) => ({ mix: cleanMix({ ...s.mix, ...m }) })),
      setSinger: (singer) => set({ singer: singer.slice(0, 40) }),
    }),
    {
      name: 'studio_karaoke',
      storage: createJSONStorage(() => AsyncStorage),
      partialize: (s) => ({ mix: s.mix, singer: s.singer }),
      merge: (saved, cur) => {
        const p = (saved ?? {}) as Partial<KaraokeState>;
        return { ...cur, mix: cleanMix(p.mix ?? {}), singer: String(p.singer ?? '').slice(0, 40) };
      },
      skipHydration: true,
    },
  ),
);
