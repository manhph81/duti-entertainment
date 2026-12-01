// Engine + model picker as data (EnginePicker.js of the old UI, docs/ENGINE-PLAN.md): [Engine] then either [Claude model]
// or [Nguồn → Model] (Ollama of this machine / each API account of local-ai-agent), models grouped by how well they fit
// the step (mirror of studio/model_fit.fit).
import type { EngineCatalog, EngineModel } from '@/api/types';
import type { Option } from '@/components/ui/Fields';

export const ENGINE_LABEL: Record<string, string> = { claude: 'Claude', local: 'Local-AI', chat: 'Agent chat' };
const STEP_NAME: Record<string, string> = { intake: 'Brief', research: 'Research', proposal: 'Góc video', script: 'Kịch bản', scene_plan: 'Cảnh', package: 'Caption' };

export type Fit = 'recommended' | 'ok' | 'avoid';
export const GROUP: Record<Fit, string> = { recommended: '✓ Nên dùng', ok: '◐ Dùng được', avoid: '✗ Không nên' };
const FIT_ICON: Record<Fit, string> = { recommended: '✓', ok: '◐', avoid: '✗' };
/** OpenRouter `:free` models: grouped on top like local-ai-agent's picker (ADR-0058) */
export const FREE_GROUP = '🆓 Miễn phí — không tốn credit, có giới hạn request/ngày';
const isFree = (m: EngineModel) => (m.flags ?? []).includes('free');

type Sources = EngineCatalog['local']['sources'];
const sourcesOf = (cat: EngineCatalog | null | undefined): Sources => cat?.local?.sources ?? [];

/** the source a model belongs to ('' model = the first source) */
export function sourceOf(cat: EngineCatalog | null | undefined, model: string): string {
  const sources = sourcesOf(cat);
  if (!model) return sources[0]?.id ?? 'ollama';
  const hit = sources.find((s) => s.models.some((m) => m.id === model));
  if (hit) return hit.id;
  if (model.startsWith('api:')) return model.split(':')[1] ?? 'ollama';
  return sources[0]?.id ?? 'ollama';
}

/** stage '' = "mọi bước" → the hardest need (strong) */
const needOf = (cat: EngineCatalog | null | undefined, stage: string) => (stage && cat?.stage_need?.[stage]) || 'strong';

export function modelFit(m: EngineModel, need = 'strong'): [Fit, string] {
  if (m.avoid) return ['avoid', m.avoid];
  const strong: Record<string, [Fit, string]> = {
    strong: ['recommended', 'model mạnh: viết dài, giữ đúng JSON'], medium: ['ok', 'nhanh; có thể cần sửa / thử lại nhiều hơn'],
    small: ['avoid', 'model nhỏ hay sai JSON / QA kịch bản'],
  };
  const light: Record<string, [Fit, string]> = {
    strong: ['ok', 'chất lượng cao nhưng chậm / tốn hạn mức hơn'], medium: ['recommended', 'nhanh, đủ cho nội dung ngắn'],
    small: ['ok', 'nhỏ, nhanh — kiểm tra lại kết quả'],
  };
  return (need === 'strong' ? strong : light)[m.tier ?? ''] ?? ['ok', ''];
}

/** how many models of a source suit the step */
export function sourceStats(cat: EngineCatalog | null | undefined, s: Sources[number], stage = ''): Record<Fit, number> {
  const need = needOf(cat, stage);
  const n: Record<Fit, number> = { recommended: 0, ok: 0, avoid: 0 };
  s.models.forEach((m) => { if (!m.blocked) n[modelFit(m, need)[0]] += 1; });
  return n;
}

/** one model line, as local-ai-agent draws it: fit icon, [what it is for], name, then its quota / credit state */
function modelLabel(m: EngineModel, fit: Fit): string {
  const tags = (m.tags ?? []).length ? `[${m.tags!.join('] [')}] ` : '';
  return `${FIT_ICON[fit]} ${tags}${m.label}${(m.flags ?? []).includes('thử nghiệm') ? ' (thử nghiệm)' : ''}${m.note ? ` ${m.note}` : ''}`;
}

/** Nguồn list: Ollama first, then the sources with the most "nên dùng" models */
export function sourceOptions(cat: EngineCatalog | null | undefined, stage = ''): Option[] {
  const rows = sourcesOf(cat).map((s) => ({ s, n: sourceStats(cat, s, stage) }));
  rows.sort((a, b) => (a.s.id === 'ollama' ? -1 : b.s.id === 'ollama' ? 1 : 0)
    || (b.n.recommended - a.n.recommended) || (b.n.ok - a.n.ok) || a.s.label.localeCompare(b.s.label));
  return rows.map(({ s, n }) => {
    const free = s.models.filter((m) => isFree(m) && !m.blocked).length;
    const allBlocked = s.models.length > 0 && s.models.every((m) => m.blocked);
    const fits = n.recommended || n.ok ? `✓${n.recommended} · ◐${n.ok}` : allBlocked ? 'mọi model đang hết quota / hết credit' : 'không có model hợp bước này';
    return { value: s.id, label: `${s.label} — ${fits}${free ? ` · 🆓${free}` : ''}` };
  });
}

/** models of a source: 🆓 Miễn phí on top, then grouped Nên dùng / Dùng được / Không nên for the step; blocked ones
 * (⛔ out of day quota · 💳 out of credit) shown disabled — ADR-0058 */
export function modelOptions(cat: EngineCatalog | null | undefined, sourceId: string, value: string,
  { blank = 'Theo mặc định', stage = '' }: { blank?: string; stage?: string } = {}): Option[] {
  const models = sourcesOf(cat).find((s) => s.id === sourceId)?.models ?? [];
  const need = needOf(cat, stage);
  const forWhat = stage ? STEP_NAME[stage] ?? stage : 'mọi bước (theo bước khó nhất: Kịch bản / Cảnh)';
  const out: Option[] = [{ value: '', label: blank }];
  if (value && !models.some((m) => m.id === value)) out.push({ value, label: `${value} (không còn trong danh sách)` });
  const free = models.filter(isFree);
  free.forEach((m, i) => out.push({
    value: m.id, label: modelLabel(m, modelFit(m, need)[0]), disabled: !!m.blocked,
    group: i === 0 ? `${FREE_GROUP} (${free.length})` : undefined,
  }));
  const groups: Record<Fit, EngineModel[]> = { recommended: [], ok: [], avoid: [] };
  models.filter((m) => !isFree(m)).forEach((m) => groups[modelFit(m, need)[0]].push(m));
  (Object.keys(groups) as Fit[]).forEach((g) => groups[g].forEach((m, i) => out.push({
    value: m.id,
    label: modelLabel(m, g),
    group: i === 0 ? `${GROUP[g]} cho ${forWhat} (${groups[g].length})` : undefined,
    disabled: !!m.blocked,
  })));
  return out;
}

/** one line under the picker: is the chosen model a good fit for this step? */
export function fitHint(cat: EngineCatalog | null | undefined, model: string, stage = ''): { fit: Fit; text: string } | null {
  if (!model) return null;
  const m = sourcesOf(cat).flatMap((s) => s.models).find((x) => x.id === model);
  if (!m) return null;
  const [fit, why] = modelFit(m, needOf(cat, stage));
  const quota = m.quota?.text ? ` · Hạn mức: ${m.quota.text}` : '';
  return { fit, text: `${GROUP[fit]}${stage ? ` cho ${STEP_NAME[stage] ?? stage}` : ''}: ${why}${(m.flags ?? []).length ? ` · ${m.flags!.join(', ')}` : ''}${quota}` };
}

/** the engine select: '' = inherit (said in the label). An engine this profile turned off (available: false, ADR-0011
 * layer 4) is not offered — kept only while it is the current value, marked off, so the select does not go blank. */
export function engineOptions(cat: EngineCatalog | null | undefined, inherit?: { engine?: string } | null, current = ''): Option[] {
  const def = inherit?.engine;
  const out = (id: string) => (id === 'claude' && claudeLoggedOut(cat) ? ' — chưa đăng nhập' : '');
  return [
    { value: '', label: inherit ? `Theo mặc định (${ENGINE_LABEL[def ?? ''] ?? def ?? 'Claude'}${out(def || 'claude')})` : 'Theo máy (run.sh)' },
    ...(cat?.engines ?? []).filter((e) => e.available !== false || e.id === current)
      .map((e) => ({ value: e.id, label: e.available === false ? `${e.label} (tắt ở bản này)` : `${e.label}${out(e.id)}` })),
  ];
}

/** the studio machine's Claude CLI is there but not logged in: a job on Claude would pause at its first step (job 0059) */
export const claudeLoggedOut = (cat: EngineCatalog | null | undefined) => cat?.claude?.logged_in === false;

export const CLAUDE_LOGIN_HINT = 'Claude Code trên máy studio chưa đăng nhập: job sẽ dừng ngay ở bước đầu. Chọn Local-AI / Agent chat, '
  + 'hoặc trên máy chạy: claude auth login (Docker: docker compose exec gateway claude auth login).';

/** the Claude model select (the catalog's '' entry = the default) */
export const claudeOptions = (cat: EngineCatalog | null | undefined, inherit: boolean): Option[] =>
  (cat?.claude?.models ?? []).map((m) => ({ value: m.id, label: m.id ? m.label : inherit ? 'Model Claude: theo mặc định' : m.label }));

/** models hidden from the lists (not text models: TTS, embedding, image…) — out of credit is shown greyed (ADR-0058) */
export const hiddenCount = (cat: EngineCatalog | null | undefined) => sourcesOf(cat).reduce((a, s) => a + (s.hidden ?? 0), 0);
