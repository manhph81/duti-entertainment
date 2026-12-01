// Web: the episode's page (build/anim/index.html?preview=1, same origin, its CSP lets only its own scripts run) in an
// iframe scaled into its box, with play / pause / scrub through the page's window.__preview (studio/puppet.py), and
// "xem từ câu này" (seekRef) — Episode.js mountEpisode.
import { Pause, Play } from 'lucide-react-native';
import { useEffect, useRef, useState, type MutableRefObject } from 'react';
import { Text, View } from 'react-native';

import { animPageUrl } from '@/api/files';
import type { AnimEpisode, AnimLine } from '@/api/types';
import { Button } from '@/components/ui';
import { clock } from '@/lib/anim';

interface Preview { play: () => void; pause: () => void; seek: (t: number) => void; time: () => number; duration: () => number; playing: () => boolean }

export const canPreview = true;

export function EpisodeStage({ ep, seekRef }: { ep: AnimEpisode; seekRef: MutableRefObject<((ln: AnimLine) => void) | null> }) {
  const box = useRef<HTMLDivElement | null>(null);
  const frame = useRef<HTMLIFrameElement | null>(null);
  const [scale, setScale] = useState(0);
  const [t, setT] = useState({ now: 0, len: 0, playing: false });
  const wide = ep.width > ep.height;
  const api = (): Preview | null => (frame.current?.contentWindow as (Window & { __preview?: Preview }) | null)?.__preview ?? null;

  useEffect(() => {                                            // the 1080×1920 page scaled into its box, on every resize
    const el = box.current;
    if (!el) return undefined;
    const fit = () => setScale(el.clientWidth / ep.width);
    fit();
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(fit) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, [ep.width]);

  useEffect(() => {                                            // slider + time follow the page while it plays
    let raf = 0;
    const tick = () => {
      const p = api();
      if (p) {
        const now = p.time();
        const len = p.duration();
        const playing = p.playing();
        setT((o) => (o.now === now && o.len === len && o.playing === playing ? o : { now, len, playing }));
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);

  useEffect(() => {
    seekRef.current = (ln) => {
      const p = api();
      const a = frame.current?.contentDocument?.getElementById(`s${ln.scene}a${ln.line}`);
      if (p && a) { p.seek(Number(a.dataset.start)); p.play(); }
    };
    return () => { seekRef.current = null; };
  }, [seekRef]);

  return (
    <View className="gap-2">
      <div ref={box} data-testid="anim-stage" style={{ position: 'relative', width: '100%', maxWidth: wide ? undefined : '22rem', aspectRatio: wide ? '16 / 9' : '9 / 16', borderRadius: 12, overflow: 'hidden', background: '#000' }}>
        <iframe ref={frame} src={animPageUrl(ep.job, ep.page_v)} title={`Xem trước tập ${ep.job}`}
          style={{ position: 'absolute', top: 0, left: 0, border: 0, transformOrigin: '0 0', width: ep.width, height: ep.height, transform: `scale(${scale})` }} />
      </div>
      <View className="flex-row items-center gap-2">
        <Button kind="primary" icon={t.playing ? Pause : Play} label="" hint={t.playing ? 'Tạm dừng' : 'Phát'} testID="anim-play"
          onPress={() => { const p = api(); if (p) { if (p.playing()) p.pause(); else p.play(); } }} />
        <input type="range" min={0} max={t.len || 100} step={0.05} value={t.now} aria-label="Tua" style={{ flex: 1 }}
          onChange={(e) => { const p = api(); if (p) { p.pause(); p.seek(Number(e.currentTarget.value)); } }} />
        <Text className="w-20 text-right text-xs text-slate-500" style={{ fontVariant: ['tabular-nums'] }}>{clock(t.now)} / {clock(t.len)}</Text>
      </View>
      <Text className="text-[11px] text-slate-500">Bản xem nhanh trong trình duyệt (chưa có nhạc nền). Video thật: Dựng + render.</Text>
    </View>
  );
}
