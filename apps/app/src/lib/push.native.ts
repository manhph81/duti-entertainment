// iOS / Android push (PLAN U4) through expo-notifications: the Expo push token goes to the paired studio, which sends
// through services/notify (Expo push service). Needs the EAS project id (app.json extra.eas.projectId, `eas init`).
import Constants from 'expo-constants';
import * as Notifications from 'expo-notifications';
import { AndroidImportance } from 'expo-notifications';
import { Platform } from 'react-native';

export async function registerPush(): Promise<string | null> {
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('default', { name: 'Duti', importance: AndroidImportance.DEFAULT });
  }
  let granted = (await Notifications.getPermissionsAsync()).granted;
  if (!granted) granted = (await Notifications.requestPermissionsAsync()).granted;
  if (!granted) return null;
  const projectId = (Constants.expoConfig?.extra as { eas?: { projectId?: string } } | undefined)?.eas?.projectId;
  if (!projectId) return null;                                // not built with EAS yet: no push token
  return (await Notifications.getExpoPushTokenAsync({ projectId })).data;
}

/** a tap on a notification opens its job (data.url, an app path) */
export function onPushOpen(go: (url: string) => void): () => void {
  const sub = Notifications.addNotificationResponseReceivedListener((r) => {
    const url = r.notification.request.content.data?.url;
    if (typeof url === 'string' && url.startsWith('/')) go(url);
  });
  return () => sub.remove();
}
