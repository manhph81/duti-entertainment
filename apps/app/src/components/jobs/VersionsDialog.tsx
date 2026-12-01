// Lịch sử một bước (JobDrawer.js stepHistory + VersionList + DiffView): versions newest first, "So sánh" a version's
// .json / .md with the current file line by line, "Khôi phục" after saying which steps become "chưa làm".
import { GitCompare, RotateCcw } from 'lucide-react-native';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import type { StepVersion } from '@/api/types';
import { Button, Dialog } from '@/components/ui';
import { compact, compareFile, lineDiff, pretty, type DiffOp } from '@/lib/diff';
import { restoreText } from '@/lib/editors';
import { stageLabel } from '@/lib/format';
import { useFileText, useRestoreVersion, useStepImpact, useStepVersions } from '@/queries/jobs';
import { confirm, toast } from '@/stores/feedback';

const TONE: Record<DiffOp['t'], string> = {
  '-': 'bg-red-500/10 text-red-700 dark:text-red-300', '+': 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
  '=': 'text-slate-500', '…': 'text-slate-400',
};

export function DiffView({ ops }: { ops: DiffOp[] }) {
  if (!ops.some((o) => o.t === '-' || o.t === '+')) return <Text className="text-sm text-slate-500">Giống hệt bản hiện tại.</Text>;
  return (
    <View className="gap-2">
      <ScrollView className="max-h-[60vh] rounded-lg border border-slate-200 dark:border-slate-800">
        {ops.map((o, i) => (
          <Text key={i} selectable className={`px-2 font-mono text-[11px] leading-relaxed ${TONE[o.t]}`}>
            {o.t === '…' ? '  …' : `${o.t === '=' ? ' ' : o.t} ${o.line}`}
          </Text>
        ))}
      </ScrollView>
      <Text className="text-[11px] text-slate-500"><Text className="text-red-600">−</Text> phiên bản cũ · <Text className="text-emerald-600">+</Text> bản hiện tại</Text>
    </View>
  );
}

function Compare({ id, stage, v, onBack }: { id: string; stage: string; v: StepVersion; onBack: () => void }) {
  const rel = compareFile(v.files)!;
  const old = useFileText(id, `versions/${stage}/${v.id}/${rel}`, true);
  const now = useFileText(id, rel, true);
  return (
    <View className="gap-3" testID="version-diff">
      <View className="flex-row items-center gap-2">
        <Button small label="← Danh sách" onPress={onBack} />
        <Text className="font-mono text-xs text-slate-500">{v.id} · {rel}</Text>
      </View>
      {old.isPending || now.isPending ? <Text className="text-sm text-slate-500">Đang tải…</Text>
        : <DiffView ops={compact(lineDiff(pretty(rel, old.data ?? ''), pretty(rel, now.data ?? '')))} />}
    </View>
  );
}

export function VersionsDialog({ id, stage, onClose }: { id: string; stage: string; onClose: () => void }) {
  const list = useStepVersions(id, stage, true);
  const impact = useStepImpact(id, stage);
  const restore = useRestoreVersion(id, stage);
  const [view, setView] = useState<StepVersion | null>(null);

  const doRestore = async (vid: string) => {
    const imp = await impact.mutateAsync().catch(() => null);         // confirm without details when it cannot be read
    if (!(await confirm({ title: `Khôi phục ${stageLabel(stage)}?`, confirmLabel: 'Khôi phục', text: restoreText(vid, imp) }))) return;
    try {
      await restore.mutateAsync(vid);
      toast(`Đã khôi phục ${stageLabel(stage)}.`, { type: 'success' });
      onClose();
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    }
  };

  return (
    <Dialog open onClose={onClose} title={`Lịch sử · ${stageLabel(stage)} · #${id}`} size={view ? 'xl' : 'lg'} testID="versions"
      actions={<Button label="Đóng" onPress={onClose} />}>
      {view ? <Compare id={id} stage={stage} v={view} onBack={() => setView(null)} />
        : list.isPending ? <Text className="text-sm text-slate-500">Đang tải…</Text>
        : list.isError ? <Text className="text-sm text-red-500">{list.error.message}</Text>
        : !list.data?.length ? <Text className="text-sm text-slate-500">Chưa có phiên bản cũ nào.</Text>
        : list.data.map((v) => (
          <View key={v.id} testID={`version-${v.id}`} className="flex-row flex-wrap items-center gap-3 border-b border-slate-100 py-2.5 dark:border-slate-800">
            <View className="min-w-0 flex-1">
              <Text className="text-sm text-slate-800 dark:text-slate-200">{v.note || 'phiên bản'} <Text className="text-xs text-slate-500">· {v.by || '—'}</Text></Text>
              <Text className="text-[11px] text-slate-500">{new Date(v.at).toLocaleString('vi-VN')} · {(v.files ?? []).join(', ')}</Text>
            </View>
            {compareFile(v.files) ? <Button small icon={GitCompare} label="So sánh" onPress={() => setView(v)} /> : null}
            <Button small icon={RotateCcw} label="Khôi phục" busy={restore.isPending || impact.isPending} onPress={() => void doRestore(v.id)} testID={`restore-${v.id}`} />
          </View>
        ))}
    </Dialog>
  );
}
