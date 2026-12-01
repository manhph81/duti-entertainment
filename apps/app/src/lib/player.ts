// One sound at a time (Nghe thử of a puppet's voice): play / pause / go on / stop. iOS / Android: expo-audio with the
// device token as a header (PLAN U4). Web: player.web.ts (HTMLAudioElement).
import { createAudioPlayer, type AudioPlayer } from 'expo-audio';

import { authHeaders } from '@/lib/authHeaders';

export interface Player {
  play: (url: string, onEnd: () => void) => Promise<void>;
  pause: () => void;
  resume: () => Promise<void>;
  stop: () => void;
}

export const canPlay = () => true;

export function createPlayer(): Player {
  let p: AudioPlayer | null = null;
  const stop = () => {
    p?.remove();
    p = null;
  };
  return {
    play: async (url, onEnd) => {
      stop();
      const el = createAudioPlayer({ uri: url, headers: await authHeaders() });
      p = el;
      el.addListener('playbackStatusUpdate', (s) => {
        if (s.didJustFinish && p === el) {
          stop();
          onEnd();
        }
      });
      el.play();
    },
    pause: () => p?.pause(),
    resume: async () => { p?.play(); },
    stop,
  };
}
