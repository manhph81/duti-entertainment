// Cards of Trạng thái & cấu hình (SystemView.js): live status, RPC services, work outside the gateway, public address +
// LINE webhook, checks & maintenance, Engine & model defaults, config/studio.yaml (read-only).
import { useRouter } from 'expo-router';
import {
  Activity, Blocks, ClipboardCheck, ExternalLink, FileCog, FlaskConical, Ghost, Globe, Route, Save, Server, Square, Stethoscope, Terminal,
} from 'lucide-react-native';
import { useState } from 'react';
import { Linking, Text, View } from 'react-native';

import type { EngineCatalog, Orphan, StatusResponse } from '@/api/types';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { VramButton } from '@/components/library/VramButton';
import { SkeletonText } from '@/components/skeleton';
import { Button, CapOff, Card, Checkbox, Command, EnginePicker, FallbackPicker, Input, TextLink, type EngineValue } from '@/components/ui';
import { copyText } from '@/lib/clipboard';
import { ENGINE_LABEL } from '@/lib/engines';
import { quotaText, stageLabel } from '@/lib/format';
import { STEP_ORDER, CREATIVE } from '@/lib/job';
import {
  creativeBody, creativeForm, effectiveLine, MODE_TEXT, needsFallbacks, publicRows, publicSaved, SERVICE_LABELS, serviceState, TOOL_WORK,
  type CreativeForm, type Row,
} from '@/lib/system';
import { useRefreshEngines } from '@/queries/library';
import { useCapabilities, useServices, useSetCreative, useSetPublicUrl, useStopOrphan, useTaskOff } from '@/queries/system';
import { confirm, toast } from '@/stores/feedback';

const TONE = { ok: 'text-emerald-500', bad: 'text-red-500', warn: 'text-amber-600 dark:text-amber-300', muted: 'text-slate-500' };

function KV({ rows }: { rows: { k: string; v: React.ReactNode }[] }) {
  return (
    <View className="gap-2">
      {rows.map((r) => (
        <View key={r.k} className="flex-row flex-wrap gap-x-3 gap-y-0.5">
          <Text className="w-32 text-sm text-slate-500">{r.k}</Text>
          <View className="min-w-0 flex-1">{typeof r.v === 'string' ? <Text className="text-sm text-slate-800 dark:text-slate-200">{r.v}</Text> : r.v}</View>
        </View>
      ))}
    </View>
  );
}
const Ok = ({ on, yes, no }: { on: boolean; yes: string; no: string }) => (
  <Text className={`text-sm font-semibold ${on ? 'text-emerald-500' : 'text-red-500'}`}>{on ? yes : no}</Text>
);

export function StatusCard({ s, error }: { s: StatusResponse | undefined; error: Error | null }) {
  const router = useRouter();
  if (error && !s) return <Card title="Trạng thái" icon={Activity}><Text className="text-sm text-red-500">Mất kết nối gateway: {error.message}</Text></Card>;
  if (!s) return <Card title="Trạng thái" icon={Activity}><SkeletonText lines={6} /></Card>;
  const r = s.runner;
  const g = s.gpu;
  const q = s.quota;
  return (
    <Card title="Trạng thái" icon={Activity} testID="status-card">
      <KV rows={[
        { k: 'Gateway', v: <Ok on yes="Đang chạy" no="" /> },
        { k: 'Runner', v: r?.busy && r.job ? (
          <View className="flex-row flex-wrap items-center gap-1">
            <Text className="text-sm text-slate-800 dark:text-slate-200">Đang chạy</Text>
            <TextLink small label={`#${r.job}`} onPress={() => router.push(`/videos/${r.job}` as never)} />
            <Text className="text-sm text-slate-500">· {stageLabel(r.stage)}</Text>
          </View>
        ) : `Rảnh · ${r?.active ?? 0} job đang mở` },
        { k: 'Bước sáng tạo', v: MODE_TEXT[s.creative_mode ?? ''] ?? s.creative_mode ?? '—' },
        { k: 'Cổng duyệt', v: (s.gates ?? []).join(', ') || '—' },
        { k: 'LINE', v: <Ok on={!!s.line_configured} yes="Đã cấu hình" no="Chưa có key trong .env" /> },
        { k: 'Quota hôm nay', v: `${quotaText(q)} video${q?.limit == null ? ' · không giới hạn (STUDIO_MAX_VIDEOS_PER_DAY trống)' : ' (STUDIO_MAX_VIDEOS_PER_DAY)'}` },
        { k: 'Ollama', v: s.ollama?.up ? (
          <View className="flex-row flex-wrap items-center gap-2">
            <Ok on yes="Đang chạy" no="" />
            <Text className="text-sm text-slate-500">{(s.ollama.loaded ?? []).length ? `· đang nạp ${s.ollama.loaded!.join(', ')}` : '· chưa nạp model (VRAM trống)'}</Text>
            {(s.ollama.loaded ?? []).length ? <VramButton /> : null}
          </View>
        ) : <Ok on={false} yes="" no={s.ollama?.disabled ? 'Tắt ở profile này' : 'Không chạy — chỉ cần khi tạo bằng model local (bật: cd ~/local-ai-agent && bash run.sh)'} /> },
        { k: 'GPU', v: g ? (
          <View className="gap-1">
            <Text className="text-sm text-slate-800 dark:text-slate-200">{g.name} · {g.util_pct}% · {g.mem_used_mb}/{g.mem_total_mb} MB</Text>
            <View className="h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
              <View className="h-full bg-brand-500" style={{ width: `${Math.round((g.mem_used_mb / g.mem_total_mb) * 100)}%` }} />
            </View>
          </View>
        ) : 'Không có GPU NVIDIA' },
      ]} />
    </Card>
  );
}

export function ServicesCard() {
  const q = useServices();
  const entries = Object.entries(q.data ?? {});
  return (
    <Card title="Dịch vụ RPC" icon={Server} testID="services-card">
      {q.isError ? <Text className="text-sm text-red-500">Không đọc được trạng thái service: {q.error.message}</Text>
        : !q.data ? <SkeletonText lines={4} />
        : entries.length ? entries.map(([name, sv]) => {
          const [label, tone] = serviceState(sv);
          return (
            <View key={name} className="flex-row flex-wrap items-center gap-x-2">
              <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">{SERVICE_LABELS[name] ?? name}</Text>
              <Text className={`text-sm font-semibold ${tone === 'emerald' ? 'text-emerald-500' : tone === 'amber' ? 'text-amber-500' : 'text-red-500'}`}>{label}</Text>
              {sv.pid ? <Text className="text-xs text-slate-500">pid {sv.pid}</Text> : null}
              {sv.port ? <Text className="text-xs text-slate-500">127.0.0.1:{sv.port}</Text> : null}
              {sv.restarts ? <Text className="text-xs text-amber-600">khởi động lại {sv.restarts} lần</Text> : null}
            </View>
          );
        }) : <Text className="text-sm text-slate-500">Không có service RPC chạy riêng trong gateway này.</Text>}
    </Card>
  );
}

/** studio work this gateway does not own: left by a stopped gateway ("mồ côi") or started by hand in a terminal */
export function OrphansCard({ items }: { items: Orphan[] }) {
  const router = useRouter();
  const stop = useStopOrphan();
  if (!items.length) return null;
  const go = async (o: Orphan) => {
    if (!(await confirm({ title: `Dừng ${o.what}?`, confirmLabel: 'Dừng', danger: true,
      text: `pid ${o.pid}${o.job ? ` · job #${o.job}` : ''}: phần đang làm dở (vd nhạc ACE-Step chưa ghi ra file) sẽ mất. Sau đó bấm Chạy tiếp ở trang video để runner làm lại bước đó.` }))) return;
    stop.mutate(o.pid, { onSuccess: (r) => toast(r.reply, { type: 'success', ms: 8000 }), onError: (e) => toast(e.message, { type: 'error', ms: 8000 }) });
  };
  return (
    <Card title={`Tiến trình ngoài gateway (${items.length})`} icon={Ghost} testID="orphans-card">
      <Text className="text-xs text-slate-500">
        Đang chạy nhưng gateway này không quản lý: vẫn giữ GPU và ghi vào thư mục job. Runner không chạy lại job đó cho tới khi tiến trình dừng
        (tránh 2 bản ACE-Step / render cùng lúc → hết VRAM).
      </Text>
      {items.map((o) => (
        <View key={o.pid} className={`flex-row flex-wrap items-center gap-3 rounded-lg border p-3 ${o.kind === 'orphan' ? 'border-red-500/30 bg-red-500/5' : 'border-amber-500/30 bg-amber-500/5'}`}>
          <View className="min-w-56 flex-1 gap-0.5">
            <View className="flex-row flex-wrap items-center gap-1">
              <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">{o.kind === 'orphan' ? '👻 Mồ côi' : '⌨️ Chạy tay ngoài gateway'} · {o.what}</Text>
              {o.job ? <TextLink small label={`#${o.job}`} onPress={() => router.push(`/videos/${o.job}` as never)} /> : null}
            </View>
            <Text className="text-xs text-slate-500">pid {o.pid} · chạy {o.etime}{o.gpu ? ' · dùng GPU' : ''}{(o.children ?? []).length ? ` · gồm: ${[...new Set(o.children)].join(', ')}` : ''}</Text>
          </View>
          <Button kind="danger" icon={Square} label="Dừng" busy={stop.isPending && stop.variables === o.pid} onPress={() => void go(o)} testID={`stop-${o.pid}`} />
        </View>
      ))}
    </Card>
  );
}

function RowView({ r }: { r: Row }) {
  return (
    <View className="flex-row flex-wrap gap-x-3 gap-y-0.5">
      <Text className="w-36 text-sm text-slate-500">{r.label}</Text>
      <View className="min-w-0 flex-1 gap-0.5">
        <Text selectable className={`text-sm ${r.tone ? `font-semibold ${TONE[r.tone]}` : 'text-slate-800 dark:text-slate-200'} ${r.code ? 'font-mono text-xs' : ''}`}>{r.text}</Text>
        {r.hint ? <Text className="text-xs text-slate-500">{r.hint}</Text> : null}
      </View>
    </View>
  );
}

/** VS Code → Ports gives the public address (changes when the forward is re-created): typed here, no restart */
export function PublicUrlCard({ s }: { s: StatusResponse | undefined }) {
  const save = useSetPublicUrl();
  const t = save.data && save.data.url === s?.tunnel?.url ? { ...s.tunnel, ...save.data } : s?.tunnel;
  const lineOn = !!s?.line_configured;
  const [url, setUrl] = useState<string | null>(null);
  const [line, setLine] = useState(true);
  const port = t?.port || 8081;
  const consoleUrl = s?.line_console || 'https://developers.line.biz/console/';
  const value = url ?? (t?.source === 'ui' ? t.url ?? '' : '');
  const submit = () => save.mutate({ url: value.trim(), line: lineOn && line }, {
    onSuccess: (r) => { const [text, type] = publicSaved(r); toast(text, { type, ms: type === 'success' ? 8000 : 12000 }); setUrl(null); },
    onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
  });
  const li = 'text-xs text-slate-500';
  return (
    <Card title="Địa chỉ public (VS Code → Ports)" icon={Globe} testID="public-card">
      {t ? (
        <View className="gap-2">
          {publicRows(t, lineOn, save.data?.line_webhook ?? s?.line_webhook).map((r) => <RowView key={r.label} r={r} />)}
          {t.webhook ? <View className="flex-row"><Button small label="Chép Webhook URL" onPress={() => void copyText(t.webhook!, 'Đã chép Webhook URL.')} /></View> : null}
        </View>
      ) : <SkeletonText lines={4} />}
      <View className="gap-2">
        <View className="flex-row flex-wrap gap-2">
          <View className="min-w-64 flex-1">
            <Input value={value} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false} className="font-mono" testID="public-url"
              placeholder={`https://xxxxxx-${port}.asse.devtunnels.ms`} />
          </View>
          <Button kind="primary" icon={Save} label="Lưu" busy={save.isPending} onPress={submit} testID="public-save" />
        </View>
        <Checkbox checked={lineOn && line} onChange={lineOn ? setLine : () => {}}>
          <Text className={`text-sm ${lineOn ? 'text-slate-700 dark:text-slate-300' : 'text-slate-400'}`}>Đặt luôn Webhook URL trên LINE và gọi thử (không phải dán tay ở LINE Developers)</Text>
        </Checkbox>
      </View>
      <View className="gap-0.5">
        <Text className={li}>1. WSL2: dùng cửa sổ VS Code thường trên Windows (File → New Window, không kết nối WSL) — cửa sổ “WSL: Ubuntu” không có mục Port Visibility.</Text>
        <Text className={li}>2. VS Code → tab Ports → Forward a Port → gõ 127.0.0.1:{port} (không chỉ {port}: “localhost” có thể đi IPv6 → lỗi 504; đăng nhập GitHub nếu được hỏi).</Text>
        <Text className={li}>3. Chuột phải dòng {port} → Port Visibility → Public (LINE không đăng nhập GitHub được).</Text>
        <Text className={li}>4. Chuột phải → Copy Local Address / copy cột Forwarded Address → dán vào ô trên → Lưu. Đổi địa chỉ thì dán lại, không cần chạy lại studio.</Text>
        <Text className="text-xs text-red-600 dark:text-red-400">5. Chỉ public cổng {port} (chỉ có webhook LINE + file video). Không public cổng UI 8080.</Text>
      </View>
      <View className="gap-1.5 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
        <View className="flex-row flex-wrap items-center justify-between gap-2">
          <Text className="text-sm font-semibold text-slate-800 dark:text-slate-200">Trên LINE Developers (làm 1 lần)</Text>
          <Button small icon={ExternalLink} label="Mở trang Messaging API" onPress={() => void Linking.openURL(consoleUrl)} />
        </View>
        <Text className={li}>1. Mục Webhook settings → bật Use webhook (dòng Use webhook ở trên phải là Bật).</Text>
        <Text className={li}>2. Webhook URL: Lưu ở trên đã tự đặt. Muốn làm tay: Edit → dán Webhook URL (nút Chép) → Update → Verify = Success.</Text>
        <Text className={li}>3. Tuỳ chọn: bật Error statistics aggregation để xem lỗi webhook trong Console.</Text>
        <Text className={li}>4. Mục Auto-reply messages → Edit: Chat, Greeting, Auto-response = Off, Webhooks = On (không thì OA trả lời chồng lên bot).</Text>
        <Text className={li}>5. Địa chỉ public đổi về sau: chỉ cần Lưu lại ở trên — Use webhook vẫn giữ.</Text>
      </View>
    </Card>
  );
}

/** What this deploy profile can do (GET /api/capabilities, ADR-0011 layer 4): every feature on / off, why it is off,
 * and the startup warnings (a config that still picks an engine turned off here…). */
export function CapabilitiesCard() {
  const { data, error } = useCapabilities();
  if (error) return null;
  const caps = Object.entries(data?.capabilities ?? {});
  const off = caps.filter(([, c]) => !c.enabled).length;
  return (
    <Card title={`Tính năng của bản ${data?.profile ?? '…'}${data ? ` · ${caps.length - off}/${caps.length} bật` : ''}`} icon={Blocks} testID="capabilities-card">
      {!data ? <SkeletonText lines={3} /> : (
        <View className="gap-1.5">
          {data.warnings.map((w) => <Text key={w} className="text-xs text-amber-600 dark:text-amber-300">⚠ {w}</Text>)}
          {caps.map(([id, c]) => (
            <View key={id} className="flex-row gap-2" testID={`cap-${id}`}>
              <Text className={`w-4 text-sm ${c.enabled ? 'text-emerald-500' : 'text-slate-400'}`}>{c.enabled ? '✔' : '⛔'}</Text>
              <View className="min-w-0 flex-1">
                <Text className={`text-sm ${c.enabled ? 'text-slate-800 dark:text-slate-100' : 'text-slate-500'}`}>{c.label || id}</Text>
                {c.enabled ? null : <Text className="text-xs text-slate-500">{c.reason}</Text>}
              </View>
            </View>
          ))}
        </View>
      )}
    </Card>
  );
}

export function MaintenanceCard() {
  const task = useRunTask();
  const off = useTaskOff('check');
  return (
    <Card title="Kiểm tra & bảo trì" icon={Terminal} testID="maintenance-card">
      <CapOff reason={off} what="Chạy test / kiểm tra máy" />
      {off ? null : <View className="gap-1">
        <View className="flex-row flex-wrap gap-2">
          <Button kind="primary" icon={FlaskConical} label="Chạy test" hint="pytest + kiểm tra schema" onPress={() => void task.run('check', {})} testID="task-check" />
          <Button icon={Stethoscope} label="Kiểm tra môi trường" hint="nền tảng, ffmpeg, GPU, đường dẫn" onPress={() => void task.run('doctor', {})} />
          <Button icon={ClipboardCheck} label="Kiểm tra máy (đầy đủ)" onPress={() => void task.run('wsl_check', {}, {
            title: 'Kiểm tra máy (đầy đủ)?', text: 'Chạy wsl_check.sh: cài/kiểm tra ffmpeg, uv, font và render thử một video ngắn (vài phút, dùng GPU).' })} />
        </View>
        <Text className="text-xs text-slate-500">Kết quả hiện trong khung log; tác vụ chạy nền, đóng khung vẫn chạy tiếp (xem lại ở Hàng đợi & lịch sử).</Text>
        <Command cmd="make check · make doctor · ./scripts/wsl_check.sh" />
      </View>}
      <View className="gap-1">
        <View className="flex-row"><VramButton small={false} /></View>
        <Text className="text-xs text-slate-500">GPU 6 GB không đủ cho model local + ảnh / giọng / train cùng lúc: dỡ model Ollama trước các bước đó. Model tự nạp lại khi cần.</Text>
        <Command cmd="ollama stop <model>" />
      </View>
    </Card>
  );
}

/** the default for every creative step + per-step overrides, with what each step will really use */
function CreativeEditor({ cat }: { cat: EngineCatalog }) {
  const [f, setF] = useState<CreativeForm>(() => creativeForm(cat));
  const [stepsOpen, setStepsOpen] = useState(Object.keys(cat.default?.creative?.stages ?? {}).length > 0);
  const save = useSetCreative();
  const refresh = useRefreshEngines();
  const machine = { engine: cat.default?.detected, model: cat.default?.local_model };
  const dflt = { engine: f.base.engine || machine.engine, model: f.base.model || machine.model };
  const setStage = (st: string, v: EngineValue) => setF({ ...f, stages: { ...f.stages, [st]: v } });
  const saved = cat.default?.creative ?? {};
  const nSteps = Object.keys(saved.stages ?? {}).length;
  return (
    <View testID="creative-editor" className="gap-4">
      {cat.local.gateway === false ? (
        <Text className="text-xs text-amber-600 dark:text-amber-400">
          Gateway local-ai-agent (:8888) không chạy — chỉ thấy model Ollama; model API cần cd {cat.local.agent_dir ?? '~/local-ai-agent'} && bash scripts/dev_ui.sh.
        </Text>
      ) : null}
      <View className="gap-1.5">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Mặc định cho mọi bước</Text>
        <EnginePicker cat={cat} value={f.base} onChange={(b) => setF({ ...f, base: b })} inherit={machine.engine ? machine : null} testID="creative-base" />
        <Text className="text-[11px] text-slate-500">
          Trống = theo máy: run.sh thấy {ENGINE_LABEL[machine.engine ?? ''] ?? machine.engine}{machine.model ? ` · ${machine.model}` : ''}. Job có thể chọn riêng (Tạo video / bảng job).
        </Text>
      </View>
      {needsFallbacks(f, machine.engine) ? (
        <View className="gap-1.5">
          <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Model dự phòng</Text>
          <Text className="text-[11px] text-slate-500">
            Model Local-AI lỗi 503 / quá tải / hết quota → tự chuyển sang dự phòng 1, rồi 2 (mọi job; series có thể đặt riêng).
            {(saved.fallback_models ?? []).length ? '' : ' Đề xuất sẵn: 1 model mạnh khác cùng tài khoản + 1 model mạnh ở nhà cung cấp khác — bấm Lưu để dùng.'}
          </Text>
          <FallbackPicker cat={cat} value={f.fallbacks} onChange={(x) => setF({ ...f, fallbacks: x })} />
        </View>
      ) : null}
      <View className="rounded-lg border border-slate-200 dark:border-slate-800">
        <View className="px-3 py-2">
          <TextLink label={`Riêng từng bước${nSteps ? ` · ${nSteps} bước đã đặt` : ''} ${stepsOpen ? '▾' : '▸'}`} onPress={() => setStepsOpen(!stepsOpen)} />
        </View>
        {stepsOpen ? CREATIVE.map((st) => (
          <View key={st} className="gap-1 border-t border-slate-100 px-3 py-2 dark:border-slate-800">
            <View className="flex-row flex-wrap items-baseline justify-between gap-2">
              <Text className="text-sm text-slate-800 dark:text-slate-200">{stageLabel(st)}</Text>
              <Text className="text-[11px] text-slate-500">{effectiveLine(cat.stages?.[st])}</Text>
            </View>
            <EnginePicker cat={cat} value={f.stages[st]!} onChange={(v) => setStage(st, v)} inherit={dflt} stage={st} testID={`creative-${st}`} />
          </View>
        )) : null}
      </View>
      <View className="flex-row flex-wrap items-center gap-3">
        <Button kind="primary" icon={Save} label="Lưu vào config" busy={save.isPending} testID="creative-save"
          onPress={() => save.mutate(creativeBody(f), {
            onSuccess: () => toast('Đã lưu engine & model vào config/studio.yaml.', { type: 'success' }),
            onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
          })} />
        <TextLink small label={refresh.isPending ? 'Đang tải lại…' : 'Tải lại danh sách model'}
          onPress={() => refresh.mutate(undefined, { onError: (e) => toast(e.message, { type: 'error' }) })} />
        <Text className="text-[11px] text-slate-500">Áp dụng từ bước sáng tạo kế tiếp — không cần khởi động lại.</Text>
      </View>
    </View>
  );
}

export function EnginesCard({ cat, mode }: { cat: EngineCatalog | undefined; mode: string | undefined }) {
  const [table, setTable] = useState(false);
  const def = cat?.default?.engine || mode || 'claude';
  return (
    <Card title="Engine & model cho bước sáng tạo" icon={Route} testID="engines-card">
      {cat ? <CreativeEditor key={JSON.stringify(cat.default?.creative ?? {})} cat={cat} /> : <SkeletonText lines={5} />}
      <TextLink small label={`Bước nào dùng AI chat, bước nào chạy trên máy ${table ? '▾' : '▸'}`} onPress={() => setTable(!table)} />
      {table ? (
        <View className="gap-1">
          {STEP_ORDER.map((st, i) => (
            <View key={st} className="flex-row flex-wrap gap-x-3 border-b border-slate-100 py-1 dark:border-slate-800">
              <Text className="w-32 text-sm text-slate-800 dark:text-slate-200"><Text className="text-xs text-slate-400">{i + 1}.</Text> {stageLabel(st)}</Text>
              <Text className="min-w-0 flex-1 text-xs text-slate-600 dark:text-slate-400">
                {CREATIVE.includes(st) ? `Job giao runner: ${ENGINE_LABEL[def] ?? def} · nút “Chạy bằng model local”: Model local` : `Máy — ${TOOL_WORK[st] ?? ''}`}
              </Text>
            </View>
          ))}
          <Text className="text-[11px] text-slate-500">
            Chế độ của runner chọn lúc bật ./run.sh: Claude CLI đã đăng nhập → Claude; chưa đăng nhập nhưng có Ollama → Model local; không có cả hai → Agent chat.
          </Text>
        </View>
      ) : null}
    </Card>
  );
}

const PATH_LABEL: Record<string, string> = { data: 'Thư mục job', music: 'Thư viện nhạc', characters: 'Nhân vật', project: 'Dự án' };

export function ConfigCard({ cfg }: { cfg: { config: Record<string, unknown>; paths: Record<string, string> } | undefined }) {
  const [open, setOpen] = useState<string>('limits');
  return (
    <Card title="config/studio.yaml (chỉ xem)" icon={FileCog} testID="config-card">
      {!cfg ? <SkeletonText lines={5} /> : (
        <>
          <KV rows={Object.entries(cfg.paths).map(([k, v]) => ({ k: PATH_LABEL[k] ?? k, v: <Text selectable className="font-mono text-xs text-slate-700 dark:text-slate-300">{v}</Text> }))} />
          {Object.entries(cfg.config).map(([section, values]) => (
            <View key={section} className="rounded-lg border border-slate-200 dark:border-slate-800">
              <View className="px-3 py-2"><TextLink label={`${section} ${open === section ? '▾' : '▸'}`} onPress={() => setOpen(open === section ? '' : section)} /></View>
              {open === section ? <Text selectable className="px-3 pb-3 font-mono text-xs text-slate-600 dark:text-slate-400">{JSON.stringify(values, null, 2)}</Text> : null}
            </View>
          ))}
          <Text className="text-xs text-slate-500">Sửa trong config/studio.yaml rồi khởi động lại ./run.sh. Key/bí mật nằm trong .env, UI không đọc ra.</Text>
        </>
      )}
    </Card>
  );
}
