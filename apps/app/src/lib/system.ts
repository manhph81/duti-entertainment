// Trạng thái & cấu hình as data (SystemView.js + EngineEditor.js): labels, the Engine & model editor's state → PUT
// /api/config/creative body, what the public address / LINE webhook rows say.
import type { CreativePlan, EngineCatalog, LineWebhook, PublicUrlState, ServiceState } from '@/api/types';
import type { EngineValue } from '@/components/ui/EnginePicker';

import { ENGINE_LABEL } from './engines';
import type { Tone } from './format';
import { CREATIVE, shortModel } from './job';
import { cleanFallbacks, suggestFallbacks, usesFallbacks } from './series';

export const MODE_TEXT: Record<string, string> = {
  claude: 'Claude CLI (claude -p)', local: 'Model local (~/local-ai-agent/chat.sh)', chat: 'Chat (chờ agent trong cửa sổ chat)',
};

export const SERVICE_LABELS: Record<string, string> = {
  catalog: 'Danh mục', notify: 'Thông báo / LINE', qa: 'Kiểm tra chất lượng', publish: 'Đăng bài', creative: 'Sáng tạo',
  beat: 'Tách beat', media: 'Media',
};

export function serviceState(s: ServiceState): [string, Tone] {
  const st = s.state || 'unknown';
  if (st === 'up') return ['Đang chạy', 'emerald'];
  if (st === 'starting') return ['Đang khởi động', 'amber'];
  return [st === 'failed' ? 'Lỗi' : st, 'red'];
}

/** machine-side work of the non-creative steps (EngineBadge.js TOOL_WORK) */
export const TOOL_WORK: Record<string, string> = {
  assets: 'giọng VieNeu-TTS · ảnh Z-Image (mflux) · nhạc ACE-Step / thư viện · video stock Pexels',
  edit: 'ghép cảnh theo thời lượng giọng thật (edit.py)',
  compose: 'render FFmpeg + phụ đề, QA tự động',
};

// ---- Engine & model (config/studio.yaml → creative)
export interface CreativeForm {
  base: EngineValue;
  fallbacks: string[];
  stages: Record<string, EngineValue>;
}

const ev = (x: { engine?: string; model?: string; claude_model?: string } | undefined): EngineValue =>
  ({ engine: x?.engine ?? '', model: x?.model ?? '', claude_model: x?.claude_model ?? '' });

/** the saved defaults → the editor (fallbacks: the saved ones, else a proposal to save) */
export function creativeForm(cat: EngineCatalog): CreativeForm {
  const c = cat.default?.creative ?? {};
  const machineModel = cat.default?.local_model ?? '';
  return {
    base: ev(c),
    fallbacks: (c.fallback_models ?? []).length ? c.fallback_models! : suggestFallbacks(cat, c.model || machineModel),
    stages: Object.fromEntries(CREATIVE.map((st) => [st, ev(c.stages?.[st])])),
  };
}

/** a Local-AI model is in play somewhere (default or a step) → the fallbacks matter */
export function needsFallbacks(f: CreativeForm, machine: string | undefined): boolean {
  const def = f.base.engine || machine;
  return usesFallbacks(f.base.engine, machine) || Object.values(f.stages).some((s) => usesFallbacks(s.engine, def));
}

/** editor → PUT body: empty step layers dropped */
export function creativeBody(f: CreativeForm): CreativePlan {
  const stages: NonNullable<CreativePlan['stages']> = {};
  for (const st of CREATIVE) {
    const s = f.stages[st];
    if (!s || !(s.engine || s.model || s.claude_model)) continue;
    stages[st] = {
      ...(s.engine ? { engine: s.engine } : {}), ...(s.model ? { model: s.model } : {}), ...(s.claude_model ? { claude_model: s.claude_model } : {}),
    };
  }
  return { ...f.base, stages, fallback_models: cleanFallbacks(f.fallbacks) };
}

/** "→ Local-AI · gemini-3.1 (theo config · model theo bước)" */
export function effectiveLine(e: { engine: string; model?: string | null; source?: string; model_source?: string } | undefined): string {
  if (!e) return '';
  const model = e.model ? ` · ${shortModel(e.model)}` : '';
  const src = e.source ? ` (theo ${e.source}${e.model_source && e.model_source !== e.source ? ` · model theo ${e.model_source}` : ''})` : '';
  return `→ ${ENGINE_LABEL[e.engine as keyof typeof ENGINE_LABEL] ?? e.engine}${model}${src}`;
}

// ---- public address + LINE webhook
export type Row = { label: string; text: string; tone?: 'ok' | 'bad' | 'warn' | 'muted'; hint?: string; code?: boolean };

export function publicRows(t: PublicUrlState | null | undefined, lineConfigured: boolean, lw: LineWebhook | null | undefined): Row[] {
  if (!t) return [];
  const port = t.port || 8081;
  const rows: Row[] = [
    t.url ? { label: 'Địa chỉ', text: `${t.url}${t.source && t.source !== 'ui' ? ` (từ .env ${t.source})` : ''}`, code: true }
      : { label: 'Địa chỉ', text: 'Chưa có — LINE chỉ gửi được, không nhận', tone: 'warn' },
    { label: 'Kết nối', ...(!t.url ? { text: '—' } : t.up ? { text: 'Trả lời được qua internet', tone: 'ok' as const }
      : { text: `Không trả lời — cổng ${port} chưa public ở VS Code, hoặc địa chỉ đã đổi`, tone: 'bad' as const }) },
    { label: 'Webhook URL', text: t.webhook || '—', code: !!t.webhook },
    { label: 'LINE', text: lineConfigured ? 'Đã cấu hình' : 'Chưa có key trong .env', tone: lineConfigured ? 'ok' : 'bad' },
  ];
  if (!lineConfigured) return rows;
  if (!lw) return [...rows, { label: 'Webhook trên LINE', text: '…', tone: 'muted' }];
  if (lw.error) return [...rows, { label: 'Webhook trên LINE', text: `Không hỏi được LINE (${lw.error})`, tone: 'warn' }];
  return [
    ...rows,
    lw.matches ? { label: 'Webhook trên LINE', text: 'Đúng địa chỉ public', tone: 'ok' }
      : { label: 'Webhook trên LINE', text: `${lw.endpoint ? 'Khác địa chỉ public' : 'Chưa đặt'}${lw.endpoint ? ` · ${lw.endpoint}` : ''}`, tone: 'bad',
        hint: 'Bấm Lưu bên dưới (để tick) — hoặc mở LINE Developers → Webhook URL → Edit → dán → Update.' },
    lw.active ? { label: 'Use webhook', text: 'Bật', tone: 'ok' }
      : { label: 'Use webhook', text: 'Tắt — LINE không gửi tin về máy', tone: 'bad',
        hint: 'Mở LINE Developers → Webhook settings → bật Use webhook (LINE không cho bật qua API).' },
  ];
}

/** toast after saving the public address: [text, type] */
export function publicSaved(r: PublicUrlState): [string, 'success' | 'error' | 'warn'] {
  if (!r.url) return ['Đã xoá địa chỉ public.', 'success'];
  if (r.line && !r.line.ok) return [r.line.error || 'LINE từ chối Webhook URL.', 'error'];
  if (r.line && r.line_webhook && !r.line_webhook.active) return ['Đã đặt Webhook URL, nhưng Use webhook trên LINE đang TẮT → mở LINE Developers và bật lên.', 'warn'];
  if (r.line) return ['Đã lưu và đặt Webhook URL trên LINE — LINE gọi thử thành công.', 'success'];
  return [`Đã lưu${r.up ? '' : ' (chưa trả lời được qua internet — kiểm tra cổng đã Public chưa)'}.`, r.up ? 'success' : 'warn'];
}

/** Claude API card (ADR-0013, G8.6): the form, its check, the money line. */
export interface ClaudeApiForm { enabled: boolean; daily: string; monthly: string }

export const claudeApiForm = (s: { enabled: boolean; daily_budget_usd: number; monthly_budget_usd: number }): ClaudeApiForm =>
  ({ enabled: s.enabled, daily: String(s.daily_budget_usd), monthly: String(s.monthly_budget_usd) });

const money = (v: string) => { const n = Number(v.replace(',', '.')); return v.trim() !== '' && Number.isFinite(n) ? n : NaN; };

/** null = ok, else what to fix (the server checks the same: > 0, ≤ 10 000, day ≤ month) */
export function claudeApiError(f: ClaudeApiForm): string | null {
  const d = money(f.daily), m = money(f.monthly);
  if (!(d > 0) || !(m > 0)) return 'Trần ngày và trần tháng phải là số USD lớn hơn 0.';
  if (d > 10_000 || m > 10_000) return 'Trần tối đa $10 000.';
  if (d > m) return 'Trần ngày không được lớn hơn trần tháng.';
  return null;
}

export const claudeApiBody = (f: ClaudeApiForm) => ({ enabled: f.enabled, daily_budget_usd: money(f.daily), monthly_budget_usd: money(f.monthly) });

export const usd = (n: number) => `$${n.toFixed(n < 1 ? 3 : 2)}`;
