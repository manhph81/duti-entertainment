// Head of a series page (SeriesHeader of SeriesParts.js + the modals of SeriesView.js): state, totals, plan issues /
// advice, retry rule · kênh · nhạc · engine · ngân sách (each "đổi" opens a small dialog), and the actions: duyệt & chạy,
// tạm dừng / chạy tiếp, bỏ qua tập, lập lại kế hoạch (with a note), đổi loại series, chép caption cả bộ, huỷ.
import { useRouter } from 'expo-router';
import {
  BookOpen, Brain, Clapperboard, Copy, LoaderCircle, Pause, Play, RefreshCw, SkipForward, Tv, X,
} from 'lucide-react-native';
import { useState } from 'react';
import { Text, View } from 'react-native';

import { seriesCaptions } from '@/api/series';
import type { SeriesActionBody, SeriesDetail } from '@/api/types';
import {
  Button, Checkbox, Chip, Dialog, EnginePicker, FallbackPicker, Input, Label, Select, TextLink, type EngineValue,
} from '@/components/ui';
import { copyText } from '@/lib/clipboard';
import { channelOptions } from '@/lib/createForm';
import { stageLabel, tokens } from '@/lib/format';
import {
  cleanFallbacks, engineLine, estimateLine, isChat, MODE_LABEL, modeSwitchable, modelFailed, musicBody, musicValue,
  suggestFallbacks, totalsLine, usesFallbacks,
} from '@/lib/series';
import { useChannels, useEngines, useMusic } from '@/queries/library';
import { confirm, toast, useTaskLogWindow } from '@/stores/feedback';

import { ChatWarning } from './SeriesForm';
import { Advice, StateChip } from './parts';

type Act = (body: SeriesActionBody) => void;
type Modal = '' | 'retry' | 'engine' | 'channel' | 'music' | 'budget' | 'replan' | 'mode';

function RetryDialog({ d, act, onClose }: { d: SeriesDetail; act: Act; onClose: () => void }) {
  const st = d.series.settings;
  const [n, setN] = useState(String(st.auto_retry ?? 2));
  const [f, setF] = useState<string>(st.on_fail === 'skip' ? 'skip' : 'pause');
  return (
    <Dialog open onClose={onClose} title="Khi một tập bị lỗi" size="sm" testID="dlg-retry"
      actions={<><Button label="Thôi" onPress={onClose} /><Button kind="primary" label="Lưu" onPress={() => { onClose(); act({ action: 'set_retry', auto_retry: Number(n), on_fail: f }); }} /></>}>
      <Label text="Tự chạy lại (chờ 1 phút mỗi lần)">
        <Select value={n} onChange={setN} options={['0', '1', '2', '3'].map((k) => ({ value: k, label: k === '0' ? 'Không' : `${k} lần` }))} />
      </Label>
      <Label text="Vẫn lỗi sau các lần đó">
        <Select value={f} onChange={setF} options={[{ value: 'pause', label: 'Tạm dừng series, chờ tôi' }, { value: 'skip', label: 'Bỏ qua tập đó, chạy tập sau' }]} />
      </Label>
    </Dialog>
  );
}

/** provider down (503) / weak model: change it — plan again right away while no episode is made */
function EngineDialog({ d, act, onClose, running }: { d: SeriesDetail; act: Act; onClose: () => void; running: boolean }) {
  const st = d.series.settings;
  const engines = useEngines();
  const cat = engines.data;
  const [e, setE] = useState<EngineValue>({ engine: st.engine ?? '', model: st.model ?? '', claude_model: st.claude_model ?? '' });
  const [fb, setFb] = useState<string[] | null>(null);
  const canPlan = modeSwitchable(d.series, running);
  const [replan, setReplan] = useState(['plan_failed', 'draft'].includes(d.series.state));
  const fallbacks = fb ?? ((st.fallback_models ?? []).length ? st.fallback_models! : suggestFallbacks(cat, st.model));
  const save = () => {
    onClose();
    act({ action: 'set_engine', engine: e.engine || null, model: e.model || null, claude_model: e.claude_model || null, replan: canPlan && replan,
      fallback_models: usesFallbacks(e.engine, cat?.default?.engine) ? cleanFallbacks(fallbacks) : [] });
  };
  return (
    <Dialog open onClose={onClose} title="Engine & model của series" size="lg" testID="dlg-engine"
      actions={<><Button label="Thôi" onPress={onClose} /><Button kind="primary" label="Lưu" onPress={save} testID="dlg-engine-save" /></>}>
      <Text className="text-sm text-slate-500">
        Dùng cho lập kế hoạch và các tập chưa làm. Tập đã tạo nhưng chưa chạy / đang lỗi cũng đổi theo (bấm Chạy tiếp ở job đó); tập đang chạy hoặc đã xong giữ model cũ.
      </Text>
      {cat ? (
        <>
          <EnginePicker cat={cat} value={e} onChange={setE} inherit={{ engine: cat.default?.engine, model: cat.default?.creative?.model || cat.default?.local_model }} />
          {isChat(e.engine, cat) ? <ChatWarning /> : null}
          {usesFallbacks(e.engine, cat.default?.engine) ? (
            <View className="gap-1">
              <Text className="text-sm font-semibold text-slate-800 dark:text-slate-200">Model dự phòng</Text>
              <Text className="text-xs text-slate-500">Model chính lỗi 503 / quá tải / hết quota → tự chuyển sang dự phòng 1, rồi 2 (chỉ Local-AI).
                {(st.fallback_models ?? []).length ? '' : ' Đề xuất sẵn: 1 model mạnh khác cùng tài khoản + 1 model mạnh ở nhà cung cấp khác — đổi nếu muốn.'}</Text>
              <FallbackPicker cat={cat} value={fallbacks} onChange={setFb} inherit={cat.default?.creative?.fallback_models ?? []} />
            </View>
          ) : null}
        </>
      ) : <Text className="text-sm text-slate-500">{engines.isError ? engines.error.message : 'Đang tải danh sách model…'}</Text>}
      {canPlan ? (
        <Checkbox checked={replan} onChange={setReplan} testID="dlg-engine-replan">
          <Text className="text-sm text-slate-700 dark:text-slate-300">Lập lại kế hoạch ngay bằng model mới</Text>
        </Checkbox>
      ) : null}
    </Dialog>
  );
}

function ChannelDialog({ d, act, onClose }: { d: SeriesDetail; act: Act; onClose: () => void }) {
  const channels = useChannels();
  const [cid, setCid] = useState(d.series.settings.channel ?? '');
  return (
    <Dialog open onClose={onClose} title="Kênh của series" size="sm" testID="dlg-channel"
      actions={<><Button label="Thôi" onPress={onClose} /><Button kind="primary" label="Lưu" onPress={() => { onClose(); act({ action: 'set_channel', channel: cid || null }); }} /></>}>
      <Text className="text-sm text-slate-500">
        Các tập chưa làm dùng kênh mới (khán giả, giọng điệu, từ cấm, look, hashtag). Tập đã có video: series đã có kênh thì giữ kênh cũ; chưa có kênh thì từ nay thuộc kênh mới (nhãn, bài học, tài khoản đăng).
      </Text>
      <Label text="Kênh"><Select value={cid} onChange={setCid} options={channelOptions(channels.data)} disabled={!channels.data} /></Label>
    </Dialog>
  );
}

function MusicDialog({ d, act, onClose }: { d: SeriesDetail; act: Act; onClose: () => void }) {
  const music = useMusic();
  const [v, setV] = useState(musicValue(d.series.settings.music));
  const tracks = music.data ?? [];
  return (
    <Dialog open onClose={onClose} title="Nhạc nền của series" size="sm" testID="dlg-music"
      actions={<><Button label="Thôi" onPress={onClose} /><Button kind="primary" label="Lưu" onPress={() => { onClose(); act({ action: 'set_music', ...musicBody(v) }); }} /></>}>
      <Text className="text-sm text-slate-500">Áp dụng cho các tập chưa làm; tập đang làm giữ nhạc đã chọn.</Text>
      <Select value={v} onChange={setV} options={[{ value: '', label: 'Theo config' }, { value: 'ai', label: 'AI tạo (ACE-Step)' },
        { value: 'library', label: 'Thư viện — mỗi tập tự chọn bài và đoạn cắt' }, ...tracks.map((t) => ({ value: `track:${t.name}`, label: `Thư viện: ${t.name} (cho mọi tập)` }))]} />
      {music.data && !tracks.length ? <Text className="text-xs text-amber-600">Thư viện nhạc trống — chọn “Thư viện” thì tập sẽ dùng AI.</Text> : null}
    </Dialog>
  );
}

function BudgetDialog({ d, act, onClose }: { d: SeriesDetail; act: Act; onClose: () => void }) {
  const [v, setV] = useState(d.budget.max_tokens ? String(d.budget.max_tokens) : '');
  const save = () => {
    const n = Number(v) || null;
    if (n !== null && n < 1000) { toast('Giới hạn ≥ 1000 token (trống = không giới hạn).', { type: 'warn' }); return; }
    onClose();
    act({ action: 'set_budget', max_tokens: n });
  };
  return (
    <Dialog open onClose={onClose} title="Giới hạn token của series" size="sm" testID="dlg-budget"
      actions={<><Button label="Thôi" onPress={onClose} /><Button kind="primary" label="Lưu" onPress={save} /></>}>
      <Text className="text-sm text-slate-500">Gồm lần lập kế hoạch + mọi tập. Trống = không giới hạn. Hết → series tạm dừng trước tập kế tiếp.</Text>
      <Input value={v} onChangeText={(x) => setV(x.replace(/[^0-9]/g, ''))} keyboardType="number-pad" placeholder="vd 500000" testID="dlg-budget-max" />
    </Dialog>
  );
}

/** replan with a note · or switch facts ⇄ story (the plan is replaced, the old one kept in versions/) */
function NoteDialog({ d, act, onClose, mode }: { d: SeriesDetail; act: Act; onClose: () => void; mode: boolean }) {
  const [fb, setFb] = useState('');
  const st = d.series.settings;
  const from = st.mode === 'story' ? 'story' : 'facts';
  const to = from === 'story' ? 'facts' : 'story';
  const go = () => { onClose(); act(mode ? { action: 'set_mode', mode: to, feedback: fb } : { action: 'replan', feedback: fb }); };
  return (
    <Dialog open onClose={onClose} title={mode ? `Đổi sang series ${MODE_LABEL[to]}?` : 'Lập lại kế hoạch'} size="md" testID={mode ? 'dlg-mode' : 'dlg-replan'}
      actions={<><Button label="Thôi" onPress={onClose} /><Button kind="primary" label={mode ? 'Đổi & lập kế hoạch' : 'Lập lại'} onPress={go} testID="dlg-note-go" /></>}>
      {mode ? (
        <>
          <Text className="text-sm text-slate-700 dark:text-slate-300">
            Series {d.series.id} đang là {MODE_LABEL[from]}. Kế hoạch hiện tại ({from === 'story' ? 'bối cảnh truyện + diễn biến' : 'research chung + fact'}) sẽ được
            thay hoàn toàn — bản cũ cất ở versions/, không mất. Model lập kế hoạch {to === 'story' ? 'truyện: nhân vật, bối cảnh, diễn biến từng tập' : 'kiến thức: research chung + câu hỏi từng tập'}.
          </Text>
          <Text className="text-sm text-slate-500">Giữ nguyên: số tập, độ dài, giọng, nhạc, engine & model, tự duyệt, ngân sách.</Text>
        </>
      ) : <Text className="text-sm text-slate-500">Model lập lại {st.mode === 'story' ? 'bối cảnh truyện' : 'research chung'} + danh sách tập. Góp ý (tuỳ chọn):</Text>}
      <Input value={fb} onChangeText={setFb} multiline numberOfLines={4} maxLength={2000} className="min-h-24" testID="dlg-note-text"
        placeholder={mode ? 'Góp ý (tuỳ chọn), vd: tiểu thư lanh lợi, kết có hậu, hài nhẹ' : 'vd: thêm 1 tập về cà phê, tập 1 nhẹ nhàng hơn'} />
    </Dialog>
  );
}

const ACTIVE = ['running', 'paused', 'done'];

export function SeriesHeader({ d, act, busy }: { d: SeriesDetail; act: Act; busy: boolean }) {
  const router = useRouter();
  const showLog = useTaskLogWindow((x) => x.show);
  const [modal, setModal] = useState<Modal>('');
  const s = d.series;
  const st = s.settings;
  const running = d.tasks.length > 0;
  const eps = s.episodes;
  const closed = ['done', 'cancelled'].includes(s.state);
  const failed = eps.some((e) => e.status === 'failed');
  const issues = s.plan_issues ?? [];
  const go = (p: string) => router.push(p as never);
  const close = () => setModal('');

  const skip = async () => {
    if (await confirm({ title: 'Bỏ qua tập này?', confirmLabel: 'Bỏ qua',
      text: 'Series chạy tiếp tập sau. Tập đang làm dở thì job của nó bị huỷ; tập lỗi thì job vẫn giữ (làm lại sau được).' })) act({ action: 'skip' });
  };
  const cancel = async () => {
    if (await confirm({ title: `Huỷ series ${s.id}?`, confirmLabel: 'Huỷ series', danger: true,
      text: 'Kế hoạch được giữ để xem lại, nhưng series không chạy nữa.' })) act({ action: 'cancel' });
  };
  const captions = async () => {
    try {
      const r = await seriesCaptions(s.id);
      await copyText(r.text, `Đã sao chép caption ${r.episodes} tập (theo thứ tự đăng).`);
    } catch (e) {
      toast(`Không sao chép được: ${(e as Error).message}`, { type: 'error' });
    }
  };
  const change = (m: Modal, label = 'đổi') => <TextLink small label={label} onPress={() => setModal(m)} />;
  const line = 'text-xs text-slate-500';
  const ch = d.channel;
  return (
    <View testID="series-header" className="gap-2">
      <View className="flex-row flex-wrap items-center gap-2">
        <TextLink small label="← Series" onPress={() => go('/series')} />
        <Text className="font-mono text-xs text-slate-500">{s.id}</Text>
        <StateChip state={running ? 'planning' : s.state} />
        {st.mode === 'story' ? <Chip label="📖 Truyện nhiều tập" tone="indigo" /> : null}
        {st.pipeline === 'animation' ? <Chip label={`🎭 Hoạt hình · ${(st.cast ?? []).join(', ')} · ${st.aspect || '9:16'}`} tone="indigo" /> : null}
      </View>
      <Text className="text-lg font-semibold text-slate-900 dark:text-slate-100">{s.title || s.theme}</Text>
      {s.state === 'approved' && !eps.some((e) => e.job) ? (
        <Text className="text-sm text-emerald-700 dark:text-emerald-300">
          {d.runner_busy ? `⏳ Chờ chạy: runner đang bận #${d.runner_busy.job}${d.runner_busy.stage ? ` · ${stageLabel(d.runner_busy.stage)}` : ''} — runner làm 1 việc một lúc, xong bước đó là tạo tập 1.`
            : '⏳ Runner tạo tập 1 trong vài giây.'}
        </Text>
      ) : null}
      <Text className="text-sm text-slate-500">
        {s.theme} · {st.episodes} tập × {st.duration_s}s · {st.audience}{st.channel ? ` · 📺 ${st.channel}` : ''}{st.character ? ` · 👤 ${st.character}` : ''}{st.voice ? ` · 🎙 ${st.voice}` : ''}
        {' · '}{st.auto_approve ? '🤖 tự duyệt các tập' : 'duyệt từng tập'}
      </Text>
      {ACTIVE.includes(s.state) ? <Text className="text-sm text-slate-700 dark:text-slate-300">{totalsLine(d.totals)}</Text> : null}
      <Text className={line}>
        {ACTIVE.includes(s.state) ? '' : estimateLine(st.episodes, d.estimate)}
        {d.usage ? `${ACTIVE.includes(s.state) ? '' : ' · '}lập kế hoạch: ${d.usage.calls ?? 0} lần gọi, ${tokens(d.usage.tokens)} token` : ''}
      </Text>
      {issues.length ? (
        <View testID="plan-issues" className="gap-0.5 rounded-lg border border-red-500/30 bg-red-500/5 p-2.5">
          <Text className="text-xs font-semibold text-red-600 dark:text-red-400">Kế hoạch chưa đạt ({issues.length})</Text>
          {issues.map((i) => <Text key={i} className="text-xs text-red-600 dark:text-red-400">✘ {i}</Text>)}
          {modelFailed(s) ? (
            <View className="flex-row flex-wrap items-center gap-2 pt-1.5">
              <Text className="text-xs text-slate-600 dark:text-slate-300">Lỗi từ model / provider ({engineLine(st)}) — đổi sang model khác rồi lập lại:</Text>
              <Button small kind="primary" icon={Brain} label="Đổi model & lập lại" onPress={() => setModal('engine')} />
            </View>
          ) : null}
        </View>
      ) : null}
      <Advice s={s} running={running} busy={busy} onFix={(id) => act({ action: 'fix_advice', advice: id ? [id] : [], advice_rev: d.advice_rev })} />
      {d.link_warnings.length ? (
        <View className="gap-0.5 rounded-lg border border-amber-500/30 bg-amber-500/5 p-2.5">
          <Text className="text-xs font-semibold text-amber-600 dark:text-amber-400">Tập đã sửa có thể lệch với tập kề ({d.link_warnings.length})</Text>
          {d.link_warnings.map((w) => (
            <View key={`${w.job}${w.text}`} className="flex-row flex-wrap items-center gap-1">
              <Text className="text-xs text-amber-700 dark:text-amber-300">⚠ {w.text}</Text>
              <TextLink small label={`#${w.job}`} onPress={() => go(`/videos/${w.job}`)} />
            </View>
          ))}
        </View>
      ) : null}
      <View className="flex-row flex-wrap items-center gap-1">
        <Text className={line}>🔁 Tập lỗi tự chạy lại {(st.auto_retry ?? 2) ? `${st.auto_retry ?? 2} lần` : 'không'} · vẫn lỗi: {st.on_fail === 'skip' ? 'bỏ qua tập, chạy tiếp' : 'tạm dừng series'}</Text>
        {change('retry')}
      </View>
      <View className="flex-row flex-wrap items-center gap-1">
        <Text className={line}>📺 Kênh: {ch.own ? '' : ch.id ? 'theo kênh mặc định — ' : 'chưa có kênh'}</Text>
        {ch.id ? <TextLink small label={ch.name || ch.id} onPress={() => go(`/channels/${ch.id}`)} /> : <TextLink small label="(tạo kênh)" onPress={() => go('/channels')} />}
        <Button small icon={Tv} label={ch.own ? 'Đổi kênh' : 'Chọn kênh'} onPress={() => setModal('channel')} testID="series-channel-btn" />
      </View>
      <View className="flex-row flex-wrap items-center gap-1">
        <Text className={line}>🎵 Nhạc nền: {d.music_label || 'theo config'}</Text>
        {closed ? null : change('music')}
      </View>
      <View className="flex-row flex-wrap items-center gap-1">
        <Text className={line}>🧠 Engine & model: {engineLine(st)}</Text>
        {closed ? null : change('engine', 'đổi model')}
      </View>
      <View className="flex-row flex-wrap items-center gap-1">
        <Text className={line}>🔤 Ngân sách: {d.budget.max_tokens ? `${tokens(d.budget.used)} / ${tokens(d.budget.max_tokens)} token${(d.budget.left ?? 1) <= 0 ? ' — đã hết' : ''}` : `${tokens(d.budget.used)} token · không giới hạn`}</Text>
        {change('budget')}
      </View>
      <View className="flex-row flex-wrap gap-2 pt-1">
        {running ? <Button icon={LoaderCircle} label="Đang lập kế hoạch — xem nhật ký" onPress={() => showLog(d.tasks[0]!.id)} testID="series-log" /> : null}
        {!running && s.state === 'review' ? (
          <Button kind="primary" icon={Play} label="Duyệt kế hoạch & chạy" disabled={!!issues.length} busy={busy}
            hint={issues.length ? 'Sửa các lỗi kế hoạch trước' : undefined} onPress={() => act({ action: 'approve_plan' })} testID="series-approve" />
        ) : null}
        {s.state === 'running' || s.state === 'approved' ? <Button icon={Pause} label="Tạm dừng series" busy={busy} onPress={() => act({ action: 'pause' })} testID="series-pause" /> : null}
        {s.state === 'paused' ? (
          <Button kind="primary" icon={Play} label="Chạy tiếp" disabled={failed} busy={busy} onPress={() => act({ action: 'resume' })} testID="series-resume"
            hint={failed ? 'Tập lỗi: chạy tiếp job đó hoặc Bỏ qua tập lỗi' : undefined} />
        ) : null}
        {['paused', 'running'].includes(s.state) && eps.some((e) => ['failed', 'created', 'running'].includes(e.status ?? '')) ? (
          <Button icon={SkipForward} label={failed ? 'Bỏ qua tập lỗi' : 'Bỏ qua tập đang làm'} onPress={() => void skip()} testID="series-skip" />
        ) : null}
        {!running && !['running', 'done', 'cancelled'].includes(s.state)
          ? <Button icon={RefreshCw} label={s.state === 'draft' ? 'Lập kế hoạch' : 'Lập lại kế hoạch'} onPress={() => setModal('replan')} testID="series-replan" /> : null}
        {modeSwitchable(s, running) && st.pipeline !== 'animation' ? (
          <Button icon={BookOpen} label={st.mode === 'story' ? 'Đổi sang series kiến thức' : 'Đổi sang series truyện'} onPress={() => setModal('mode')}
            hint="Chỉ đổi được khi chưa có tập nào được làm — kế hoạch hiện tại được cất lại, model lập kế hoạch mới" testID="series-mode-btn" />
        ) : null}
        {eps.some((e) => e.status === 'done') ? (
          <>
            <Button icon={Copy} label="Sao chép caption cả bộ" onPress={() => void captions()} testID="series-captions" />
            <Button icon={Clapperboard} label="Xem ở Video của tôi" onPress={() => go(`/videos?series=${s.id}`)} />
          </>
        ) : null}
        {!closed ? <Button kind="danger" icon={X} label="Huỷ series" onPress={() => void cancel()} testID="series-cancel" /> : null}
      </View>
      {s.state === 'approved' ? <Text className={line}>Đã duyệt — runner đang tạo tập 1 (vài giây).</Text> : null}
      {ACTIVE.includes(s.state) ? <Text className={line}>{eps.filter((e) => e.status === 'done').length}/{eps.length} tập xong · mỗi tập là 1 video thường (bấm vào tập để mở).</Text> : null}
      {modal === 'retry' ? <RetryDialog d={d} act={act} onClose={close} /> : null}
      {modal === 'engine' ? <EngineDialog d={d} act={act} onClose={close} running={running} /> : null}
      {modal === 'channel' ? <ChannelDialog d={d} act={act} onClose={close} /> : null}
      {modal === 'music' ? <MusicDialog d={d} act={act} onClose={close} /> : null}
      {modal === 'budget' ? <BudgetDialog d={d} act={act} onClose={close} /> : null}
      {modal === 'replan' || modal === 'mode' ? <NoteDialog d={d} act={act} onClose={close} mode={modal === 'mode'} /> : null}
    </View>
  );
}
