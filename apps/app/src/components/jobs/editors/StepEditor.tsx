// Sửa tay một bước (JobDrawer.js startEdit / checkEdit / stopEdit): the working copy lives here while editing; "Kiểm tra"
// = PUT …/steps/<stage> with dry_run (QA + what becomes "chưa làm"); "Lưu…" checks again, says the impact, then saves.
// Mounted only while editing (key = stage), so it starts from the saved artifact each time.
import { ClipboardCheck, Save } from 'lucide-react-native';
import { useState } from 'react';
import { Text, View } from 'react-native';

import type { JobDetail, StepCheck } from '@/api/types';
import { Button } from '@/components/ui';
import {
  artifactFrom, checkForm, EDITABLE, formOf, impactLines, isDirty, savedText, strip,
  type BriefForm, type ProposalForm, type ResearchForm, type ScenePlanForm, type ScriptForm, type StepForm,
} from '@/lib/editors';
import { stageLabel } from '@/lib/format';
import { artifactOf } from '@/lib/job';
import { useSaveStep } from '@/queries/jobs';
import { confirm, toast } from '@/stores/feedback';

import { BriefFields, CaptionFields, ProposalFields, ResearchFields, ScenePlanFields, ScriptFields } from './forms';

function CheckResult({ r }: { r: StepCheck }) {
  const bad = !!r.qa && !r.qa.passed;
  const issues = r.qa?.issues ?? [];
  return (
    <View testID="se-result" className={`gap-1 rounded-lg border p-3 ${bad ? 'border-amber-500/40 bg-amber-500/5' : 'border-emerald-500/40 bg-emerald-500/5'}`}>
      {impactLines(r).map((l) => <Text key={l} className="text-xs text-slate-700 dark:text-slate-200">{l}</Text>)}
      {issues.length > 3 ? (
        <View className="gap-0.5 pt-1">
          <Text className="text-xs text-slate-500">Tất cả lỗi QA ({issues.length}):</Text>
          {issues.map((i) => <Text key={i} className="text-xs text-slate-500">• {i}</Text>)}
        </View>
      ) : null}
    </View>
  );
}

export function StepEditor({ d, stage, onClose }: { d: JobDetail; stage: string; onClose: () => void }) {
  const saved = artifactOf(d, stage);
  const base = strip(stage, saved);
  const [form, setForm] = useState<StepForm>(() => formOf(stage, base));
  const [result, setResult] = useState<StepCheck | null>(null);
  const [error, setError] = useState('');
  const save = useSaveStep(d.card.id);
  const set = (f: StepForm) => { setForm(f); setResult(null); setError(''); };

  const check = async (): Promise<StepCheck | null> => {
    const bad = checkForm(stage, form);
    if (bad) { setError(bad); return null; }
    try {
      const r = await save.mutateAsync({ stage, data: artifactFrom(stage, form, base), dryRun: true });
      setResult(r);
      setError('');
      return r;
    } catch (e) {
      setError((e as Error).message);
      return null;
    }
  };

  const submit = async () => {
    const r = await check();
    if (!r) return;
    if (!(await confirm({ title: `Lưu ${stageLabel(stage)}?`, confirmLabel: 'Lưu', text: impactLines(r).join('\n') || 'Lưu thay đổi.' }))) return;
    try {
      const out = await save.mutateAsync({ stage, data: artifactFrom(stage, form, base) });
      toast(savedText(stage, out), { type: 'success', ms: 7000 });
      onClose();
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 9000 });
    }
  };

  const cancel = async () => {
    if (isDirty(stage, form, saved)
      && !(await confirm({ title: 'Bỏ các thay đổi?', text: 'Những gì bạn sửa chưa được lưu.', confirmLabel: 'Bỏ thay đổi', danger: true }))) return;
    onClose();
  };

  return (
    <View testID="step-editor" className="gap-3 rounded-lg border border-indigo-500/40 bg-indigo-500/5 p-3">
      <Text className="text-sm font-semibold text-slate-900 dark:text-slate-100">Sửa tay · {stageLabel(stage)}</Text>
      {stage === 'script' ? <ScriptFields d={d} form={form as ScriptForm} set={set} />
        : stage === 'scene_plan' ? <ScenePlanFields d={d} form={form as ScenePlanForm} set={set} />
        : stage === 'intake' ? <BriefFields form={form as BriefForm} set={set} />
        : stage === 'research' ? <ResearchFields d={d} form={form as ResearchForm} set={set} />
        : stage === 'proposal' ? <ProposalFields form={form as ProposalForm} set={set} />
        : <CaptionFields form={form as string} set={set} />}
      <View className="flex-row flex-wrap items-center gap-2 border-t border-slate-200 pt-3 dark:border-slate-800">
        <Button icon={ClipboardCheck} label={stage === 'script' ? 'Kiểm tra (QA + ảnh hưởng)' : 'Kiểm tra (ảnh hưởng)'} busy={save.isPending}
          onPress={() => void check()} testID="se-check" />
        <Button kind="primary" icon={Save} label={EDITABLE[stage] ?? 'Lưu…'} busy={save.isPending} onPress={() => void submit()} testID="se-save" />
        <Button label="Huỷ sửa" onPress={() => void cancel()} testID="se-cancel" />
      </View>
      {error ? <Text testID="se-error" className="text-xs text-red-500">{error}</Text> : null}
      {result ? <CheckResult r={result} /> : null}
    </View>
  );
}
