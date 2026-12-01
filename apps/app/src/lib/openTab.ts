// iOS / Android: the system browser opens the URL (logins of the publish accounts).
import { Linking } from 'react-native';

export interface PendingTab {
  go: (url: string) => void;
  close: () => void;
}

export function openPendingTab(): PendingTab {
  return { go: (url) => void Linking.openURL(url), close: () => {} };
}
