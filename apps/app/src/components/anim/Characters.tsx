// Làm hoạt hình 2D · Nhân vật (components/anim/Characters.js, docs/ANIMATION-PLAN.md A6): the puppets (preview sheet,
// the design sheet next to it, voice, approve a draft) and the PROMPT folder's design sheets → draw a puppet: Claude
// (task anim_character) or the agent in the chat (copy the task, paste the answer back → a draft, cleaned and checked).
import { Check, Columns2, Copy, Mic, Pause, Pencil, Play, Save } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { Image, Pressable, ScrollView, Text, View } from 'react-native';

import { animPuppetImg, animSheetUrl, voiceSampleUrl } from '@/api/files';
import type { AnimOverview, AnimSheet, Puppet } from '@/api/types';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { EmptyState } from '@/components/states';
import { Button, Chip, Dialog, Input, Select } from '@/components/ui';
import { answerProblem, approvedCount, listenLabel, puppetSub, tryLine, voiceChoices } from '@/lib/anim';
import { KOKORO_VOICES } from '@/lib/createForm';
import { copyText } from '@/lib/clipboard';
import { createPlayer } from '@/lib/player';
import { useSetPuppet, useSheetAnswer, useSheetPrompt } from '@/queries/anim';

import { PromptDirBar } from './PromptDir';
import { toast } from '@/stores/feedback';

const PAPER = '#fbf6ec';
type Listen = { pid: string; state: 'playing' | 'paused' } | null;

function ImageDialog({ p, which, onClose }: { p: Puppet; which: 'preview' | 'compare'; onClose: () => void }) {
  return (
    <Dialog open onClose={onClose} size="xl" title={`${p.name} · ${which === 'compare' ? 'so với bảng gốc' : 'bảng mẫu'}`}
      actions={<Button label="Đóng" onPress={onClose} />}>
      <Image source={{ uri: animPuppetImg(p.id, which, which === 'compare' ? p.compare_v : p.preview_v) }} accessibilityLabel={p.name}
        resizeMode="contain" style={{ width: '100%', aspectRatio: which === 'compare' ? 1.6 : 2.4, backgroundColor: PAPER, borderRadius: 8 }} />
    </Dialog>
  );
}

function PuppetCard({ p, voices, hasSample, listen, onListen, onImage }: {
  p: Puppet; voices: AnimOverview['voices']; hasSample: (voice: string) => boolean; listen: Listen;
  onListen: (p: Puppet, voice: string) => void; onImage: (p: Puppet, which: 'preview' | 'compare') => void;
}) {
  const [chosen, setChosen] = useState<string | null>(null);      // picked, not saved: survives the refreshes
  const [chosenEn, setChosenEn] = useState<string | null>(null);  // the English (Kokoro) voice (ADR-0062)
  const save = useSetPuppet();
  if (p.error) {
    return (
      <View className="rounded-xl border border-red-500/40 p-3">
        <Text className="font-semibold text-slate-900 dark:text-slate-100">{p.id}</Text>
        <Text className="text-xs text-red-600">{p.error}</Text>
      </View>
    );
  }
  const voice = chosen ?? (p.voice || '');
  const changed = chosen !== null && chosen !== (p.voice || '');
  const voiceEn = chosenEn ?? (p.voice_en || '');
  const changedEn = chosenEn !== null && chosenEn !== (p.voice_en || '');
  const saveEn = () => save.mutate({ pid: p.id, voice: null, voice_en: voiceEn }, {
    onSuccess: (r) => { toast(`${p.name}: giọng tiếng Anh ${r.voice_en || '— (bỏ)'}.`, { type: 'success' }); setChosenEn(null); },
    onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
  });
  const state = listen?.pid === p.id ? listen.state : null;
  const act = (approve: boolean) => save.mutate({ pid: p.id, voice: voice || null, approve }, {
    onSuccess: (r) => {
      toast(approve ? `Đã duyệt ${p.name} · giọng ${r.voice}.` : `${p.name}: giọng ${r.voice || '—'}.`, { type: 'success' });
      setChosen(null);
    },
    onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
  });
  return (
    <View className="gap-2 rounded-xl border border-slate-200 p-3 dark:border-slate-800" testID={`puppet-${p.id}`}>
      <Pressable accessibilityRole="button" accessibilityLabel="Xem bảng mẫu đầy đủ" onPress={() => onImage(p, 'preview')}
        className="overflow-hidden rounded-lg" style={{ backgroundColor: PAPER }}>
        {p.preview_v ? (
          <Image source={{ uri: animPuppetImg(p.id, 'preview', p.preview_v) }} accessibilityLabel={p.name} resizeMode="cover" style={{ width: '100%', aspectRatio: 2.4 }} />
        ) : <View className="items-center justify-center" style={{ aspectRatio: 2.4 }}><Text className="text-xs text-slate-500">chưa có bảng mẫu</Text></View>}
      </Pressable>
      <View className="flex-row items-start justify-between gap-2">
        <View className="min-w-0 flex-1 gap-0.5">
          <View className="flex-row flex-wrap items-center gap-1.5">
            <Text className="font-semibold text-slate-900 dark:text-slate-100">{p.name}</Text>
            {p.status === 'draft' ? <Chip label="NHÁP" tone="amber" /> : <Chip label="ĐÃ DUYỆT" tone="emerald" />}
          </View>
          <Text className="text-xs text-slate-500">{puppetSub(p)}</Text>
          {p.personality?.length ? <Text className="text-[11px] text-slate-500">{p.personality.join(' · ')}</Text> : null}
        </View>
        {p.compare_v ? <Button small icon={Columns2} label="So với bảng gốc" hint="Bảng thiết kế gốc đặt cạnh nhân vật" onPress={() => onImage(p, 'compare')} /> : null}
      </View>
      <View className="flex-row flex-wrap items-center gap-2">
        <View className="min-w-44 flex-1"><Select value={voice} options={voiceChoices(voices, voice)} onChange={setChosen} placeholder="— chọn giọng —" testID={`voice-${p.id}`} /></View>
        <Button small icon={state === 'playing' ? Pause : hasSample(voice) || state ? Play : Mic} label={listenLabel(state, hasSample(voice))}
          hint={`Nghe giọng đang chọn (chưa có bản đọc thử thì đọc thử một câu của ${p.name})`} onPress={() => onListen(p, voice)} testID={`listen-${p.id}`} />
        <Button small icon={Save} label="Lưu giọng" kind={changed ? 'primary' : 'ghost'} hint={changed ? 'Giọng mới chưa lưu' : undefined}
          busy={save.isPending} onPress={() => act(false)} />
        {p.status === 'draft' ? <Button small kind="ok" icon={Check} label="Duyệt" hint="Chỉ nhân vật đã duyệt mới vào phim" busy={save.isPending} onPress={() => act(true)} /> : null}
      </View>
      <View className="flex-row flex-wrap items-center gap-2" testID={`voice-en-row-${p.id}`}>
        <Text className="text-xs text-slate-500">🇬🇧 Giọng tiếng Anh</Text>
        <View className="min-w-44 flex-1">
          <Select value={voiceEn} onChange={setChosenEn} testID={`voice-en-${p.id}`}
            options={[{ value: '', label: '— chưa có (không vào hoạt hình tiếng Anh) —' }, ...KOKORO_VOICES.map((x) => ({ value: x.id, label: x.label }))]} />
        </View>
        <Button small icon={Save} label="Lưu giọng EN" kind={changedEn ? 'primary' : 'ghost'} disabled={!changedEn}
          hint="Giọng Kokoro đọc lời của nhân vật này trong hoạt hình tiếng Anh (Đọc thử: Kho giọng → Kokoro)" busy={save.isPending} onPress={saveEn} testID={`save-voice-en-${p.id}`} />
      </View>
    </View>
  );
}

function DrawDialog({ name, prompt, onClose }: { name: string; prompt: string; onClose: () => void }) {
  const [answer, setAnswer] = useState('');
  const send = useSheetAnswer();
  const submit = () => {
    const bad = answerProblem(answer);
    if (bad) { toast(bad, { type: 'warn', ms: 12000 }); return; }
    send.mutate({ name, text: answer.trim() }, {
      onSuccess: (r) => {
        if (r.ok) { onClose(); toast(`Đã vẽ ${r.id} (nháp) — xem “So với bảng gốc”, chọn giọng rồi Duyệt.`, { type: 'success', ms: 7000 }); }
        else toast(`Chưa đạt: ${(r.errors || []).join('; ').slice(0, 400)}`, { type: 'error', ms: 10000 });
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 9000 }),
    });
  };
  return (
    <Dialog open onClose={onClose} size="xl" title={`Vẽ nhân vật từ ${name} (agent trong chat)`} testID="draw-dialog"
      actions={(
        <>
          <Button label="Đóng" onPress={onClose} />
          <Button kind="primary" label="Nộp câu trả lời" busy={send.isPending} onPress={submit} testID="draw-submit" />
        </>
      )}>
      <View className="gap-3">
        <Text className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-2 text-sm text-amber-700 dark:text-amber-300">
          Máy này vẽ nhân vật bằng agent trong chat (Claude Code / Codex mở thư mục dự án): model trên máy không xem được ảnh, nên studio không tự vẽ được.
        </Text>
        <Text className="text-sm text-slate-600 dark:text-slate-300">
          1. Chép đề bài rồi dán vào cửa sổ chat của agent — hoặc chỉ cần nhắn agent: “vẽ nhân vật từ bảng {name}”.{'\n'}
          2. Agent tự mở ảnh bảng và trả lời 2 khối {'<<<FILE puppet.json>>>'} + {'<<<FILE art.svg>>>'} (agent chạy được lệnh thì tự nộp, không cần ô dưới).{'\n'}
          3. Không thì bấm nút Copy của khối code trong câu trả lời (đừng bôi đen: khung chat hiển thị SVG thành hình, chép sẽ mất) → dán vào ô dưới → Nộp.
          Studio làm sạch SVG, kiểm tra, vẽ bảng mẫu; nhân vật mới là nháp cho tới khi bạn duyệt.
        </Text>
        <Input value={prompt} editable={false} multiline numberOfLines={6} className="font-mono text-[11px]" testID="draw-prompt" />
        <View className="self-start"><Button small icon={Copy} label="Chép đề bài" onPress={() => void copyText(prompt, 'Đã chép đề bài.')} /></View>
        <Input value={answer} onChangeText={setAnswer} multiline numberOfLines={8} placeholder="Dán câu trả lời của agent…" autoCorrect={false}
          spellCheck={false} className="min-h-40 font-mono text-[11px]" testID="draw-answer" />
      </View>
    </Dialog>
  );
}

function SheetRow({ s, engine, onDraw }: { s: AnimSheet; engine: string; onDraw: (name: string, note: string) => void }) {
  const [note, setNote] = useState('');
  const task = useRunTask();
  const draw = () => {
    if (engine !== 'claude') { onDraw(s.name, note); return; }
    void task.run('anim_character', { sheet: s.name, engine: 'claude', ...(note.trim() ? { note: note.trim() } : {}), ...(s.puppet ? { force: '1' } : {}) },
      s.puppet ? { title: 'Vẽ lại nhân vật', text: 'Vẽ lại nhân vật từ bảng này (bản nháp cũ giữ trong versions/; nhân vật đã duyệt không bị ghi đè).' } : undefined);
  };
  return (
    <View className="flex-row items-start gap-3 py-2" testID={`sheet-${s.name}`}>
      <Image source={{ uri: animSheetUrl(s.name) }} resizeMode="cover" style={{ width: 56, height: 70, borderRadius: 4 }} className="bg-slate-100 dark:bg-slate-900" />
      <View className="min-w-0 flex-1 gap-1">
        <Text className="text-sm text-slate-800 dark:text-slate-200">
          <Text className="font-bold">{s.name} </Text>
          <Text className={`text-xs ${s.puppet ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-500'}`}>{s.busy ? '⏳ đang vẽ…' : s.puppet ? `✓ ${s.puppet}` : 'chưa vẽ'}</Text>
        </Text>
        <Input value={note} onChangeText={setNote} maxLength={300} placeholder="ghi chú sửa (mắt to hơn…)" className="py-1 text-xs" />
      </View>
      <Button small icon={Pencil} label={s.puppet ? 'Vẽ lại' : 'Vẽ'} disabled={s.busy} busy={task.pending} onPress={draw} />
    </View>
  );
}

export function CharactersTab({ d }: { d: AnimOverview }) {
  const [image, setImage] = useState<{ p: Puppet; which: 'preview' | 'compare' } | null>(null);
  const [draw, setDraw] = useState<{ name: string; prompt: string } | null>(null);
  const [listen, setListen] = useState<Listen>(null);
  const player = useRef(createPlayer());
  const task = useRunTask();
  const prompt = useSheetPrompt();
  useEffect(() => { const pl = player.current; return () => pl.stop(); }, []);

  const samples = d.samples || {};
  const play = (pid: string, voice: string) => {
    const sm = samples[voice];
    if (!sm) return false;
    setListen({ pid, state: 'playing' });
    player.current.play(voiceSampleUrl(sm.name, sm.mtime), () => setListen(null))
      .catch((e: Error) => { setListen(null); toast(`Không phát được: ${e.message}`, { type: 'error' }); });
    return true;
  };
  const onListen = (p: Puppet, voice: string) => {
    if (listen?.pid === p.id) {                                  // this one is heard: pause / go on
      if (listen.state === 'playing') { player.current.pause(); setListen({ pid: p.id, state: 'paused' }); }
      else { setListen({ pid: p.id, state: 'playing' }); player.current.resume().catch(() => { player.current.stop(); setListen(null); }); }
      return;
    }
    if (!voice) { toast('Chọn một giọng trước.', { type: 'warn' }); return; }
    if (play(p.id, voice)) return;
    // no try of this voice yet: read one line of this character with it (task tts_try); ▶ plays it once it is done
    void task.run('tts_try', { voice, text: tryLine(p.name) });
  };
  const onDraw = (name: string, note: string) => prompt.mutate({ name, note }, {
    onSuccess: (r) => setDraw({ name, prompt: r.prompt }),
    onError: (e) => toast(e.message, { type: 'error' }),
  });

  return (
    <View className="gap-5 xl:flex-row">
      <View className="min-w-0 flex-1 gap-2">
        <Text className="text-sm font-semibold text-slate-700 dark:text-slate-200">{d.puppets.length} nhân vật · {approvedCount(d.puppets)} đã duyệt</Text>
        {d.puppets.length ? (
          <View className="gap-3 md:flex-row md:flex-wrap">
            {d.puppets.map((p) => (
              <View key={p.id} className="md:w-[48%]">
                <PuppetCard p={p} voices={d.voices} hasSample={(v) => !!samples[v]} listen={listen} onListen={onListen}
                  onImage={(pp, which) => setImage({ p: pp, which })} />
              </View>
            ))}
          </View>
        ) : <EmptyState title="Chưa có nhân vật" hint="Vẽ từ một bảng thiết kế bên phải." />}
      </View>
      <View className="gap-2 xl:w-[26rem]">
        <Text className="text-sm font-semibold text-slate-700 dark:text-slate-200">Bảng thiết kế (thư mục PROMPT)</Text>
        <PromptDirBar />
        <Text className="text-[11px] text-slate-500">
          Vẽ bằng <Text className="font-bold">{d.engine === 'claude' ? 'Claude' : 'agent trong chat'}</Text> (model trên máy không xem được ảnh)
        </Text>
        {d.sheet_error ? <Text className="text-xs text-red-600">{d.sheet_error}</Text> : null}
        <ScrollView className="max-h-[70vh]" nestedScrollEnabled>
          {d.sheets.map((s) => <SheetRow key={s.name} s={s} engine={d.engine} onDraw={onDraw} />)}
        </ScrollView>
      </View>
      {image ? <ImageDialog p={image.p} which={image.which} onClose={() => setImage(null)} /> : null}
      {draw ? <DrawDialog name={draw.name} prompt={draw.prompt} onClose={() => setDraw(null)} /> : null}
    </View>
  );
}
