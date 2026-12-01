// iOS / Android: the sing panel records with expo-audio itself (components/beat/SingPanel.tsx, PLAN U4); the Web Audio
// mic below (monitor, measure) is web only.
import type { Mix } from './karaoke';

export { extOf } from './beat';

export const canRecord = (): boolean => true;

export interface MicEvents {
  level: (pct: number) => void;
  text: (s: string) => void;
  howl: () => void;
}

export interface Recording {
  mime: string;
  stop: (send: boolean) => Promise<File | null>;
}

export interface Mic {
  out: Mix['out'];
  latency: () => number;
  apply: (mix: Mix) => void;
  measure: () => Promise<number | null>;
  record: () => Recording;
  close: () => void;
}

export function openMic(_mix: Mix, _on: MicEvents): Promise<Mic> {
  return Promise.reject(new Error('Nghe giọng mình / đo độ trễ loa chỉ có trên bản web.'));
}
