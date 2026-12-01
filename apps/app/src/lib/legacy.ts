// Parts of a screen not moved yet (PLAN Track UI) open the same page of the old UI, served at /ui-legacy/ while both
// exist (ADR-0010 §4). Web only; a phone says to use the studio's web page.
import { Platform } from 'react-native';

import { toast } from '@/stores/feedback';

export function openLegacy(path: string, what = 'Phần này'): void {
  if (Platform.OS === 'web') {
    globalThis.open?.(`/ui-legacy/#${path}`, '_blank', 'noopener');
    return;
  }
  toast(`${what} chưa có trên app điện thoại — dùng bản web ở máy studio.`, { type: 'info' });
}
