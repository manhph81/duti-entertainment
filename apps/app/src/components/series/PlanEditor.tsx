// Kế hoạch N tập (PlanEditor of SeriesParts.js): series name + hashtag, then each episode (title, question, angle, beats
// for a story, recap / line to the next episode, facts). Up / down / remove / add, then "Lưu & kiểm tra kế hoạch" (PUT
// /plan → QA). Made episodes (running / paused series) stay as they are and are not sent.
import { useRouter } from 'expo-router';
import { ArrowDown, ArrowUp, Plus, Save, Trash2 } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import type { SeriesDetail } from '@/api/types';
import { Button, Input, Label, TextLink } from '@/components/ui';
import { draftOf, EP_TEXT, lockedCount, movePlan, planBody, type EpDraft, type PlanDraft } from '@/lib/series';
import { useSavePlan } from '@/queries/series';
import { toast } from '@/stores/feedback';

import { EpisodeStatus } from './parts';

function IconBtn({ icon: Icon, label, onPress, disabled, danger }: { icon: typeof Plus; label: string; onPress: () => void; disabled?: boolean; danger?: boolean }) {
  return (
    <Pressable accessibilityLabel={label} onPress={onPress} disabled={disabled}
      className={`rounded p-1 ${disabled ? 'opacity-30' : danger ? 'hover:bg-red-500/10' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}>
      <Icon size={16} color={danger ? '#ef4444' : '#64748b'} />
    </Pressable>
  );
}

/** the editor keeps its own draft; the page remounts it when the saved plan changes (key = planKey) */
export function PlanEditor({ d, editable }: { d: SeriesDetail; editable: boolean }) {
  const router = useRouter();
  const [p, setP] = useState<PlanDraft>(() => draftOf(d.series));
  const [dirty, setDirty] = useState(false);
  const save = useSavePlan(d.series.id);
  const s = d.series;
  const story = s.settings.mode === 'story';
  const lesson = s.settings.mode === 'lesson';
  const T = story ? EP_TEXT.story : EP_TEXT.facts;
  const facts = Object.fromEntries((d.research?.facts ?? []).map((f) => [f.id, f]));
  const locked = lockedCount(s.episodes);
  const n = p.eps.length;

  const edit = (next: PlanDraft) => { setP(next); setDirty(true); };
  const setEp = (i: number, k: keyof EpDraft, v: string) => edit({ ...p, eps: p.eps.map((e, j) => (j === i ? { ...e, [k]: v } : e)) });
  const move = (op: 'up' | 'down' | 'remove' | 'add', i = 0) => {
    edit({ ...p, eps: movePlan(p.eps, op, i) });
    toast('Đã đổi danh sách tập — bấm “Lưu & kiểm tra kế hoạch”.', { type: 'info' });
  };
  const submit = () => {
    const from = ['running', 'paused'].includes(s.state) ? locked : 0;
    save.mutate(planBody(p, from), {
      onSuccess: (r) => {
        const left = r.series.plan_issues?.length ?? 0;
        toast(left ? `Đã lưu — còn ${left} lỗi cần sửa trước khi duyệt.` : 'Đã lưu — kế hoạch đạt, có thể duyệt.', { type: left ? 'warn' : 'success' });
        setDirty(false);
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };

  return (
    <View testID="plan-editor" className="gap-3">
      <View className="gap-3 md:flex-row">
        <View className="min-w-0 md:flex-1"><Label text="Tên series"><Input value={p.title} editable={editable} maxLength={120} onChangeText={(x) => edit({ ...p, title: x })} testID="plan-title" /></Label></View>
        <View className="md:w-64"><Label text="Hashtag series" hint="không dấu, chữ thường"><Input value={p.hashtag} editable={editable} maxLength={41} onChangeText={(x) => edit({ ...p, hashtag: x })} /></Label></View>
      </View>
      {p.eps.map((e, i) => {
        const can = editable && i >= locked;
        const live = s.episodes.find((x) => x.n === e.n && e.status !== undefined) ?? e;   // status moves while the draft stays
        const job = live.job ? d.jobs[live.job] : null;
        return (
          <View key={`${e.n}-${i}`} testID={`ep-${i}`} className={`gap-2 rounded-lg border border-slate-200 p-3 dark:border-slate-800 ${i < locked ? 'opacity-75' : ''}`}>
            <View className="flex-row flex-wrap items-center gap-2">
              <Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">Tập {i + 1}/{n}</Text>
              <EpisodeStatus e={live} job={job} />
              {live.job ? <TextLink small label={`#${live.job} →`} onPress={() => router.push(`/videos/${live.job}` as never)} /> : null}
              <View className="flex-1" />
              {can ? (
                <View className="flex-row gap-1">
                  <IconBtn icon={ArrowUp} label="Lên" disabled={i <= locked} onPress={() => move('up', i)} />
                  <IconBtn icon={ArrowDown} label="Xuống" disabled={i >= n - 1} onPress={() => move('down', i)} />
                  <IconBtn icon={Trash2} label="Bỏ tập" danger disabled={n <= 3} onPress={() => move('remove', i)} />
                </View>
              ) : editable ? <Text className="text-[11px] text-slate-500">đã làm — giữ nguyên</Text> : null}
            </View>
            <View className="gap-2 md:flex-row">
              <View className="min-w-0 md:flex-1"><Label text="Tiêu đề (≤ 60 ký tự)"><Input value={e.title} editable={can} maxLength={120} onChangeText={(x) => setEp(i, 'title', x)} testID={`ep-${i}-title`} /></Label></View>
              <View className="min-w-0 md:flex-1">
                <Label text={T.question[0]} hint={T.question[1]}>
                  <Input value={e.question} editable={can} maxLength={300} onChangeText={(x) => setEp(i, 'question', x)} placeholder={story ? 'trống = model tự suy từ diễn biến' : ''} />
                </Label>
              </View>
            </View>
            <Label text={T.angle[0]} hint={T.angle[1]}><Input value={e.angle} editable={can} maxLength={500} onChangeText={(x) => setEp(i, 'angle', x)} /></Label>
            {story ? (
              <Label text="Diễn biến (mỗi dòng 1 beat, 3–6 dòng)" hint="Chuyện gì xảy ra trong tập, theo thứ tự, có tên nhân vật.">
                <Input value={e.beats} editable={can} multiline numberOfLines={4} className="min-h-24" onChangeText={(x) => setEp(i, 'beats', x)} />
              </Label>
            ) : null}
            {i > 0 || i < n - 1 ? (
              <View className="gap-2 md:flex-row">
                {i > 0 ? <View className="min-w-0 md:flex-1"><Label text={T.recap[0]} hint={T.recap[1]}><Input value={e.recap} editable={can} maxLength={300} onChangeText={(x) => setEp(i, 'recap', x)} /></Label></View> : null}
                {i < n - 1 ? <View className="min-w-0 md:flex-1"><Label text={T.loop(i + 2)[0]} hint={T.loop(i + 2)[1]}><Input value={e.open_loop} editable={can} maxLength={300} onChangeText={(x) => setEp(i, 'open_loop', x)} /></Label></View> : null}
              </View>
            ) : null}
            {lesson ? (                                             // a lesson course (ADR-0053 K6)
              <View className="gap-2 md:flex-row" testID={`ep-${i}-lesson`}>
                <View className="min-w-0 md:flex-1"><Label text="Học xong bé làm được gì">
                  <Input value={e.goal ?? ''} editable={can} maxLength={300} onChangeText={(x) => setEp(i, 'goal', x)} />
                </Label></View>
                <View className="min-w-0 md:flex-1"><Label text="Bài này dạy (mỗi dòng 1 thứ, 1–12)" hint="vd A · 3 + 2 = 5 · con voi">
                  <Input value={e.items ?? ''} editable={can} multiline numberOfLines={3} className="min-h-20" onChangeText={(x) => setEp(i, 'items', x)} />
                </Label></View>
              </View>
            ) : null}
            {story || lesson ? null : (
              <Label text="Fact của tập (mã, cách nhau dấu phẩy)"
                hint={<View>{e.facts.split(/[\s,;]+/).filter(Boolean).map((id) => (
                  <Text key={id} className="text-xs text-slate-500">{id}: {facts[id]?.claim_vi ?? '— không có trong research'}</Text>
                ))}</View>}>
                <Input value={e.facts} editable={can} onChangeText={(x) => setEp(i, 'facts', x)} className="font-mono" />
              </Label>
            )}
          </View>
        );
      })}
      {editable ? (
        <View className="flex-row flex-wrap items-center gap-2">
          <Button icon={Plus} label="Thêm tập" disabled={n >= 10} onPress={() => move('add')} testID="plan-add" />
          <Button kind="primary" icon={Save} label="Lưu & kiểm tra kế hoạch" busy={save.isPending} onPress={submit} testID="plan-save" />
          {dirty ? <Text className="text-xs text-amber-600">Có thay đổi chưa lưu.</Text> : null}
        </View>
      ) : null}
    </View>
  );
}
