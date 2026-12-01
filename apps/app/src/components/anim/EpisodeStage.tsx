// iOS / Android: the episode's page (build/anim/index.html?preview=1) in a WebView (ADR-0045 ticket → cookie), laid out
// at its own width and scaled into a 9:16 / 16:9 box; play / pause / scrub / "xem từ câu này" drive window.__preview
// (services/media/puppet.py) like EpisodeStage.web.tsx does through the iframe.
import { Pause, Play, RotateCcw } from 'lucide-react-native';
import { useEffect, useRef, useState, type MutableRefObject } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';
import { WebView } from 'react-native-webview';

import type { AnimEpisode, AnimLine } from '@/api/types';
import { Button, Range } from '@/components/ui';
import { clock } from '@/lib/anim';
import { animPagePath, onGateway, originOf, parseState, seekLineScript, seekScript, staysOnStudio, stateScript, toggleScript,
  viewportScript, type PreviewState } from '@/lib/webview';
import { useWebSession } from '@/queries/devices';
import { useSession } from '@/stores/session';

export const canPreview = true;

export function EpisodeStage({ ep, seekRef }: { ep: AnimEpisode; seekRef: MutableRefObject<((ln: AnimLine) => void) | null> }) {
  const gateway = useSession((s) => s.gatewayUrl);
  const s = useWebSession(animPagePath(ep.job, ep.page_v));
  const web = useRef<WebView<object>>(null);   // WebView<undefined> types its props as never (index.d.ts)
  const [t, setT] = useState<PreviewState>({ now: 0, len: 0, playing: false });
  const wide = ep.width > ep.height;
  const run = (js: string) => web.current?.injectJavaScript(js);

  useEffect(() => {
    seekRef.current = (ln) => run(seekLineScript(ln.scene, ln.line));
    return () => { seekRef.current = null; };
  }, [seekRef]);

  if (!gateway) return <Text className="text-sm text-slate-500" testID="anim-stage">Chưa ghép điện thoại với studio.</Text>;
  if (s.error) {
    return (
      <View testID="anim-stage" className="items-start gap-2">
        <Text className="text-sm text-red-500">{s.error.message}</Text>
        <Button small icon={RotateCcw} label="Thử lại" onPress={() => void s.refetch()} />
      </View>
    );
  }
  return (
    <View className="gap-2">
      <View testID="anim-stage" style={{ width: '100%', maxWidth: wide ? undefined : 352, aspectRatio: wide ? 16 / 9 : 9 / 16, borderRadius: 12, overflow: 'hidden', backgroundColor: '#000' }}>
        {s.data ? (
          <WebView ref={web} source={{ uri: onGateway(gateway, s.data.url) }} originWhitelist={[originOf(gateway)]}
            onShouldStartLoadWithRequest={(r) => staysOnStudio(gateway, r.url)}
            injectedJavaScriptBeforeContentLoaded={viewportScript(ep.width)} injectedJavaScript={stateScript}
            onMessage={(e) => { const x = parseState(e.nativeEvent.data); if (x) setT(x); }}
            allowsInlineMediaPlayback mediaPlaybackRequiresUserAction={false} scrollEnabled={false}
            setSupportMultipleWindows={false} style={{ flex: 1, backgroundColor: '#000' }} />
        ) : <ActivityIndicator style={{ flex: 1 }} />}
      </View>
      <View className="flex-row items-center gap-2">
        <Button kind="primary" icon={t.playing ? Pause : Play} label="" hint={t.playing ? 'Tạm dừng' : 'Phát'} testID="anim-play"
          onPress={() => run(toggleScript)} />
        <Range label="Tua" value={t.now} min={0} max={t.len || 100} step={0.5} onChange={(v) => run(seekScript(v))} />
        <Text className="w-20 text-right text-xs text-slate-500" style={{ fontVariant: ['tabular-nums'] }}>{clock(t.now)} / {clock(t.len)}</Text>
      </View>
      <Text className="text-[11px] text-slate-500">Bản xem nhanh (chưa có nhạc nền). Video thật: Dựng + render.</Text>
    </View>
  );
}
