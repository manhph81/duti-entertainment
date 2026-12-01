// The six hand editors of a step (ScriptEditor.js, ScenePlanEditor.js, MoreEditors.js): each draws its form state
// (lib/editors) and hands every change back with set(). Check / save / cancel live in StepEditor.
import { ArrowDown, ArrowUp, Plus, X } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { Image, Pressable, Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import type { JobDetail } from '@/api/types';
import { Button, Checkbox, Input, Radio, Select } from '@/components/ui';
import { duration } from '@/lib/format';
import {
  addScene, addSection, BRIEF_PLATFORMS, blankConcept, blankFact, captionStats, EVIDENCE, FIT, KINDS, MOTION, moveItem, PLAN_FIELDS, redraws,
  sceneSummary, scriptTotals, seconds, syllables, usedFacts, VISUAL,
  type BriefForm, type ListOp, type ProposalForm, type ResearchForm, type ScenePlanForm, type ScriptForm,
} from '@/lib/editors';

const opts = (m: Record<string, string>) => Object.entries(m).map(([value, label]) => ({ value, label }));

/** small label over a control */
function F({ label, hint, children, className = '' }: { label: string; hint?: string; children: ReactNode; className?: string }) {
  return (
    <View className={`min-w-0 gap-1 ${className}`}>
      <Text className="text-[11px] text-slate-500">{label}</Text>
      {children}
      {hint ? <Text className="text-[10px] text-slate-400">{hint}</Text> : null}
    </View>
  );
}

function MoveBtn({ op, icon: Icon, off, hint, on }: { op: ListOp; icon: typeof X; off: boolean; hint: string; on: (op: ListOp) => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={hint} disabled={off} onPress={() => on(op)}
      className={`rounded-md border border-slate-300 p-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800 ${off ? 'opacity-30' : ''}`}>
      <Icon size={13} color={op === 'del' ? '#ef4444' : '#64748b'} />
    </Pressable>
  );
}

function Moves({ i, n, on, keepOne = false, label }: { i: number; n: number; on: (op: ListOp) => void; keepOne?: boolean; label: string }) {
  return (
    <View className="flex-row gap-1">
      <MoveBtn op="up" icon={ArrowUp} off={i === 0} hint={`Lên ${label}`} on={on} />
      <MoveBtn op="down" icon={ArrowDown} off={i === n - 1} hint={`Xuống ${label}`} on={on} />
      <MoveBtn op="del" icon={X} off={keepOne && n === 1} hint={`Xoá ${label}`} on={on} />
    </View>
  );
}

const Box = ({ children, on = false }: { children: ReactNode; on?: boolean }) => (
  <View className={`gap-2 rounded-lg border p-3 ${on ? 'border-indigo-500' : 'border-slate-200 dark:border-slate-800'}`}>{children}</View>
);
const Row = ({ children }: { children: ReactNode }) => <View className="flex-row flex-wrap items-center gap-2">{children}</View>;
const Cols = ({ children }: { children: ReactNode }) => <View className="gap-2 md:flex-row">{children}</View>;
const Warn = ({ text }: { text: string }) => <Text className="text-[11px] text-amber-600 dark:text-amber-400">{text}</Text>;
const area = (n: number) => ({ multiline: true, numberOfLines: n, style: { minHeight: n * 20 + 16, textAlignVertical: 'top' as const } });

// ------------------------------------------------------------------------------------------------- Kịch bản
export function ScriptFields({ d, form, set }: { d: JobDetail; form: ScriptForm; set: (f: ScriptForm) => void }) {
  const rate = d.speaking_rate;
  const tot = scriptTotals(form, rate, d.brief?.duration_s);
  const sec = (i: number, patch: Partial<ScriptForm['sections'][number]>) =>
    set({ ...form, sections: form.sections.map((x, k) => (k === i ? { ...x, ...patch } : x)) });
  const n = form.sections.length;
  const facts = (d.research?.facts ?? []).map((f) => f.id).join(', ');
  return (
    <View className="gap-3">
      <Cols>
        <F label="Tiêu đề" className="flex-1"><Input value={form.title} onChangeText={(t) => set({ ...form, title: t })} testID="se-title" /></F>
        <F label="Chỉ dẫn giọng đọc" className="flex-1"><Input value={form.voice_direction} onChangeText={(t) => set({ ...form, voice_direction: t })} /></F>
      </Cols>
      {form.sections.map((x, i) => (
        <Box key={i}>
          <Row>
            <Text className="w-6 font-mono text-xs text-slate-400">{i + 1}</Text>
            <Input value={x.id} onChangeText={(t) => sec(i, { id: t })} className="w-28 font-mono" accessibilityLabel={`Mã đoạn ${i + 1}`} />
            <View className="w-36"><Select value={x.kind} options={opts(KINDS)} onChange={(v) => sec(i, { kind: v })} label="Loại đoạn" /></View>
            <Checkbox checked={x.curiosity_beat} onChange={(v) => sec(i, { curiosity_beat: v })}><Text className="text-xs text-slate-500">⚡ nhịp tò mò</Text></Checkbox>
            <View className="flex-1" />
            <Text className="text-[11px] text-slate-500">{syllables(x.narration)} âm tiết ≈ {seconds(x.narration, rate).toFixed(1)}s</Text>
            <Moves i={i} n={n} keepOne label={`đoạn ${x.id}`} on={(op) => set({ ...form, sections: moveItem(form.sections, op, i, undefined, true) })} />
          </Row>
          <F label="Lời đọc (giọng đọc đúng chữ này)"><Input {...area(2)} value={x.narration} onChangeText={(t) => sec(i, { narration: t })} testID={`se-narration-${i}`} /></F>
          <Cols>
            <F label="Phụ đề (trống = như lời đọc; viết số bằng chữ số)" className="flex-1">
              <Input {...area(2)} value={x.subtitle_text} onChangeText={(t) => sec(i, { subtitle_text: t })} />
            </F>
            <View className="flex-1 gap-2">
              <F label="Chữ trên hình"><Input value={x.on_screen_text} onChangeText={(t) => sec(i, { on_screen_text: t })} /></F>
              <F label="Nguồn (id fact, cách nhau dấu phẩy)" hint={facts ? `Có: ${facts}` : undefined}>
                <Input value={x.sources} onChangeText={(t) => sec(i, { sources: t })} placeholder="vd f01, f03" />
              </F>
            </View>
          </Cols>
        </Box>
      ))}
      <Row>
        <Button small icon={Plus} label="Thêm đoạn" onPress={() => set({ ...form, sections: addSection(form.sections) })} testID="se-add" />
        <Text className={`text-xs ${tot.off ? 'text-amber-600 dark:text-amber-400' : 'text-slate-500'}`}>{tot.text}</Text>
      </Row>
    </View>
  );
}

// ------------------------------------------------------------------------------------------------- Cảnh
export function ScenePlanFields({ d, form, set }: { d: JobDetail; form: ScenePlanForm; set: (f: ScenePlanForm) => void }) {
  const sections = (d.script?.sections ?? []).map((s) => ({ value: s.id, label: `đoạn ${s.id}` }));
  const sum = sceneSummary(form, d.ai_image_min, d.character?.name);
  const scene = (i: number, patch: Partial<ScenePlanForm['scenes'][number]>) =>
    set({ ...form, scenes: form.scenes.map((x, k) => (k === i ? { ...x, ...patch } : x)) });
  const n = form.scenes.length;
  return (
    <View className="gap-3">
      <Cols>
        <F label="Style bible — phong cách chung (nối vào mọi prompt)" className="flex-[2]">
          <Input {...area(2)} value={form.look} onChangeText={(t) => set({ ...form, look: t })} testID="sp-look" />
        </F>
        <F label="Bảng màu" className="flex-1"><Input value={form.palette} onChangeText={(t) => set({ ...form, palette: t })} /></F>
      </Cols>
      {form.scenes.map((x, i) => {
        const orig = d.scene_plan?.scenes.find((o) => o.id === x.id);
        const img = orig?.image && x.visual_type === 'ai_image' ? orig.image : null;
        const redraw = redraws(x, orig);
        return (
          <Box key={i}>
            <View className="gap-3 md:flex-row">
              <View className="w-24 gap-1">
                <View className="aspect-[9/16] w-24 items-center justify-center overflow-hidden rounded-md bg-slate-100 dark:bg-slate-950">
                  {img ? <Image source={{ uri: fileUrl(d.card.id, img, d.files_v) }} accessibilityLabel={x.id} className="h-full w-full" resizeMode="cover" />
                    : <Text className="p-1 text-center text-[10px] text-slate-400">{x.visual_type === 'text_card' ? 'Thẻ chữ' : 'Chưa có ảnh'}</Text>}
                </View>
                <Text className={`text-center text-[10px] ${redraw ? 'text-amber-600 dark:text-amber-400' : 'text-slate-400'}`}>
                  {redraw ? '↻ sẽ vẽ lại' : x.visual_type === 'ai_image' ? 'giữ ảnh' : ''}
                </Text>
              </View>
              <View className="min-w-0 flex-1 gap-2">
                <Row>
                  <Input value={x.id} onChangeText={(t) => scene(i, { id: t })} className="w-20 font-mono" accessibilityLabel={`Mã cảnh ${i + 1}`} />
                  <View className="w-32"><Select value={x.visual_type} options={opts(VISUAL)} onChange={(v) => scene(i, { visual_type: v })} label="Loại cảnh" /></View>
                  <View className="w-32"><Select value={x.section_id} options={sections} onChange={(v) => scene(i, { section_id: v })} label="Đoạn kịch bản" /></View>
                  <Text className="text-[11px] text-slate-500">{duration(x.start_s)}–{duration(x.end_s)}</Text>
                  <View className="flex-1" />
                  <Moves i={i} n={n} keepOne label={`cảnh ${x.id}`} on={(op) => set({ ...form, scenes: moveItem(form.scenes, op, i, undefined, true) })} />
                </Row>
                <F label="Mô tả (người xem thấy gì)"><Input {...area(2)} value={x.description} onChangeText={(t) => scene(i, { description: t })} /></F>
                <F label="Prompt tạo ảnh (bối cảnh, hành động, góc máy, ánh sáng · nhân vật: bắt đầu bằng tên, vd “An, …”)">
                  <Input {...area(3)} value={x.prompt} onChangeText={(t) => scene(i, { prompt: t })} testID={`sp-prompt-${i}`} />
                </F>
                <Cols>
                  <F label="Góc máy" className="flex-1"><Input value={x.camera} onChangeText={(t) => scene(i, { camera: t })} /></F>
                  <F label="Chuyển động" className="flex-1"><Select value={x.motion} options={opts(MOTION)} onChange={(v) => scene(i, { motion: v })} label="Chuyển động" /></F>
                  <F label="Chữ nổi bật (phẩy)" className="flex-1"><Input value={x.highlight_words} onChangeText={(t) => scene(i, { highlight_words: t })} /></F>
                </Cols>
              </View>
            </View>
          </Box>
        );
      })}
      <Row>
        <Button small icon={Plus} label="Thêm cảnh" onPress={() => set({ ...form, scenes: addScene(form.scenes) })} />
        <Text className={`text-xs ${sum.low ? 'text-amber-600 dark:text-amber-400' : 'text-slate-500'}`}>{sum.text}</Text>
      </Row>
    </View>
  );
}

// ------------------------------------------------------------------------------------------------- Brief
export function BriefFields({ form, set }: { form: BriefForm; set: (f: BriefForm) => void }) {
  const p = (k: keyof BriefForm) => (t: string) => set({ ...form, [k]: t });
  return (
    <View className="gap-3">
      <F label="Chủ đề"><Input value={form.topic} onChangeText={p('topic')} testID="br-topic" /></F>
      <Cols>
        <F label="Đối tượng" className="flex-[3]"><Input value={form.audience} onChangeText={p('audience')} /></F>
        <F label="Độ dài (giây, 15–180)" className="flex-1"><Input value={form.duration_s} onChangeText={p('duration_s')} keyboardType="number-pad" /></F>
      </Cols>
      <F label="Nền tảng">
        <Row>
          {Object.entries(BRIEF_PLATFORMS).map(([k, v]) => (
            <Checkbox key={k} checked={form.platforms.includes(k)}
              onChange={(on) => set({ ...form, platforms: on ? [...form.platforms, k] : form.platforms.filter((x) => x !== k) })}>
              <Text className="text-sm text-slate-700 dark:text-slate-200">{v}</Text>
            </Checkbox>
          ))}
        </Row>
      </F>
      <F label="Mục tiêu (người xem làm / cảm thấy gì ở cuối)"><Input value={form.goal} onChangeText={p('goal')} /></F>
      <F label="Giọng điệu"><Input value={form.tone} onChangeText={p('tone')} /></F>
      <F label="Ràng buộc (mỗi dòng 1 ý)"><Input {...area(3)} value={form.constraints} onChangeText={p('constraints')} /></F>
      <F label="Link tham khảo (mỗi dòng 1 link http(s))"><Input {...area(2)} value={form.reference_urls} onChangeText={p('reference_urls')} /></F>
      <Warn text="Đổi brief = mọi bước sau làm lại (Research → Caption)." />
    </View>
  );
}

// ------------------------------------------------------------------------------------------------- Research
export function ResearchFields({ d, form, set }: { d: JobDetail; form: ResearchForm; set: (f: ResearchForm) => void }) {
  const used = usedFacts(d.script);
  const fact = (i: number, patch: Partial<ResearchForm['facts'][number]>) => set({ ...form, facts: form.facts.map((x, k) => (k === i ? { ...x, ...patch } : x)) });
  const avoid = (i: number, patch: Partial<ResearchForm['avoid'][number]>) => set({ ...form, avoid: form.avoid.map((x, k) => (k === i ? { ...x, ...patch } : x)) });
  return (
    <View className="gap-3">
      <Text className="text-xs text-slate-500">{form.facts.length} fact (cần ≥ 3) · góc của research giữ nguyên · mọi số liệu trên video phải lấy từ đây.</Text>
      {form.facts.map((x, i) => (
        <Box key={i}>
          <Row>
            <Input value={x.id} onChangeText={(t) => fact(i, { id: t })} className="w-20 font-mono" accessibilityLabel={`Mã fact ${i + 1}`} />
            <View className="w-48"><Select value={x.evidence} options={opts(EVIDENCE)} onChange={(v) => fact(i, { evidence: v })} label="Loại bằng chứng" /></View>
            {used.has(x.id) ? <Text className="text-[11px] text-amber-600 dark:text-amber-400">kịch bản đang dùng</Text> : null}
            <View className="flex-1" />
            <Moves i={i} n={form.facts.length} label={`fact ${x.id}`} on={(op) => set({ ...form, facts: moveItem(form.facts, op, i) })} />
          </Row>
          <F label="Nội dung nói trên video"><Input {...area(2)} value={x.claim_vi} onChangeText={(t) => fact(i, { claim_vi: t })} /></F>
          <Cols>
            <F label="Chi tiết" className="flex-1"><Input {...area(2)} value={x.detail} onChangeText={(t) => fact(i, { detail: t })} /></F>
            <F label="Không được nói quá (caveat)" className="flex-1"><Input {...area(2)} value={x.caveats} onChangeText={(t) => fact(i, { caveats: t })} /></F>
          </Cols>
          <Cols>
            <F label="Nguồn (trích dẫn)" className="flex-[2]"><Input value={x.citation} onChangeText={(t) => fact(i, { citation: t })} /></F>
            <F label="Link nguồn (http/https)" className="flex-[3]"><Input value={x.url} onChangeText={(t) => fact(i, { url: t })} keyboardType="url" autoCapitalize="none" /></F>
            <F label="Cỡ mẫu" className="flex-1"><Input value={x.sample_size} onChangeText={(t) => fact(i, { sample_size: t })} keyboardType="number-pad" /></F>
          </Cols>
          <Cols>
            <F label="Con số (phẩy)" className="flex-1"><Input value={x.numbers} onChangeText={(t) => fact(i, { numbers: t })} /></F>
            <F label="Hợp đoạn" className="flex-1">
              <Row>
                {FIT.map((k) => (
                  <Checkbox key={k} checked={x.fit.includes(k)} onChange={(on) => fact(i, { fit: on ? [...x.fit, k] : x.fit.filter((y) => y !== k) })}>
                    <Text className="text-xs text-slate-500">{k}</Text>
                  </Checkbox>
                ))}
              </Row>
            </F>
          </Cols>
        </Box>
      ))}
      <View className="flex-row"><Button small icon={Plus} label="Thêm fact" onPress={() => set({ ...form, facts: moveItem(form.facts, 'add', 0, blankFact) })} /></View>
      <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Không được nói</Text>
      {form.avoid.map((x, i) => (
        <View key={i} className="gap-2 md:flex-row md:items-center">
          <Input className="md:flex-1" value={x.claim} onChangeText={(t) => avoid(i, { claim: t })} placeholder="Câu sai / dễ hiểu nhầm" />
          <Input className="md:flex-1" value={x.reason} onChangeText={(t) => avoid(i, { reason: t })} placeholder="Vì sao" />
          <Moves i={i} n={form.avoid.length} label={`điều cần tránh ${i + 1}`} on={(op) => set({ ...form, avoid: moveItem(form.avoid, op, i) })} />
        </View>
      ))}
      <View className="flex-row">
        <Button small icon={Plus} label="Thêm điều cần tránh" onPress={() => set({ ...form, avoid: [...form.avoid, { claim: '', reason: '' }] })} />
      </View>
      <Warn text="Đổi research = Góc video → Caption làm lại." />
    </View>
  );
}

// ------------------------------------------------------------------------------------------------- Góc video
export function ProposalFields({ form, set }: { form: ProposalForm; set: (f: ProposalForm) => void }) {
  const c = (i: number, patch: Partial<ProposalForm['concepts'][number]>) => set({ ...form, concepts: form.concepts.map((x, k) => (k === i ? { ...x, ...patch } : x)) });
  return (
    <View className="gap-3">
      {form.concepts.map((x, i) => (
        <Box key={i} on={x.id === form.selected}>
          <Row>
            <View className="w-40"><Radio checked={x.id === form.selected} onPress={() => set({ ...form, selected: x.id })} title="Dùng góc này" /></View>
            <Input value={x.id} onChangeText={(t) => c(i, { id: t })} className="w-16 font-mono" accessibilityLabel={`Mã góc ${i + 1}`} />
            <Input value={x.title} onChangeText={(t) => c(i, { title: t })} placeholder="Tên góc" className="min-w-48 flex-1" />
            <Moves i={i} n={form.concepts.length} label={`góc ${x.id}`} on={(op) => set({ ...form, concepts: moveItem(form.concepts, op, i) })} />
          </Row>
          <F label="Hook (câu mở đầu)"><Input {...area(2)} value={x.hook} onChangeText={(t) => c(i, { hook: t })} /></F>
          <F label="Fact dùng (phẩy)"><Input value={x.fact_ids} onChangeText={(t) => c(i, { fact_ids: t })} /></F>
        </Box>
      ))}
      <View className="flex-row"><Button small icon={Plus} label="Thêm góc" onPress={() => set({ ...form, concepts: moveItem(form.concepts, 'add', 0, blankConcept) })} /></View>
      <View className="flex-row flex-wrap gap-2">
        {Object.entries(PLAN_FIELDS).map(([k, v]) => (
          <F key={k} label={`Kế hoạch · ${v}`} className="min-w-64 flex-1">
            <Input value={form.plan[k] ?? ''} onChangeText={(t) => set({ ...form, plan: { ...form.plan, [k]: t } })} />
          </F>
        ))}
      </View>
      <Warn text="Đổi góc / hook = Kịch bản → Caption làm lại." />
    </View>
  );
}

// ------------------------------------------------------------------------------------------------- Caption
export function CaptionFields({ form, set }: { form: string; set: (f: string) => void }) {
  return (
    <F label={`Caption (Markdown) · ${captionStats(form)}`}
      hint='TikTok ≤ 2200 ký tự · Reels ≤ 2200 · Shorts: tiêu đề ≤ 100. Giữ checklist "nhãn nội dung AI" + nguồn nhạc trước khi đăng.'>
      <Input {...area(18)} value={form} onChangeText={set} className="font-mono text-xs" testID="cap-text" />
    </F>
  );
}
