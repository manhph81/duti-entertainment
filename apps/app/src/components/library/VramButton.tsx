// "Giải phóng VRAM" = ollama stop for every loaded model (VramButton.js): next to anything that needs the GPU (pictures,
// TTS, LoRA). Hidden where this profile has no Ollama (capability ai.local, ADR-0011 layer 4).
import { MemoryStick } from 'lucide-react-native';

import type { VramResponse } from '@/api/types';
import { Button } from '@/components/ui';
import { useFreeVram } from '@/queries/library';
import { useCapability } from '@/queries/system';
import { toast } from '@/stores/feedback';

/** toast text for the API answer (vramMessage of VramButton.js) */
export function vramMessage(r: VramResponse): string {
  const gpu = r.gpu ? ` · GPU ${r.gpu.mem_used_mb}/${r.gpu.mem_total_mb} MB` : '';
  if (r.freed?.length) return `Đã dỡ ${r.freed.join(', ')} khỏi VRAM${gpu}${r.note ? ` (${r.note})` : ''}`;
  return `${r.note || 'Không có gì để giải phóng'}${gpu}`;
}

export function VramButton({ small = true }: { small?: boolean }) {
  const on = useCapability('ai.local');
  const free = useFreeVram();
  if (on === false) return null;
  return (
    <Button small={small} icon={MemoryStick} label="Giải phóng VRAM" busy={free.isPending} testID="free-vram"
      hint="Dỡ model Ollama khỏi GPU (= ollama stop) trước khi tạo ảnh / đọc giọng / train"
      onPress={() => free.mutate(undefined, {
        onSuccess: (r) => toast(vramMessage(r), { type: 'success' }),
        onError: (e) => toast(e.message, { type: 'error' }),
      })} />
  );
}
