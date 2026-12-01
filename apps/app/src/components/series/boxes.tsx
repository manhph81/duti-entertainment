// Boxes of the series page (SeriesParts.js): Agent chat (plan it / make the episodes) and the outline the plan follows.
import { useRouter } from 'expo-router';
import { Copy, FileText, RefreshCw, Save, Upload } from 'lucide-react-native';
import { useState } from 'react';
import { Text, View } from 'react-native';

import { seriesPlanPrompt } from '@/api/series';
import type { SeriesActionBody, SeriesDetail } from '@/api/types';
import { Button, Input, TextLink } from '@/components/ui';
import { copyText } from '@/lib/clipboard';
import { stageLabel } from '@/lib/format';
import { modeSwitchable, OUTLINE_MAX } from '@/lib/series';
import { usePlanAnswer } from '@/queries/series';
import { confirm, toast } from '@/stores/feedback';

import { OutlineField } from './parts';

const PRE = 'rounded-lg bg-slate-100 p-3 font-mono text-xs text-slate-700 dark:bg-slate-950 dark:text-slate-300';

/** engine chat, plan approved: one prompt for the agent to make every episode's creative steps */
export function ChatRunBox({ d }: { d: SeriesDetail }) {
  const router = useRouter();
  const c = d.agent_chat;
  if (!c) return null;
  return (
    <View testID="chat-run" className="gap-2">
      <View className="flex-row flex-wrap items-center justify-between gap-2">
        <Text className="text-sm font-semibold text-slate-900 dark:text-slate-100">💬 Làm các tập bằng Agent chat</Text>
        <Button small icon={Copy} label="Chép prompt" onPress={() => void copyText(c.prompt, 'Đã chép prompt — dán vào agent chat.')} />
      </View>
      {c.waiting.length ? (
        <View className="flex-row flex-wrap items-center gap-1">
          <Text className="text-sm text-amber-700 dark:text-amber-300">⏳ Đang chờ agent:</Text>
          {c.waiting.map((x) => <TextLink key={x.job} small label={`#${x.job} · ${stageLabel(x.stage)}`} onPress={() => router.push(`/videos/${x.job}` as never)} />)}
        </View>
      ) : (
        <Text className="text-xs text-slate-500">Chưa có bước nào chờ agent{d.series.state === 'approved' ? ' — gateway tạo tập 1 trong vài giây' : ' — runner đang làm asset / render, hoặc chờ bạn duyệt'}. Dán prompt trước cũng được: agent tự chờ rồi làm.</Text>
      )}
      <Text selectable className={PRE}>{c.prompt}</Text>
      <Text className="text-xs text-slate-500">
        Dán 1 lần vào agent chat (Claude Code / Codex mở thư mục dự án): agent làm các bước sáng tạo của từng tập (Brief → Caption), runner tự làm asset / render;
        bước có cổng duyệt thì agent dừng, bạn duyệt trên trang video. Agent bị ngắt giữa chừng → dán lại prompt này.
      </Text>
    </View>
  );
}

/** engine chat: plan through the agent chat — way 1 the agent runs the CLI, way 2 copy the full task and paste its answer */
export function ChatPlanBox({ d }: { d: SeriesDetail }) {
  const c = d.plan_chat;
  const s = d.series;
  const [open, setOpen] = useState(['draft', 'plan_failed'].includes(s.state));
  const [way2, setWay2] = useState(false);
  const [task, setTask] = useState('');
  const [loading, setLoading] = useState(false);
  const [answer, setAnswer] = useState('');
  const submit = usePlanAnswer(s.id);
  if (!c) return null;
  const load = async () => {
    setLoading(true);
    try { setTask((await seriesPlanPrompt(s.id)).prompt); } catch (e) { toast((e as Error).message, { type: 'error', ms: 8000 }); }
    setLoading(false);
  };
  const send = () => {
    const text = answer.trim();
    if (text.length < 20) { toast('Dán câu trả lời của agent (khối <<<FILE series_plan.json>>> … <<<END>>>).', { type: 'warn' }); return; }
    submit.mutate(text, {
      onSuccess: (r) => {
        if (r.ok) toast(`✔ Kế hoạch đạt QA — ${r.state === 'approved' ? 'đã duyệt, runner chạy tập 1' : 'xem và duyệt bên dưới'}.`, { type: 'success', ms: 8000 });
        else toast(`Chưa đạt QA (${r.issues.length} lỗi, xem ở trên) — nhờ agent sửa rồi dán lại. Đề bài mới đã kèm các lỗi.`, { type: 'warn', ms: 10000 });
        setAnswer('');
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  return (
    <View testID="chat-plan" className="gap-3">
      <TextLink label={`💬 ${s.episodes.length ? 'Lập lại kế hoạch bằng Agent chat' : 'Lập kế hoạch bằng Agent chat'} ${open ? '▾' : '▸'}`} onPress={() => setOpen(!open)} />
      <Text className="text-xs text-slate-500">engine của series là Agent chat — không có model tự lập</Text>
      {open ? (
        <>
          <View className="gap-1.5">
            <View className="flex-row flex-wrap items-center justify-between gap-2">
              <Text className="text-sm font-semibold text-slate-800 dark:text-slate-200">1. Dán prompt này vào agent chat</Text>
              <Button small icon={Copy} label="Chép prompt" onPress={() => void copyText(c.agent_prompt, 'Đã chép prompt — dán vào agent chat.')} />
            </View>
            <Text selectable className={PRE}>{c.agent_prompt}</Text>
            <Text className="text-xs text-slate-500">
              Agent (Claude Code / Codex… mở thư mục dự án) tự lấy đề bài, viết kế hoạch vào {c.answer_file}, nộp bằng --answer — chưa đạt QA thì lỗi hiện ở trên và agent sửa,
              nộp lại. Đạt → trang này hiện kế hoạch để duyệt (góp ý bằng Lập lại kế hoạch sẽ có trong đề bài lần sau).
            </Text>
          </View>
          <TextLink small label={`2. Agent không chạy được lệnh trong dự án (vd chat trên web)? Chép đề bài, dán câu trả lời ${way2 ? '▾' : '▸'}`} onPress={() => setWay2(!way2)} />
          {way2 ? (
            <View className="gap-2">
              <View className="flex-row flex-wrap gap-2">
                <Button small icon={FileText} label="Hiện đề bài đầy đủ" busy={loading} onPress={() => void load()} testID="chat-plan-load" />
                {task ? <Button small icon={Copy} label="Chép đề bài" onPress={() => void copyText(task, 'Đã chép đề bài — dán vào agent chat.')} /> : null}
              </View>
              {task ? <Text selectable numberOfLines={12} className={PRE}>{task}</Text> : null}
              <Input value={answer} onChangeText={setAnswer} multiline numberOfLines={6} className="min-h-32 font-mono text-xs" testID="chat-plan-answer"
                placeholder="Dán câu trả lời của agent: <<<FILE series_plan.json>>> … <<<END>>>" />
              <View className="flex-row"><Button kind="primary" icon={Upload} label="Nộp kế hoạch (QA)" busy={submit.isPending} onPress={send} testID="chat-plan-submit" /></View>
            </View>
          ) : null}
        </>
      ) : null}
    </View>
  );
}

/** the outline the plan follows — read, edit, save (and plan again while no episode is made) */
export function OutlineBox({ d, act, busy }: { d: SeriesDetail; act: (b: SeriesActionBody) => void; busy: boolean }) {
  const s = d.series;
  const story = s.settings.mode === 'story';
  const [text, setText] = useState<string | null>(null);
  const [open, setOpen] = useState(!s.outline);
  const value = text ?? s.outline ?? '';
  const can = !['done', 'cancelled'].includes(s.state);
  const replan = modeSwitchable(s, d.tasks.length > 0);
  const save = async (again: boolean) => {
    if (value.length > OUTLINE_MAX) { toast(`Phác thảo tối đa ${OUTLINE_MAX} ký tự.`, { type: 'warn' }); return; }
    if (again && s.episodes.length && !(await confirm({ title: 'Lập lại kế hoạch theo phác thảo?', confirmLabel: 'Lưu & lập lại',
      text: 'Kế hoạch hiện tại (danh sách tập, bối cảnh) sẽ được model lập lại theo phác thảo mới.' }))) return;
    act({ action: 'set_outline', outline: value, replan: again });
    setText(null);
  };
  return (
    <View testID="outline-box" className="gap-2">
      <TextLink label={`${story ? 'Nhân vật & phác thảo của bạn' : 'Dàn ý / ghi chú của bạn'} ${open ? '▾' : '▸'}`} onPress={() => setOpen(!open)} />
      <Text className="text-xs text-slate-500">{s.outline ? `${s.outline.length} ký tự — kế hoạch bám theo` : 'chưa có — model tự nghĩ toàn bộ'}{text !== null ? ' · có thay đổi chưa lưu' : ''}</Text>
      {open ? (can ? (
        <View className="gap-2">
          <OutlineField story={story} value={value} onChange={setText} testID="outline-edit" />
          <View className="flex-row flex-wrap items-center gap-2">
            {replan ? <Button kind="primary" icon={RefreshCw} label="Lưu & lập lại kế hoạch" busy={busy} onPress={() => void save(true)} testID="outline-replan" /> : null}
            <Button icon={Save} label="Lưu" busy={busy} onPress={() => void save(false)} testID="outline-save" />
            {replan ? null : <Text className="text-xs text-slate-500">Đã có tập được làm — phác thảo dùng khi sửa / lập các tập chưa làm.</Text>}
          </View>
        </View>
      ) : <Text selectable className="text-sm text-slate-700 dark:text-slate-300">{s.outline || '—'}</Text>) : null}
    </View>
  );
}
