// Sửa tay một bước (docs/STEP-EDIT-PLAN.md E3–E5; ScriptEditor.js, ScenePlanEditor.js, MoreEditors.js of the old UI) as
// data: artifact → form state (what the inputs hold, lists as text) → artifact to save; add / remove / move a list item;
// syllables → seconds; the dry-run answer in words. The editors (components/jobs/editors) only draw these.
import type { StepCheck } from '@/api/types';

import { duration, safeUrl, stageLabel } from './format';

const lines = (v: string) => v.split('\n').map((x) => x.trim()).filter(Boolean);
const commas = (v: string) => v.split(',').map((x) => x.trim()).filter(Boolean);
const str = (v: unknown) => (typeof v === 'string' ? v : v == null ? '' : String(v));
const arr = <T>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);
type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : {});

/** the stages with a hand editor, and the label of their save button */
export const EDITABLE: Record<string, string> = {
  intake: 'Lưu brief…', research: 'Lưu research…', proposal: 'Lưu góc video…', script: 'Lưu kịch bản…', scene_plan: 'Lưu cảnh…', package: 'Lưu caption…',
};

export type ListOp = 'up' | 'down' | 'del' | 'add';

/** move / remove an item (add is the caller's: it knows the blank item) */
export function moveItem<T>(a: T[], op: ListOp, i: number, blank?: (a: T[]) => T, keepOne = false): T[] {
  const s = [...a];
  if (op === 'up' && i > 0) [s[i - 1], s[i]] = [s[i]!, s[i - 1]!];
  else if (op === 'down' && i < s.length - 1) [s[i + 1], s[i]] = [s[i]!, s[i + 1]!];
  else if (op === 'del' && (!keepOne || s.length > 1)) s.splice(i, 1);
  else if (op === 'add' && blank) s.push(blank(s));
  return s;
}

const nextId = (taken: string[], make: (k: number) => string, from: number) => {
  let k = from;
  while (taken.includes(make(k))) k += 1;
  return make(k);
};
const pad2 = (k: number) => String(k).padStart(2, '0');

// ------------------------------------------------------------------------------------------------- Kịch bản
export const KINDS: Record<string, string> = { hook: 'Hook', curiosity: 'Gợi tò mò', value: 'Nội dung', open_loop: 'Mở vòng', cta: 'Kêu gọi' };

/** same rule as studio/script_timing.count_syllables: words of letters / digits, [tags] ignored */
export const syllables = (t: string | null | undefined) => ((t ?? '').replace(/\[[^\]]*\]/g, ' ').match(/[0-9A-Za-zÀ-ỹĐđ]+/gu) ?? []).length;
export const seconds = (t: string | null | undefined, rate?: number | null) => syllables(t) / (rate || 4.75);

export interface SectionForm {
  id: string; kind: string; curiosity_beat: boolean; narration: string; subtitle_text: string; on_screen_text: string; sources: string;
  start_s: number; end_s: number;
}
export interface ScriptForm { title: string; voice_direction: string; sections: SectionForm[] }

export function scriptForm(s: unknown): ScriptForm {
  const o = obj(s);
  return {
    title: str(o.title), voice_direction: str(o.voice_direction),
    sections: arr<Obj>(o.sections).map((x) => ({
      id: str(x.id), kind: str(x.kind) || 'value', curiosity_beat: !!x.curiosity_beat, narration: str(x.narration),
      subtitle_text: x.subtitle_text && x.subtitle_text !== x.narration ? str(x.subtitle_text) : '', on_screen_text: str(x.on_screen_text),
      sources: arr<string>(x.sources).join(', '), start_s: Number(x.start_s ?? 0), end_s: Number(x.end_s ?? 1),
    })),
  };
}

/** form → script.json (timings come back from job fill on the server) */
export function scriptOf(f: ScriptForm, base: unknown): Obj {
  const sections = f.sections.map((x) => {
    const sec: Obj = { id: x.id.trim(), kind: x.kind || 'value', start_s: Number(x.start_s) || 0, end_s: Number(x.end_s) || 1, narration: x.narration.trim() };
    if (x.on_screen_text.trim()) sec.on_screen_text = x.on_screen_text.trim();
    if (x.subtitle_text.trim()) sec.subtitle_text = x.subtitle_text.trim();
    if (x.curiosity_beat) sec.curiosity_beat = true;
    const src = commas(x.sources);
    if (src.length) sec.sources = src;
    return sec;
  });
  const out: Obj = { ...obj(base), title: f.title.trim(), sections };
  if (f.voice_direction.trim()) out.voice_direction = f.voice_direction.trim(); else delete out.voice_direction;
  return out;
}

/** + Thêm đoạn: v<k>, before the closing call to action */
export function addSection(s: SectionForm[]): SectionForm[] {
  const id = nextId(s.map((x) => x.id), (k) => `v${k}`, s.length + 1);
  const blank: SectionForm = { id, kind: 'value', curiosity_beat: false, narration: '', subtitle_text: '', on_screen_text: '', sources: '', start_s: 0, end_s: 1 };
  const at = s.length && s[s.length - 1]!.kind === 'cta' ? s.length - 1 : s.length;
  return [...s.slice(0, at), blank, ...s.slice(at)];
}

/** "Tổng ≈ 0:58 đọc / mục tiêu 1:00 (-2s) · 7 đoạn" + whether it is off by more than 15 % */
export function scriptTotals(f: ScriptForm, rate?: number | null, target?: number | null): { text: string; off: boolean } {
  const sec = f.sections.reduce((a, x) => a + seconds(x.narration, rate), 0);
  const off = target ? sec - target : 0;
  return {
    text: `Tổng ≈ ${duration(sec)} đọc${target ? ` / mục tiêu ${duration(target)} (${off >= 0 ? '+' : ''}${Math.round(off)}s)` : ''} · ${f.sections.length} đoạn`,
    off: !!target && Math.abs(off) > target * 0.15,
  };
}

// ------------------------------------------------------------------------------------------------- Cảnh
export const VISUAL: Record<string, string> = { ai_image: 'Ảnh AI', text_card: 'Thẻ chữ', stock_image: 'Ảnh stock', stock_video: 'Video stock', ai_video: 'Video AI' };
export const MOTION: Record<string, string> = { none: 'Đứng yên', zoom_in: 'Zoom vào', zoom_out: 'Zoom ra', pan_left: 'Lia trái', pan_right: 'Lia phải' };

export const usesCharacter = (prompt: string | null | undefined, name: string | null | undefined) =>
  !!name && new RegExp(`(^|[\\s("'])${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')},`).test(prompt ?? '');

export interface SceneForm {
  id: string; visual_type: string; section_id: string; description: string; prompt: string; camera: string; motion: string;
  highlight_words: string; start_s: number; end_s: number;
}
export interface ScenePlanForm { look: string; palette: string; scenes: SceneForm[] }

export function scenePlanForm(p: unknown): ScenePlanForm {
  const o = obj(p);
  const sb = obj(o.style_bible);
  return {
    look: str(sb.look), palette: str(sb.palette),
    scenes: arr<Obj>(o.scenes).map((x) => ({
      id: str(x.id), visual_type: str(x.visual_type) || 'ai_image', section_id: str(x.section_id), description: str(x.description),
      prompt: str(x.prompt), camera: str(x.camera), motion: str(x.motion) || 'none', highlight_words: arr<string>(x.highlight_words).join(', '),
      start_s: Number(x.start_s ?? 0), end_s: Number(x.end_s ?? 1),
    })),
  };
}

/** form → scene_plan.json (the API's extra "image" field is never sent; timings come back from job fill) */
export function scenePlanOf(f: ScenePlanForm, base: unknown): Obj {
  const scenes = f.scenes.map((x) => {
    const sc: Obj = { id: x.id.trim(), section_id: x.section_id, start_s: Number(x.start_s) || 0, end_s: Number(x.end_s) || 1,
      visual_type: x.visual_type || 'ai_image', description: x.description.trim() };
    if (x.prompt.trim()) sc.prompt = x.prompt.trim();
    if (x.camera.trim()) sc.camera = x.camera.trim();
    if (x.motion && x.motion !== 'none') sc.motion = x.motion;
    const words = commas(x.highlight_words);
    if (words.length) sc.highlight_words = words;
    return sc;
  });
  const sb: Obj = { ...obj(obj(base).style_bible), look: f.look.trim() };
  if (f.palette.trim()) sb.palette = f.palette.trim(); else delete sb.palette;
  return { style_bible: sb, scenes };
}

export function addScene(s: SceneForm[]): SceneForm[] {
  const id = nextId(s.map((x) => x.id), (k) => `s${pad2(k)}`, s.length + 1);
  return [...s, { id, visual_type: 'ai_image', section_id: s[s.length - 1]?.section_id ?? '', description: '', prompt: '', camera: '', motion: 'none',
    highlight_words: '', start_s: 0, end_s: 1 }];
}

/** "12 cảnh · ảnh AI 8/12 (cần ≥ 8) · có An: 5/8" + whether AI pictures are below the line's minimum share */
export function sceneSummary(f: ScenePlanForm, minShare?: number | null, character?: string | null): { text: string; low: boolean } {
  const n = f.scenes.length;
  const ai = f.scenes.filter((x) => x.visual_type === 'ai_image');
  const need = Math.ceil(n * (minShare ?? 0.6));
  const withChar = character ? ai.filter((x) => usesCharacter(x.prompt, character)).length : 0;
  return { text: `${n} cảnh · ảnh AI ${ai.length}/${n} (cần ≥ ${need})${character ? ` · có ${character}: ${withChar}/${ai.length}` : ''}`, low: ai.length < need };
}

/** an AI picture whose type / prompt changed is drawn again on save (studio/invalidate.image_changes) */
export function redraws(x: SceneForm, orig: { visual_type?: string; prompt?: string } | undefined): boolean {
  return x.visual_type === 'ai_image' && (!orig || orig.visual_type !== x.visual_type || (orig.prompt ?? '').trim() !== x.prompt.trim());
}

// ------------------------------------------------------------------------------------------------- Brief
export const BRIEF_PLATFORMS: Record<string, string> = { tiktok: 'TikTok', reels: 'Facebook / Instagram Reels', shorts: 'YouTube Shorts' };

export interface BriefForm {
  topic: string; audience: string; duration_s: string; platforms: string[]; goal: string; tone: string; constraints: string; reference_urls: string;
}

export function briefForm(b: unknown): BriefForm {
  const o = obj(b);
  return {
    topic: str(o.topic), audience: str(o.audience), duration_s: str(o.duration_s || 60), platforms: arr<string>(o.platforms), goal: str(o.goal),
    tone: str(o.tone), constraints: arr<string>(o.constraints).join('\n'), reference_urls: arr<string>(o.reference_urls).join('\n'),
  };
}

export function briefOf(f: BriefForm, base: unknown): Obj {
  const out: Obj = { ...obj(base), topic: f.topic.trim(), audience: f.audience.trim(), duration_s: Math.round(Number(f.duration_s) || 60),
    platforms: f.platforms, goal: f.goal.trim() };
  if (f.tone.trim()) out.tone = f.tone.trim(); else delete out.tone;
  const cons = lines(f.constraints);
  if (cons.length) out.constraints = cons; else delete out.constraints;
  const urls = lines(f.reference_urls).filter((u) => safeUrl(u));
  if (urls.length) out.reference_urls = urls; else delete out.reference_urls;
  return out;
}

// ------------------------------------------------------------------------------------------------- Research
export const EVIDENCE: Record<string, string> = {
  guideline: 'Khuyến nghị (WHO…)', review: 'Tổng quan', rct: 'Thử nghiệm RCT', lab_experiment: 'Thí nghiệm', cohort: 'Nghiên cứu theo dõi', animal: 'Trên động vật',
};
export const FIT = ['hook', 'curiosity', 'value', 'open_loop', 'cta'];

export interface FactForm {
  id: string; evidence: string; claim_vi: string; detail: string; caveats: string; citation: string; url: string; sample_size: string;
  numbers: string; fit: string[]; extra: string[];
}
export interface ResearchForm { facts: FactForm[]; avoid: { claim: string; reason: string }[] }

export function researchForm(r: unknown): ResearchForm {
  const o = obj(r);
  return {
    facts: arr<Obj>(o.facts).map((x) => {
      const src = obj(x.source);
      return {
        id: str(x.id), evidence: str(x.evidence) || 'review', claim_vi: str(x.claim_vi), detail: str(x.detail), caveats: str(x.caveats),
        citation: str(src.citation), url: safeUrl(src.url), sample_size: x.sample_size ? str(x.sample_size) : '', numbers: arr<string>(x.numbers).join(', '),
        fit: arr<string>(x.fit), extra: arr<string>(src.extra_urls),
      };
    }),
    avoid: arr<Obj>(o.avoid).map((x) => ({ claim: str(x.claim), reason: str(x.reason) })),
  };
}

export function researchOf(f: ResearchForm, base: unknown): Obj {
  const facts = f.facts.map((x) => {
    const source: Obj = { citation: x.citation.trim(), url: x.url.trim() };
    if (x.extra.length) source.extra_urls = x.extra;
    const fact: Obj = { id: x.id.trim(), claim_vi: x.claim_vi.trim(), evidence: x.evidence, caveats: x.caveats.trim(), source };
    if (x.detail.trim()) fact.detail = x.detail.trim();
    if (commas(x.numbers).length) fact.numbers = commas(x.numbers);
    if (Number(x.sample_size) >= 1) fact.sample_size = Math.round(Number(x.sample_size));
    if (x.fit.length) fact.fit = x.fit;
    return fact;
  });
  return { ...obj(base), facts, avoid: f.avoid.map((x) => ({ claim: x.claim.trim(), reason: x.reason.trim() })) };
}

export const blankFact = (a: FactForm[]): FactForm => ({
  id: nextId(a.map((x) => x.id), (k) => `f${pad2(k)}`, a.length + 1), evidence: 'review', claim_vi: '', detail: '', caveats: '', citation: '', url: '',
  sample_size: '', numbers: '', fit: [], extra: [],
});

/** facts the script cites (a fact in use is marked in the editor) */
export function usedFacts(script: unknown): Set<string> {
  const ids = new Set<string>();
  arr<Obj>(obj(script).sections).forEach((s) => arr<string>(s.sources).forEach((x) => ids.add(x)));
  return ids;
}

// ------------------------------------------------------------------------------------------------- Góc video
export const PLAN_FIELDS: Record<string, string> = { voice: 'Giọng đọc', visuals: 'Hình ảnh', music: 'Nhạc', subtitles: 'Phụ đề', compose: 'Dựng' };

export interface ConceptForm { id: string; title: string; hook: string; fact_ids: string }
export interface ProposalForm { concepts: ConceptForm[]; selected: string; plan: Record<string, string> }

export function proposalForm(p: unknown): ProposalForm {
  const o = obj(p);
  const plan = obj(o.production_plan);
  return {
    concepts: arr<Obj>(o.concept_options).map((x) => ({ id: str(x.id), title: str(x.title), hook: str(x.hook), fact_ids: arr<string>(x.fact_ids).join(', ') })),
    selected: str(o.selected_concept),
    plan: Object.fromEntries(Object.keys(PLAN_FIELDS).map((k) => [k, str(plan[k])])),
  };
}

export function proposalOf(f: ProposalForm, base: unknown): Obj {
  const b = obj(base);
  const concept_options = f.concepts.map((x) => {
    const c: Obj = { id: x.id.trim(), title: x.title.trim(), hook: x.hook.trim() };
    if (commas(x.fact_ids).length) c.fact_ids = commas(x.fact_ids);
    return c;
  });
  const plan: Obj = { ...obj(b.production_plan) };
  Object.keys(PLAN_FIELDS).forEach((k) => { plan[k] = (f.plan[k] ?? '').trim(); });
  const sel = f.selected || str(b.selected_concept) || str(concept_options[0]?.id);
  return { ...b, concept_options, selected_concept: sel, production_plan: plan };
}

export const blankConcept = (a: ConceptForm[]): ConceptForm => ({ id: nextId(a.map((x) => x.id), (k) => `a${k}`, a.length), title: '', hook: '', fact_ids: '' });

// ------------------------------------------------------------------------------------------------- Caption
export const captionStats = (t: string) => `${t.length} ký tự · ${(t.match(/#[^\s#]+/g) ?? []).length} hashtag`;

// ------------------------------------------------------------------------------------------------- all editors
export type StepForm = ScriptForm | ScenePlanForm | BriefForm | ResearchForm | ProposalForm | string;

export function formOf(stage: string, artifact: unknown): StepForm {
  switch (stage) {
    case 'intake': return briefForm(artifact);
    case 'research': return researchForm(artifact);
    case 'proposal': return proposalForm(artifact);
    case 'script': return scriptForm(artifact);
    case 'scene_plan': return scenePlanForm(artifact);
    default: return str(artifact);
  }
}

export function artifactFrom(stage: string, form: StepForm, base: unknown): Obj | string {
  switch (stage) {
    case 'intake': return briefOf(form as BriefForm, base);
    case 'research': return researchOf(form as ResearchForm, base);
    case 'proposal': return proposalOf(form as ProposalForm, base);
    case 'script': return scriptOf(form as ScriptForm, base);
    case 'scene_plan': return scenePlanOf(form as ScenePlanForm, base);
    default: return form as string;
  }
}

/** the API adds "image" to every scene (thumbnails): never part of what is saved or compared */
export function strip(stage: string, a: unknown): unknown {
  if (stage !== 'scene_plan' || !a) return a;
  const o = obj(a);
  return { ...o, scenes: arr<Obj>(o.scenes).map(({ image: _image, ...x }) => x) };
}

/** what is in the editor differs from the saved artifact (same normalisation on both sides) */
export const isDirty = (stage: string, form: StepForm, saved: unknown) =>
  JSON.stringify(artifactFrom(stage, form, strip(stage, saved))) !== JSON.stringify(artifactFrom(stage, formOf(stage, strip(stage, saved)), strip(stage, saved)));

/** the dry-run answer (PUT …?dry_run) → what saving does, in words (confirm box + result area) */
export function impactLines(r: StepCheck | null | undefined): string[] {
  const imp = r?.impact ?? {};
  const out: string[] = [];
  if (imp.draft) out.push(`Job đã phát hành → mở bản nháp v${imp.draft_v} (bản phát hành v${imp.release} giữ nguyên).`);
  if ((imp.reset ?? []).length) out.push(`Sẽ thành "chưa làm": ${imp.reset!.map((x) => x.label).join(', ')}.`);
  if (imp.voice_sections) {
    out.push(imp.voice_sections.length ? `Giọng đọc làm lại ${imp.voice_sections.length} đoạn: ${imp.voice_sections.join(', ')} (đoạn khác giữ).`
      : 'Không đổi lời đọc → giọng đọc giữ nguyên.');
  } else if (imp.image_scenes) {
    out.push(imp.image_scenes.length ? `Ảnh vẽ lại ${imp.image_scenes.length} cảnh: ${imp.image_scenes.join(', ')} (~5 phút/ảnh; cảnh khác giữ ảnh).`
      : 'Không đổi prompt / loại cảnh → ảnh giữ nguyên.');
  } else if ((imp.media ?? []).some((m) => m.startsWith('assets/'))) {
    out.push(`Làm lại: ${imp.media!.filter((m) => m.startsWith('assets/')).join(', ')}.`);
  }
  if (imp.change === 'text') out.push(`Cùng các đoạn như cũ → ${stageLabel('scene_plan')} + ảnh giữ nguyên.`);
  if (imp.change === 'motion') out.push('Chỉ đổi mô tả / góc máy / chuyển động / chữ nổi bật → giọng · ảnh · nhạc giữ nguyên, chỉ dựng + render lại.');
  if ((imp.media ?? []).includes('final.mp4')) out.push('Video cũ (final.mp4) chuyển vào lịch sử; render lại sau khi làm xong giọng.');
  const qa = r?.qa;
  if (qa) {
    out.push(`QA kịch bản: ${qa.score ?? '?'}/100 ${qa.passed ? '✔ đạt' : `✘ chưa đạt (cần ≥ ${qa.min_score ?? 85})`}${(qa.issues ?? []).length ? ` — ${qa.issues!.slice(0, 3).join(' · ')}` : ''}`);
  }
  return out;
}

/** toast after a save */
export function savedText(stage: string, out: StepCheck): string {
  const voices = out.impact?.voice_sections;
  const next = out.impact?.reset?.[0]?.stage;
  return `Đã lưu ${stageLabel(stage)}${voices ? ` — giọng đọc cần làm lại ${voices.length} đoạn` : ''}. Bước tiếp theo: ${next ? stageLabel(next) : 'không còn'}.`;
}

/** confirm text of "Khôi phục" (impact of the step + the draft it opens) */
export function restoreText(vid: string, imp: { reset?: { label: string }[]; draft?: boolean; draft_v?: number | null } | null): string {
  const later = (imp?.reset ?? []).map((x) => x.label);
  return [`Phiên bản ${vid} thay cho bản hiện tại (bản hiện tại được giữ trong lịch sử).`,
    later.length ? `Các bước sau sẽ thành "chưa làm": ${later.join(', ')}.` : '',
    imp?.draft ? `Job đã phát hành → mở bản nháp v${imp.draft_v}.` : ''].filter(Boolean).join('\n');
}

/** the required fields of the old forms (HTML required / pattern) → the first problem in words, or null */
export function checkForm(stage: string, form: StepForm): string | null {
  const empty = (v: string) => !v.trim();
  switch (stage) {
    case 'intake': {
      const f = form as BriefForm;
      const s = Number(f.duration_s);
      if (f.topic.trim().length < 3) return 'Chủ đề cần ít nhất 3 ký tự.';
      if (f.audience.trim().length < 3) return 'Đối tượng cần ít nhất 3 ký tự.';
      if (!(s >= 15 && s <= 180)) return 'Độ dài phải từ 15 đến 180 giây.';
      return empty(f.goal) ? 'Chưa ghi mục tiêu.' : null;
    }
    case 'research': {
      const f = form as ResearchForm;
      for (const x of f.facts) {
        if (!/^f[0-9]{2}$/.test(x.id.trim())) return `Mã fact “${x.id}” phải dạng f01.`;
        if (empty(x.claim_vi) || empty(x.caveats) || empty(x.citation)) return `Fact ${x.id}: cần nội dung, caveat và nguồn.`;
        if (!/^https?:\/\/.+/.test(x.url.trim())) return `Fact ${x.id}: link nguồn phải là http(s)://…`;
      }
      return f.avoid.some((x) => empty(x.claim) || empty(x.reason)) ? 'Mỗi điều cần tránh cần câu + lý do.' : null;
    }
    case 'proposal': {
      const f = form as ProposalForm;
      if (f.concepts.some((x) => empty(x.id) || empty(x.title) || empty(x.hook))) return 'Mỗi góc cần mã, tên và hook.';
      return Object.keys(PLAN_FIELDS).some((k) => empty(f.plan[k] ?? '')) ? 'Điền đủ các ô Kế hoạch.' : null;
    }
    case 'script': {
      const f = form as ScriptForm;
      if (empty(f.title)) return 'Chưa có tiêu đề.';
      for (const x of f.sections) {
        if (!/^[a-z0-9_-]+$/.test(x.id.trim())) return `Mã đoạn “${x.id}”: chữ thường, số, _ -.`;
        if (empty(x.narration)) return `Đoạn ${x.id}: chưa có lời đọc.`;
      }
      return null;
    }
    case 'scene_plan': {
      const f = form as ScenePlanForm;
      if (empty(f.look)) return 'Chưa có style bible.';
      for (const x of f.scenes) {
        if (!/^s[0-9]{2,3}$/.test(x.id.trim())) return `Mã cảnh “${x.id}” phải dạng s01 (truyện dài: tới s999).`;
        if (empty(x.description)) return `Cảnh ${x.id}: chưa có mô tả.`;
      }
      return null;
    }
    default:
      return empty(form as string) ? 'Caption trống.' : null;
  }
}
