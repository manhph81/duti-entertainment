// Tự đăng của một job (ADR-0036): what happens next, "Duyệt & đăng" once the video is done (the person watched it), and
// "Tắt tự đăng". Nothing shows for a job without it.
import { Power, Send } from 'lucide-react-native';
import { Text, View } from 'react-native';

import { Button } from '@/components/ui';
import { autoPublishLine } from '@/lib/publishAuto';
import { usePublishAuto, usePublishAutoAct } from '@/queries/jobs';
import { confirm, toast } from '@/stores/feedback';

const TONE = {
  info: 'border-emerald-500/30 bg-emerald-500/5',
  ok: 'border-emerald-500/40 bg-emerald-500/10',
  warn: 'border-amber-500/40 bg-amber-500/10',
};

export function AutoPublishCard({ job }: { job: string }) {
  const q = usePublishAuto(job);
  const act = usePublishAutoAct(job);
  const line = autoPublishLine(q.data);
  if (!line) return null;
  const approve = async () => {
    if (!(await confirm({ title: 'Duyệt & đăng?', confirmLabel: 'Duyệt & đăng',
      text: 'Bạn đã xem video. Studio kiểm tra lần cuối rồi đăng theo thiết lập lúc tạo (nền tảng, quyền xem, giờ hẹn), caption số 1.' }))) return;
    act.mutate('approve', {
      onSuccess: () => toast('Đã duyệt — studio đăng trong ≤ 30 giây, báo LINE khi xong.', { type: 'success', ms: 6000 }),
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  const stop = async () => {
    if (!(await confirm({ title: 'Tắt tự đăng?', confirmLabel: 'Tắt', text: 'Video không tự đăng nữa; vẫn đăng tay được bằng nút Đăng bài.' }))) return;
    act.mutate('stop', { onError: (e) => toast(e.message, { type: 'error' }) });
  };
  const started = q.data?.state === 'started';
  return (
    <View className={`gap-2 rounded-xl border p-3 ${TONE[line.tone]}`} testID="auto-publish-card">
      <Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">📤 Tự đăng</Text>
      <Text className="text-sm text-slate-700 dark:text-slate-300" testID="auto-publish-line">{line.text}</Text>
      {started ? null : (
        <View className="flex-row flex-wrap gap-2">
          {line.approve ? <Button kind="primary" icon={Send} label="Duyệt & đăng" busy={act.isPending} onPress={() => void approve()} testID="auto-publish-approve" /> : null}
          <Button small icon={Power} label="Tắt tự đăng" disabled={act.isPending} onPress={() => void stop()} testID="auto-publish-stop" />
        </View>
      )}
    </View>
  );
}
