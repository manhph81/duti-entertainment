// The long steps of a character (PictureGallery.js PreviewForm, DatasetPanel.js DatasetForm, LoraPanel.js) — each is a
// background task char_* with checked params — and the information form (CharacterForm.js EditCharacterForm).
import { useRouter } from 'expo-router';
import { Dumbbell, FileCog, ImagePlus, Images, PackageCheck, Play, Save, ShieldCheck } from 'lucide-react-native';
import { useState, type ReactNode } from 'react';
import { Text, View } from 'react-native';

import type { CharacterSummary as Character } from '@/api/types';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { VramButton } from '@/components/library/VramButton';
import { Button, CapOff, Checkbox, Command, Field, Input, Label, Select, TextLink } from '@/components/ui';
import { DESC_HINT, dir, editBody, editValuesOf, LOCK_DATASET, running, TRAIN_CONFIRM, trainPct, type EditCharacterValues } from '@/lib/character';
import { voicesOf } from '@/lib/createForm';
import { taskParams } from '@/lib/job';
import { useSaveCharacter } from '@/queries/characters';
import { useVoices } from '@/queries/library';
import { useTaskOff } from '@/queries/system';
import { toast } from '@/stores/feedback';

import { Picture } from './parts';

export function Box({ title, icon: Icon, children }: { title: string; icon?: typeof Play; children: ReactNode }) {
  return (
    <View className="gap-2 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
      <View className="flex-row items-center gap-2">
        {Icon ? <Icon size={16} color="#94a3b8" /> : null}
        <Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">{title}</Text>
      </View>
      {children}
    </View>
  );
}

const Small = ({ children }: { children: ReactNode }) => <Text className="text-[11px] text-slate-500">{children}</Text>;

export function PreviewForm({ c }: { c: Character }) {
  const task = useRunTask();
  const [v, setV] = useState({ seed: String(c.seed ?? 7), ref: '', strength: '0.5' });
  const off = useTaskOff('char_preview');
  if (off) return <CapOff reason={off} what="Tạo ảnh mẫu" />;
  return (
    <View className="gap-2">
      <View className="gap-2 sm:flex-row">
        <View className="sm:w-28"><Label text="Seed"><Input value={v.seed} onChangeText={(seed) => setV({ ...v, seed })} keyboardType="number-pad" testID="pv-seed" /></Label></View>
        <View className="min-w-0 sm:flex-1">
          <Label text="Ảnh tham chiếu (giữ mặt / bố cục)">
            <Select value={v.ref} onChange={(ref) => setV({ ...v, ref })} label="Ảnh tham chiếu"
              options={[{ value: '', label: '— Không (chỉ theo prompt) —' }, ...(c.images ?? []).map((p) => ({ value: p.name, label: `${p.name}${p.name === c.ref ? ' (ref)' : ''}` }))]} />
          </Label>
        </View>
        <View className="sm:w-28"><Label text="Bám ảnh"><Input value={v.strength} onChangeText={(strength) => setV({ ...v, strength })} keyboardType="decimal-pad" /></Label></View>
      </View>
      <View className="flex-row flex-wrap items-center gap-2">
        <Button kind="primary" icon={ImagePlus} label="Tạo ảnh mẫu" busy={task.pending} testID="char-preview"
          onPress={() => void task.run('char_preview', taskParams({ character: c.id, seed: v.seed, ref: v.ref, strength: v.ref ? v.strength : '' }))} />
        <VramButton />
      </View>
      <Small>Vài phút/ảnh (lần đầu tải model). Seed khác → gương mặt khác. Bám ảnh 0.3 đổi nhiều · 0.5 cân bằng · 0.7 gần như giữ nguyên. Ra sample-seed&lt;seed&gt;….png, ưng thì Đặt làm ref.</Small>
      <Command cmd={`./scripts/character_preview.sh ${dir(c)} <seed> [--ref <ảnh> --strength 0.5]`} />
    </View>
  );
}

export function DatasetForm({ c }: { c: Character }) {
  const task = useRunTask();
  const [v, setV] = useState({ n: '', only: '', quantize: '4', force: false });
  const locked = running(c, ...LOCK_DATASET);
  const off = useTaskOff('char_dataset');
  if (off) return <CapOff reason={off} what="Tạo dataset" />;
  return (
    <View className="gap-2">
      <View className="gap-2 sm:flex-row">
        <View className="sm:w-24"><Label text="Số ảnh"><Input value={v.n} onChangeText={(n) => setV({ ...v, n })} keyboardType="number-pad" placeholder="20" /></Label></View>
        <View className="min-w-0 sm:flex-1"><Label text="Chỉ làm lại ảnh số (vd 4,13)"><Input value={v.only} onChangeText={(only) => setV({ ...v, only })} placeholder="trống = ảnh còn thiếu" /></Label></View>
        <View className="sm:w-40">
          <Label text="Chất lượng">
            <Select value={v.quantize} onChange={(quantize) => setV({ ...v, quantize })} label="Chất lượng"
              options={[{ value: '4', label: '4-bit (nhẹ)' }, { value: '8', label: '8-bit (giữ mặt tốt hơn)' }]} />
          </Label>
        </View>
      </View>
      <Checkbox checked={v.force} onChange={(force) => setV({ ...v, force })}><Text className="text-xs text-slate-500">làm lại cả ảnh đã có</Text></Checkbox>
      <View className="flex-row flex-wrap items-center gap-2">
        <Button kind="primary" icon={Images} label="Tạo dataset" busy={task.pending} disabled={!c.ref || locked} testID="char-dataset"
          hint={c.ref ? undefined : 'Cần ảnh ref trước'}
          onPress={() => void task.run('char_dataset', taskParams({ character: c.id, n: v.n, only: v.only, quantize: v.quantize, force: v.force }))} />
        <VramButton />
      </View>
      <Small>LÂU: vài phút/ảnh. Ảnh đen tự làm lại. Xong thì xem từng ảnh, xoá ảnh lệch mặt, rồi “Chỉ làm lại ảnh số …”.</Small>
      <Command cmd={`./scripts/character_lora.sh ${dir(c)} dataset [--n 4] [--only 4,13 --force] [--quantize 8]`} />
    </View>
  );
}

export function LoraState({ c }: { c: Character }) {
  const t = c.train ?? {};
  const pct = trainPct(c);
  return (
    <View className="gap-1">
      <Field label="Trigger">{c.trigger ? <Text className="font-mono text-sm text-slate-700 dark:text-slate-300">{c.trigger}</Text> : 'tạo khi Chuẩn bị'}</Field>
      <Field label="Chuẩn bị">
        {t.prepared ? <Text className="text-sm text-emerald-500">✔ lora/train.json · {t.steps_total || '?'} bước · {t.res || '?'} px</Text>
          : <Text className="text-sm text-amber-500">chưa</Text>}
      </Field>
      <Field label="Checkpoint">
        {t.last_step ? (
          <View className="flex-row items-center gap-2">
            <Text className="text-sm text-slate-700 dark:text-slate-300">bước {t.last_step}{t.steps_total ? ` / ${t.steps_total}` : ''}</Text>
            <View className="h-1.5 w-24 overflow-hidden rounded bg-slate-200 dark:bg-slate-800"><View className="h-full bg-brand-500" style={{ width: `${pct}%` }} /></View>
          </View>
        ) : 'chưa có'}
      </Field>
      <Field label="LoRA">
        {c.lora ? <Text className="text-sm text-emerald-500">✔ {c.lora}{c.lora_from ? <Text className="text-xs text-slate-500"> ({c.lora_from})</Text> : null}</Text>
          : <Text className="text-sm text-amber-500">chưa có <Text className="text-xs text-slate-500">— gương mặt chỉ na ná giữa các cảnh</Text></Text>}
      </Field>
      {t.previews?.length ? (
        <View className="mt-2 gap-1">
          <Text className="text-xs text-slate-500">Ảnh xem trước khi train (mới nhất)</Text>
          <View className="max-w-xs flex-row gap-2">
            {t.previews.map((p) => <View key={p} className="flex-1 overflow-hidden rounded-lg border border-slate-200 dark:border-slate-800"><Picture c={c} rel={p} /></View>)}
          </View>
        </View>
      ) : null}
    </View>
  );
}

export function LoraTools({ c }: { c: Character }) {
  const task = useRunTask();
  const t = c.train ?? {};
  const min = t.min_images || 10;
  const locked = running(c, ...LOCK_DATASET);
  const enough = (c.dataset ?? 0) >= min;
  const [prep, setPrep] = useState({ steps: '', res: '' });
  const [fresh, setFresh] = useState(false);
  const [scale, setScale] = useState(String(c.lora_scale ?? 1));
  const off = useTaskOff('char_train');
  if (off) return <CapOff reason={off} what="Train LoRA" />;
  return (
    <View className="flex-row flex-wrap gap-3">
      <View className="w-full lg:w-[48%]">
        <Box title="1 · Chuẩn bị" icon={FileCog}>
          <View className="flex-row gap-2">
            <View className="flex-1"><Label text="Tổng số bước"><Input value={prep.steps} onChangeText={(steps) => setPrep({ ...prep, steps })} keyboardType="number-pad" placeholder="600" /></Label></View>
            <View className="flex-1">
              <Label text="Độ phân giải">
                <Select value={prep.res} onChange={(res) => setPrep({ ...prep, res })} label="Độ phân giải"
                  options={[{ value: '', label: '384 (GPU 6 GB)' }, { value: '256', label: '256' }, { value: '512', label: '512 (chậm ~1.8×)' }]} />
              </Label>
            </View>
          </View>
          <Button kind="primary" icon={FileCog} label={t.prepared ? 'Chuẩn bị lại' : 'Chuẩn bị'} disabled={!enough || locked} busy={task.pending}
            hint={enough ? undefined : `Dataset cần ≥ ${min} ảnh`} testID="char-prepare"
            onPress={() => void task.run('char_prepare', taskParams({ character: c.id, steps: prep.steps, res: prep.res }))} />
          <Small>Nhanh: viết caption còn thiếu + lora/train.json (giữ caption bạn đã sửa).</Small>
          <Command cmd={`./scripts/character_lora.sh ${dir(c)} prepare [--steps 600] [--res 384]`} />
        </Box>
      </View>
      <View className="w-full lg:w-[48%]">
        <Box title="2 · Kiểm tra cấu hình" icon={ShieldCheck}>
          <Button icon={ShieldCheck} label="Kiểm tra" disabled={!t.prepared} busy={task.pending} testID="char-check"
            onPress={() => void task.run('char_check', { character: c.id })} />
          <Small>Không train — chỉ xem config đúng trainer Z-Image chưa.</Small>
          <Command cmd={`./scripts/character_lora.sh ${dir(c)} check`} />
        </Box>
      </View>
      <View className="w-full lg:w-[48%]">
        <Box title="3 · Train" icon={Dumbbell}>
          <Checkbox checked={fresh} onChange={setFresh}><Text className="text-xs text-slate-500">train lại từ đầu (bỏ checkpoint cũ)</Text></Checkbox>
          <View className="flex-row flex-wrap items-center gap-2">
            <Button kind="primary" icon={Play} label={t.last_step ? 'Train tiếp' : 'Train'} disabled={!t.prepared || locked} busy={task.pending}
              hint={t.prepared ? undefined : 'Chuẩn bị trước'} testID="char-train"
              onPress={() => void task.run('char_train', taskParams({ character: c.id, fresh }), { title: 'Train LoRA?', text: TRAIN_CONFIRM })} />
            <VramButton />
          </View>
          <Small>RẤT LÂU (hàng chục giờ). Checkpoint mỗi 25 bước; dừng/huỷ rồi bấm lại = chạy tiếp.</Small>
          <Command cmd={`./scripts/character_lora.sh ${dir(c)} train [--fresh]`} />
        </Box>
      </View>
      <View className="w-full lg:w-[48%]">
        <Box title="4 · Export → dùng trong cảnh" icon={PackageCheck}>
          <View className="w-28"><Label text="Độ mạnh LoRA"><Input value={scale} onChangeText={setScale} keyboardType="decimal-pad" /></Label></View>
          <Button kind="primary" icon={PackageCheck} label="Export LoRA" disabled={!t.last_step || running(c, 'char_export')} busy={task.pending}
            hint={t.last_step ? undefined : 'Chưa có checkpoint sau bước 0'} testID="char-export"
            onPress={() => void task.run('char_export', taskParams({ character: c.id, scale }))} />
          <Small>Lấy checkpoint mới nhất (export được cả khi đang train). Xong thì tạo ảnh mẫu để thử.</Small>
          <Command cmd={`./scripts/character_lora.sh ${dir(c)} export`} />
        </Box>
      </View>
    </View>
  );
}

export function EditCharacterForm({ c }: { c: Character }) {
  const router = useRouter();
  const [v, setV] = useState<EditCharacterValues>(() => editValuesOf(c));
  const save = useSaveCharacter(c.id);
  const voices = useVoices();
  const list = voicesOf(voices.data);
  const set = (k: keyof EditCharacterValues) => (x: string) => setV((cur) => ({ ...cur, [k]: x }));
  const voiceOpts = [
    { value: '', label: 'Theo config (tts.voice)' },
    ...(v.voice && !list.some((x) => x.id === v.voice) ? [{ value: v.voice, label: v.voice }] : []),
    ...list.map((x) => ({ value: x.id, label: x.label, group: x.group })),
  ];
  const submit = () => {
    if (!v.name.trim()) { toast('Nhập tên.', { type: 'warn' }); return; }
    if (v.description.trim().length < 10) { toast('Mô tả: ít nhất 10 ký tự.', { type: 'warn' }); return; }
    save.mutate(editBody(v), {
      onSuccess: () => toast('Đã lưu character.json + prompt.txt.', { type: 'success' }),
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  const area = (k: keyof EditCharacterValues, rows: number, max: number) => (
    <Input value={v[k]} onChangeText={set(k)} multiline numberOfLines={rows} maxLength={max} style={{ minHeight: rows * 22 + 16 }} textAlignVertical="top" testID={`char-${k}`} />
  );
  return (
    <View className="gap-3" testID="char-form">
      <View className="gap-3 sm:flex-row">
        <View className="min-w-0 sm:flex-1"><Label text="Tên"><Input value={v.name} onChangeText={set('name')} maxLength={40} testID="char-name" /></Label></View>
        <View className="sm:w-32"><Label text="Seed"><Input value={v.seed} onChangeText={set('seed')} keyboardType="number-pad" /></Label></View>
        <View className="sm:w-32"><Label text="Bám ref ở cảnh" hint="0 = không (khuyên dùng)"><Input value={v.strength} onChangeText={set('strength')} keyboardType="decimal-pad" /></Label></View>
        <View className="sm:w-32"><Label text="Độ mạnh LoRA"><Input value={v.lora_scale} onChangeText={set('lora_scale')} keyboardType="decimal-pad" /></Label></View>
      </View>
      <View className="sm:w-96">
        <Label text="Giọng đọc của nhân vật" hint={list.length
          ? 'Mọi job có nhân vật này đọc bằng giọng này (trừ job đã chọn giọng riêng). Đổi ở đây: job đã có giọng sẽ thành “cần đọc lại”.'
          : <View className="flex-row flex-wrap items-center gap-1"><Text className="text-xs text-slate-500">Chưa có danh sách giọng — mở</Text><TextLink small label="Kho giọng" onPress={() => router.push('/voices' as never)} /><Text className="text-xs text-slate-500">→ Lấy danh sách giọng.</Text></View>}>
          <Select value={v.voice} options={voiceOpts} onChange={set('voice')} label="Giọng đọc của nhân vật" />
        </Label>
      </View>
      <Label text="Mô tả (character.json → description)" hint={DESC_HINT}>{area('description', 5, 3000)}</Label>
      <Label text="Nhận dạng ngắn (identity — dùng khi tạo dataset)">{area('identity', 3, 1000)}</Label>
      <Label text="Prompt ảnh mẫu (prompt.txt)" hint="Model chỉ đọc chữ: đường dẫn ảnh trong prompt không có tác dụng — dùng “Ảnh tham chiếu” khi tạo ảnh mẫu.">{area('prompt', 5, 4000)}</Label>
      <Button kind="primary" icon={Save} label="Lưu" busy={save.isPending} onPress={submit} testID="char-save" />
    </View>
  );
}
