// iOS / Android: the game in a WebView (react-native-webview). The page is the studio's own /ui/duti_pain.html
// (sent with CSP sandbox, services/bff/api.py game_page); the WebView gets in with a single-use ticket → studio_device
// cookie (ADR-0045) and never leaves the studio's origin.
import { RotateCcw } from 'lucide-react-native';
import { ActivityIndicator, Text, View } from 'react-native';
import { WebView } from 'react-native-webview';

import { GAME_PAGE } from '@/api/game';
import { Button } from '@/components/ui';
import { onGateway, originOf, staysOnStudio } from '@/lib/webview';
import { useWebSession } from '@/queries/devices';
import { useSession } from '@/stores/session';

export function GameFrame() {
  const gateway = useSession((s) => s.gatewayUrl);
  const s = useWebSession(GAME_PAGE);
  if (!gateway) return <Text className="text-sm text-slate-500" testID="game-frame">Chưa ghép điện thoại với studio.</Text>;
  if (s.error) {
    return (
      <View testID="game-frame" className="items-start gap-2">
        <Text className="text-sm text-red-500">{s.error.message}</Text>
        <Button small icon={RotateCcw} label="Thử lại" onPress={() => void s.refetch()} />
      </View>
    );
  }
  if (!s.data) return <ActivityIndicator testID="game-frame" />;
  return (
    <WebView testID="game-frame" source={{ uri: onGateway(gateway, s.data.url) }} originWhitelist={[originOf(gateway)]}
      onShouldStartLoadWithRequest={(r) => staysOnStudio(gateway, r.url)}
      allowsInlineMediaPlayback mediaPlaybackRequiresUserAction={false} setSupportMultipleWindows={false}
      style={{ flex: 1, minHeight: 480, borderRadius: 12 }} />
  );
}
