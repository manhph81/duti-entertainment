// One sound at a time (Nghe thử of a puppet's voice): play / pause / go on / stop. Web: an HTMLAudioElement.
export interface Player {
  play: (url: string, onEnd: () => void) => Promise<void>;
  pause: () => void;
  resume: () => Promise<void>;
  stop: () => void;
}

export const canPlay = () => typeof Audio === 'function';

export function createPlayer(): Player {
  let a: HTMLAudioElement | null = null;
  return {
    play: async (url, onEnd) => {
      a?.pause();
      const el = new Audio(url);
      a = el;
      el.onended = () => { if (a === el) { a = null; onEnd(); } };
      await el.play();
    },
    pause: () => a?.pause(),
    resume: async () => { await a?.play(); },
    stop: () => { a?.pause(); a = null; },
  };
}
