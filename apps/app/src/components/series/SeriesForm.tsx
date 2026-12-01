// "Tạo series mới" (SeriesForm of SeriesParts.js): kênh first (pre-fills audience / length / character / music / tự duyệt
// except fields changed by hand), loại, chủ đề, phác thảo, engine + model dự phòng, retry rules, budget → POST /api/series.
import { useRouter } from 'expo-router';
import { ListVideo } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { Text, View } from 'react-native';

import type { SeriesEstimate } from '@/api/types';
import { Button, Checkbox, EnginePicker, FallbackPicker, Input, Label, Select } from '@/components/ui';
import { channelOf, channelOptions, voicesOf } from '@/lib/createForm';
import {
  applySeriesChannel, checkSeries, EMPTY_SERIES, EPISODES_HINT, episodesOk, estimateLine, isChat, SERIES_PREFILL, seriesBody, usesFallbacks, type SeriesValues,
} from '@/lib/series';
import { useChannels, useCharacters, useEngines, useMusic, useVoices } from '@/queries/library';
import { useCreateSeries, useEnableSeriesPublish } from '@/queries/series';
import { SeriesAutoPublishFields } from '@/components/publish/SeriesAutoPublishFields';
import { SERIES_AUTO_OFF, seriesAutoBody, seriesAutoError, type SeriesAutoDraft } from '@/lib/publishAuto';
import { toast } from '@/stores/feedback';

import { OutlineField } from './parts';

/** engine chat: no model plans — the series page gives the prompt for the agent chat */
export function ChatWarning() {
  return (
    <Text testID="chat-warn" className="text-xs text-amber-700 dark:text-amber-300">
      💬 Engine Agent chat (mặc định của máy khi không thấy Claude CLI / local-ai-agent): không có model tự lập kế hoạch — bấm Tạo xong,
      trang series có prompt để dán vào agent chat (Claude Code / Codex mở thư mục dự án); agent lập kế hoạch, nộp và tự sửa tới khi đạt QA.
      Bước sáng tạo của từng tập cũng chờ agent chat làm, nên Tự duyệt các tập được bỏ tick (bật lại được). Muốn tự động: chọn Claude hoặc
      Local-AI + model ở trên, hoặc đặt mặc định ở Trạng thái & cấu hình → Engine & model.
    </Text>
  );
}

export function SeriesForm({ channel = '', estimate }: { channel?: string; estimate: SeriesEstimate | null | undefined }) {
  const router = useRouter();
  const channels = useChannels();
  const characters = useCharacters();
  const music = useMusic();
  const voices = useVoices();
  const engines = useEngines();
  const create = useCreateSeries();
  const publish = useEnableSeriesPublish();
  const [v, setV] = useState<SeriesValues>(EMPTY_SERIES);
  const [pub, setPub] = useState<SeriesAutoDraft>(SERIES_AUTO_OFF);
  const touched = useRef(new Set<string>());
  const filled = useRef(new Set<string>());
  const started = useRef(false);
  // engine chat (picked, or the machine's default): each step waits on the agent → tự duyệt off until ticked by hand
  const [autoMine, setAutoMine] = useState(false);

  // the channel list arrives: pick ?channel= (or the default) and pre-fill once
  useEffect(() => {
    if (!channels.data || started.current) return;
    started.current = true;
    const cid = channel && channelOf(channels.data, channel) ? channel : '';
    setV((cur) => {
      const r = applySeriesChannel(cur, channels.data, cid, touched.current, filled.current);
      filled.current = r.filled;
      return r.values;
    });
  }, [channels.data, channel]);

  const set = <K extends keyof SeriesValues>(k: K, x: SeriesValues[K]) => {
    if ((SERIES_PREFILL as readonly string[]).includes(k)) touched.current.add(k);
    setV((cur) => ({ ...cur, [k]: x }));
  };
  const pickChannel = (cid: string) => {
    const r = applySeriesChannel(v, channels.data, cid, touched.current, filled.current);
    filled.current = r.filled;
    setV(r.values);
  };

  const cat = engines.data;
  const chat = isChat(v.engine, cat);
  const story = v.mode === 'story';
  const auto = v.auto_approve && (!chat || autoMine);
  const picked = channelOf(channels.data, v.channel);
  const submit = () => {
    const bad = checkSeries(v) || seriesAutoError(pub);
    if (bad) { toast(bad, { type: 'warn' }); return; }
    create.mutate(seriesBody({ ...v, auto_approve: auto }), {
      onSuccess: (r) => {
        if (pub.on) {
          publish.mutate({ sid: r.series.id, body: seriesAutoBody(pub) }, {
            onError: (e) => toast(`Series đã tạo nhưng chưa bật được tự đăng: ${e.message} — bật lại ở Lịch đăng của series.`, { type: 'error', ms: 10000 }),
          });
        }
        toast(r.chat ? `Đã tạo series ${r.series.id} — chép prompt ở trang series, dán vào agent chat để lập kế hoạch.`
          : `Đã tạo series ${r.series.id} — đang lập kế hoạch ${r.series.episodes} tập.`, { type: 'success', ms: r.chat ? 8000 : 4000 });
        router.push(`/series/${r.series.id}` as never);
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };

  const voiceList = voicesOf(voices.data);
  const half = 'min-w-0 md:flex-1';
  return (
    <View testID="series-form" className="gap-4">
      <Label text="📺 Kênh (mọi tập)" hint={picked ? `Theo hồ sơ kênh ${picked.name || picked.id}: đã điền sẵn các ô bên dưới (sửa được).` : undefined}>
        <Select value={v.channel} options={channelOptions(channels.data)} onChange={pickChannel} disabled={!channels.data} testID="series-channel" />
      </Label>
      <Label text="Loại series" hint="Kiến thức: mỗi tập trả lời 1 câu hỏi, số liệu có nguồn. Truyện: nhân vật + cốt truyện hư cấu, mỗi tập kết bằng cliffhanger.">
        <View className="md:w-96">
          <Select value={v.mode} onChange={(x) => set('mode', x === 'story' ? 'story' : 'facts')} testID="series-mode"
            options={[{ value: 'facts', label: '📚 Kiến thức có nguồn' }, { value: 'story', label: '📖 Truyện nhiều tập (hư cấu)' }]} />
        </View>
      </Label>
      <Label text={story ? 'Ý tưởng truyện' : 'Chủ đề lớn của series'}
        hint={story ? 'Ví dụ "Chàng trai khờ và cơ hội đổi đời vì tiểu thư nhà họ Phạm" — model dựng nhân vật, bối cảnh và diễn biến từng tập.'
          : 'Ví dụ "Giấc ngủ và bộ não Gen Z" — model chia thành các tập, mỗi tập 1 câu hỏi.'}>
        <Input value={v.theme} onChangeText={(x) => set('theme', x)} maxLength={200} testID="series-theme"
          placeholder={story ? 'Chàng trai khờ và tiểu thư nhà họ Phạm' : 'Giấc ngủ và bộ não Gen Z'} />
      </Label>
      <OutlineField story={story} value={v.outline} onChange={(x) => set('outline', x)} testID="series-outline" />
      <View className="gap-4 md:flex-row">
        <View className={half}><Label text="Số tập" hint={episodesOk(v.episodes) ? '3–10'
          : <Text testID="series-episodes-error" className="text-xs text-red-600">{EPISODES_HINT}</Text>}><Input value={v.episodes} onChangeText={(x) => set('episodes', x.replace(/[^0-9]/g, ''))} keyboardType="number-pad" maxLength={2} testID="series-episodes" /></Label></View>
        <View className={half}><Label text="Độ dài mỗi tập (giây)" hint="15–180"><Input value={v.duration} onChangeText={(x) => set('duration', x.replace(/[^0-9]/g, ''))} keyboardType="number-pad" maxLength={3} testID="series-duration" /></Label></View>
        <View className={half}><Label text="Đối tượng" hint="Trống = mặc định"><Input value={v.audience} onChangeText={(x) => set('audience', x)} maxLength={200} placeholder="Gen Z Việt Nam 18–25" /></Label></View>
      </View>
      <View className="gap-4 md:flex-row">
        <View className={half}>
          <Label text="Nhân vật cố định">
            <Select value={v.character} onChange={(x) => set('character', x)}
              options={[{ value: '', label: '— Không dùng —' }, ...(characters.data ?? []).map((c) => ({ value: c.id, label: c.name || c.id }))]} />
          </Label>
        </View>
        <View className={half}>
          <Label text="Giọng đọc (cả series)">
            <Select value={voiceList.some((x) => x.id === v.voice) ? v.voice : ''} onChange={(x) => set('voice', x)} testID="series-voice"
              options={[{ value: '', label: `Theo nhân vật / mặc định (${voices.data?.tts?.voice || 'config'})` }, ...voiceList.map((x) => ({ value: x.id, label: x.label, group: x.group }))]} />
          </Label>
        </View>
        <View className={half}>
          <Label text="Nhạc nền (cả series)" hint="AI, thư viện (mỗi tập tự chọn bài) hoặc 1 bài chung cho mọi tập. Đổi được sau.">
            <Select value={v.music} onChange={(x) => set('music', x)} testID="series-music"
              options={[{ value: '', label: 'Theo config' }, { value: 'ai', label: 'AI tạo (ACE-Step)' }, { value: 'library', label: 'Thư viện — mỗi tập tự chọn bài' },
                ...(music.data ?? []).map((t) => ({ value: `track:${t.name}`, label: t.name }))]} />
          </Label>
        </View>
      </View>
      {cat ? (
        <Label text="Engine & model" hint="Dùng cho lập kế hoạch và các bước sáng tạo của mọi tập.">
          <EnginePicker cat={cat} value={{ engine: v.engine, model: v.model, claude_model: v.claude_model }} testID="series-engine"
            inherit={{ engine: cat.default?.engine, model: cat.default?.creative?.model || cat.default?.local_model }}
            onChange={(e) => { if (isChat(e.engine, cat)) setAutoMine(false); setV((cur) => ({ ...cur, ...e })); }} />
        </Label>
      ) : null}
      {chat ? <ChatWarning /> : null}
      {cat && usesFallbacks(v.engine, cat.default?.engine) ? (
        <Label text="Model dự phòng" hint="Model chính lỗi 503 / quá tải / hết quota → tự chuyển sang model này (lần lượt), không dừng series. Chỉ dùng khi engine là Local-AI.">
          <FallbackPicker cat={cat} value={v.fallbacks} onChange={(x) => set('fallbacks', x)} inherit={cat.default?.creative?.fallback_models ?? []} />
        </Label>
      ) : null}
      <View className="gap-4 md:flex-row">
        <View className={half}>
          <Label text="Tập lỗi: tự chạy lại" hint="Lỗi thoáng qua (model viết sai, QA chưa đạt, render lỗi) → chờ 1 phút rồi tự “Chạy tiếp”.">
            <Select value={v.auto_retry} onChange={(x) => set('auto_retry', x)}
              options={['0', '1', '2', '3'].map((k) => ({ value: k, label: k === '0' ? 'Không' : `${k} lần` }))} />
          </Label>
        </View>
        <View className={half}>
          <Label text="Vẫn lỗi sau các lần đó">
            <Select value={v.on_fail} onChange={(x) => set('on_fail', x === 'skip' ? 'skip' : 'pause')}
              options={[{ value: 'pause', label: 'Tạm dừng series, chờ tôi' }, { value: 'skip', label: 'Bỏ qua tập đó, chạy tập sau' }]} />
          </Label>
        </View>
      </View>
      <Label text="Giới hạn token cả series" hint="Trống = không giới hạn. Hết → series tạm dừng trước tập kế tiếp (dùng khi model trả phí).">
        <Input value={v.max_tokens} onChangeText={(x) => set('max_tokens', x.replace(/[^0-9]/g, ''))} keyboardType="number-pad" placeholder="vd 500000" className="md:w-60" />
      </Label>
      <View className="gap-3 md:flex-row">
        <View className={half}>
          <Checkbox checked={auto} onChange={(x) => { setAutoMine(true); set('auto_approve', x); }} testID="series-auto">
            <View><Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">🤖 Tự duyệt các tập</Text>
              <Text className="text-xs text-slate-500">Mỗi tập chạy thẳng tới video (góc theo kế hoạch, QA đạt thì qua).</Text></View>
          </Checkbox>
        </View>
        <View className={half}>
          <Checkbox checked={v.review_plan} onChange={(x) => set('review_plan', x)} testID="series-review">
            <View><Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">Duyệt kế hoạch trước khi chạy</Text>
              <Text className="text-xs text-slate-500">Xem / sửa danh sách tập 1 lần (khuyên dùng). Bỏ tick = chạy thẳng.</Text></View>
          </Checkbox>
        </View>
      </View>
      <SeriesAutoPublishFields value={pub} onChange={setPub} />
      <Text testID="series-estimate" className="text-xs text-brand-600 dark:text-brand-300">{estimateLine(Number(v.episodes) || 0, estimate)}</Text>
      <View className="flex-row">
        <Button kind="primary" icon={ListVideo} label={create.isPending ? 'Đang tạo…' : 'Tạo series + lập kế hoạch'} busy={create.isPending} onPress={submit} testID="series-submit" />
      </View>
    </View>
  );
}
