// Copy text on phones: no clipboard module in the app yet (expo-clipboard = a new dependency, later) — the texts are
// selectable, so say how.
import { toast } from '@/stores/feedback';

export async function copyText(_text: string, _okMsg: string): Promise<void> {
  toast('Giữ ngón tay trên đoạn chữ để chọn rồi sao chép.', { type: 'info' });
}
