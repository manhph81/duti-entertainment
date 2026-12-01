// Copy text (caption, agent prompt, command). Web: the browser clipboard; it may refuse (no HTTPS, no permission).
import { toast } from '@/stores/feedback';

export async function copyText(text: string, okMsg: string): Promise<void> {
  try {
    await globalThis.navigator.clipboard.writeText(text);
    toast(okMsg, { type: 'success' });
  } catch {
    toast('Trình duyệt chặn clipboard — hãy chọn và sao chép bằng tay.', { type: 'warn' });
  }
}
