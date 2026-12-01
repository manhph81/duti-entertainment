// "Tạo video" (CreateView.js + CreateVideoForm.js): kênh first — picking it pre-fills audience / length / character /
// music / tự duyệt from its defaults, except fields changed by hand — then POST /api/jobs and open the new job.
// + sườn kịch bản & nhân vật (ADR-0048, not in the old UI): optional, ≤ 12000, not for a cartoon.
// /create?channel=<id> opens with that channel picked.
import { useLocalSearchParams, useRouter } from 'expo-router';
import { WandSparkles } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import type { StatusResponse } from '@/api/types';
import { musicFileUrl } from '@/api/files';
import { AudioView } from '@/components/media/Media';
import { CastPicker } from '@/components/anim/Production';
import { AutoPublishFields } from '@/components/publish/AutoPublishFields';
import { OutlineField } from '@/components/series/parts';
import { Button, Checkbox, EnginePicker, Input, Label, PageHeader, Radio, Select, TextLink } from '@/components/ui';
import { ANIM_MODES, forChildren, KIDS_AUDIENCE, kidsChannelNote, LESSON_KINDS, toggleCast, TOPIC_LABEL, type AnimMode, type LessonKind } from '@/lib/anim';
import { applyChannel, channelOf, channelOptions, checkValues, dropMissingTrack, EMPTY, englishVideo, LANGUAGES, LONG_PRESETS, LONG_STORY_MAX_S, longEstimate, PREFILL, SHORT_MAX_S, toBody, VIDEO_KINDS, voicesOf, type CreateValues, type VideoKind } from '@/lib/createForm';
import { duration as mmss, quotaFull, quotaText } from '@/lib/format';
import { AUTO_OFF, autoPublishBody, autoPublishError, type AutoPublishDraft } from '@/lib/publishAuto';
import { useAnim } from '@/queries/anim';
import { useCreateJob } from '@/queries/jobs';
import { useChannels, useCharacters, useEngines, useMusic, useVoices } from '@/queries/library';
import { useCapability, useStatus } from '@/queries/system';
import { toast } from '@/stores/feedback';

const MODE: Record<string, [string, string]> = {
  claude: ['Claude CLI', 'Runner gọi claude -p cho các bước sáng tạo — chạy tự động.'],
  local: ['Model local', 'Runner gọi ~/local-ai-agent/chat.sh (Ollama). Chậm hơn, nên đọc lại research và kịch bản.'],
  chat: ['Chat', 'Runner dừng ở mỗi bước sáng tạo, chờ agent trong cửa sổ chat ("làm tiếp job <id>").'],
};

/** Who does the creative steps + today's quota + the approval gates */
export function ModeInfo({ status }: { status: StatusResponse | undefined }) {
  const [name, text] = MODE[status?.creative_mode ?? ''] ?? ['…', 'Đang đọc trạng thái gateway…'];
  const q = status?.quota;
  const full = quotaFull(q);
  const line = 'text-xs text-slate-600 dark:text-slate-400';
  return (
    <View testID="mode-info" className="gap-1 rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900/60">
      <Text className={line}>Bước sáng tạo (Brief, Research, Góc video, Kịch bản, Cảnh, Caption): <Text className="font-semibold">{name}</Text> — {text}</Text>
      <Text className={line}>Giọng · ảnh · nhạc, Dựng, Render: chạy trên máy (VieNeu-TTS, Z-Image, ACE-Step/thư viện, FFmpeg) — không dùng AI chat.</Text>
      {q ? <Text className={full ? 'text-xs text-amber-600 dark:text-amber-400' : line}>Hôm nay: {quotaText(q)} video{q.limit == null ? ' (không giới hạn)' : ''}{full ? ' — đã đủ, job mới xếp hàng chạy sáng mai.' : ''}</Text> : null}
      <Text className={line}>Cổng duyệt: {(status?.gates ?? []).join(', ') || '—'} · duyệt ngay trong UI hoặc trên LINE.</Text>
    </View>
  );
}

export default function Create() {
  const params = useLocalSearchParams<{ channel?: string }>();
  const router = useRouter();
  const channels = useChannels();
  const characters = useCharacters();
  const music = useMusic();
  const voices = useVoices();
  const engines = useEngines();
  const status = useStatus();
  const create = useCreateJob();
  const animOn = useCapability('media.cpu') !== false;             // render of a cartoon (anim_render: media.cpu, ADR-0011)
  const anim = useAnim();                                           // the puppets for 🎬 Hoạt hình 2D
  const [raw, setV] = useState<CreateValues>(EMPTY);
  // the channel's track is no longer in the library: the form asks at the music step instead (and says why)
  const missing = dropMissingTrack(raw, music.data?.map((t) => t.name));
  const v = missing?.values ?? raw;
  const goneTrack = missing?.gone ?? '';
  const [auto, setAuto] = useState<AutoPublishDraft>(AUTO_OFF);
  const touched = useRef(new Set<string>());
  const filled = useRef(new Set<string>());
  const started = useRef(false);

  const tracks = music.data ?? [];
  const chars = characters.data ?? [];
  const lang = englishVideo(raw) ? 'en' : 'vi';                    // English: a 📖 story (ADR-0049), a 🎭 cartoon (ADR-0062)
  const voiceList = voicesOf(voices.data, lang);

  // the channel list arrives: pick ?channel= (or the default) and pre-fill once; with tracks, a track is the default music
  useEffect(() => {
    if (!channels.data || started.current) return;
    started.current = true;
    const cid = params.channel && channelOf(channels.data, params.channel) ? params.channel : '';
    setV((cur) => {
      const r = applyChannel(cur, channels.data, cid, touched.current, filled.current);
      filled.current = r.filled;
      return r.values;
    });
  }, [channels.data, params.channel]);
  useEffect(() => {
    const first = music.data?.[0]?.name;
    if (!first) return;
    setV((cur) => (touched.current.has('music') || filled.current.has('music') || cur.music ? cur
      : { ...cur, music: 'track', music_track: cur.music_track || first }));
  }, [music.data]);

  const set = <K extends keyof CreateValues>(k: K, val: CreateValues[K]) => {
    if ((PREFILL as readonly string[]).includes(k)) touched.current.add(k);
    setV((cur) => ({ ...cur, [k]: val }));
  };
  const pickChannel = (cid: string) => {
    const r = applyChannel(v, channels.data, cid, touched.current, filled.current);
    filled.current = r.filled;
    setV(r.values);
  };

  const submit = () => {
    const bad = checkValues(v) || autoPublishError(auto);
    if (bad) {
      toast(bad, { type: 'warn' });
      return;
    }
    create.mutate({ ...toBody(v), publish_auto: autoPublishBody(auto) }, {
      onSuccess: (r) => {
        toast([r.reply, ...r.notes].join('\n'), { type: 'success', ms: 7000 });
        router.replace(`/videos/${r.job}` as never);
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };

  const kinds = VIDEO_KINDS.filter((k) => k.value !== 'animation' || animOn);
  const story = v.kind === 'story';
  const cartoon = v.kind === 'animation';
  const picked = channelOf(channels.data, v.channel);
  const ch = chars.find((c) => c.id === v.character);
  const voiceFallback = lang === 'en' ? `mặc định tiếng Anh: ${voices.data?.tts?.en?.voice || 'af_heart'}`
    : ch?.voice ? `giọng của nhân vật ${ch.name || ch.id}: ${ch.voice}` : `mặc định: ${voices.data?.tts?.voice || 'config'}`;
  const musicModes: ['track' | '' | 'ai', string, string][] = [
    ...(tracks.length ? [['track', 'Chọn bài trong thư viện', 'Tới bước nhạc (đã có kịch bản → biết video dài bao nhiêu) tự cắt đoạn hay nhất của bài. Đổi đoạn/bài ở bước duyệt contact sheet.'] as ['track', string, string]] : []),
    ['', 'Hỏi khi tới bước nhạc', 'Bot gửi danh sách nhạc trong thư viện + gợi ý đoạn cắt (LINE), không chọn thì AI tạo.'],
    ['ai', 'AI tạo nhạc (ACE-Step)', 'Không hỏi. Lần đầu tải model ~10 GB, tạo nhạc mất lâu.'],
  ];

  return (
    <ScrollView className="flex-1" contentContainerClassName="p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <View className="mx-auto w-full max-w-2xl gap-5">
        <PageHeader title="Tạo video mới"
          subtitle="Giống nhắn LINE “video <chủ đề> | <đối tượng> | <giây>”: runner làm research → 3 góc video để bạn chọn → kịch bản → cảnh → ảnh, nhạc → render." />
        <View testID="create-form" className="gap-5 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <Label text="📺 Kênh" hint={!channels.data ? 'Đang tải danh sách kênh…'
            : picked ? `Theo hồ sơ kênh ${picked.name || picked.id}: đã điền sẵn các ô bên dưới (sửa được).`
            : !(channels.data.channels ?? []).length ? 'Chưa có kênh nào — tạo kênh (UI cũ → Kênh) để mọi video dùng chung khán giả, giọng điệu, look, hashtag.' : undefined}>
            <Select value={v.channel} options={channelOptions(channels.data)} onChange={pickChannel} disabled={!channels.data} testID="channel" />
          </Label>
          <Label text="Loại video" hint={kinds.find((k) => k.value === v.kind)?.hint}>
            <View className="md:w-96">
              <Select value={v.kind} onChange={(x) => set('kind', x as VideoKind)} testID="video-kind"
                options={kinds.map((k) => ({ value: k.value, label: k.label }))} />
            </View>
          </Label>
          {story || cartoon ? (                                     // ngôn ngữ của video: truyện lẻ (ADR-0049), hoạt hình (ADR-0062)
            <Label text="Ngôn ngữ" hint={LANGUAGES.find((l) => l.value === v.language)?.hint}>
              <View className="md:w-60">
                <Select value={v.language} onChange={(x) => set('language', x === 'en' ? 'en' : 'vi')} testID="language"
                  options={LANGUAGES.map((l) => ({ value: l.value, label: l.label }))} />
              </View>
            </Label>
          ) : null}
          {cartoon ? (                                              // 4 kinds of a cartoon (ADR-0053 K4)
            <View className="gap-3 md:flex-row">
              <View className="md:w-60"><Label text="Loại hoạt hình">
                <Select value={v.anim_mode} onChange={(x) => set('anim_mode', x as AnimMode)} options={ANIM_MODES} testID="anim-mode" />
              </Label></View>
              {v.anim_mode === 'lesson' ? (
                <View className="md:w-80"><Label text="Nhóm bài">
                  <Select value={v.lesson_kind} onChange={(x) => set('lesson_kind', x as LessonKind)} options={LESSON_KINDS} testID="anim-lesson-kind" />
                </Label></View>
              ) : null}
            </View>
          ) : null}
          {cartoon && kidsChannelNote(v.anim_mode, picked) ? (
            <Text testID="anim-kids-channel" className="text-xs text-amber-600">{kidsChannelNote(v.anim_mode, picked)}</Text>
          ) : null}
          <Label text={story ? 'Ý tưởng truyện' : cartoon && v.anim_mode !== 'facts' ? TOPIC_LABEL[v.anim_mode] : 'Chủ đề'}
            hint={story ? 'Ví dụ "Chàng shipper giao nhầm bánh cưới cho tiểu thư nhà giàu" — model dựng nhân vật, diễn biến, twist và kết.'
              : cartoon ? 'Ví dụ "Vì sao rùa rụt cổ vào mai?" — các nhân vật hoạt hình kể và diễn.'
              : 'Cụ thể, có góc nhìn — ví dụ "Thức trắng 1 đêm, não mất gì?"'}>
            <Input value={v.topic} onChangeText={(x) => set('topic', x)} maxLength={200} testID="topic"
              placeholder={story ? 'Chàng shipper giao nhầm bánh cưới' : cartoon ? 'Vì sao rùa rụt cổ vào mai?' : 'Đêm nay khi bạn ngủ, não bạn làm gì?'} />
          </Label>
          {cartoon ? null : (                                       // sườn kịch bản & nhân vật (ADR-0048)
            <OutlineField single story={story} value={v.outline} onChange={(x) => set('outline', x)} testID="create-outline" />
          )}
          {cartoon ? (
            <View testID="anim-fields" className="gap-3">
              {anim.data ? <CastPicker puppets={anim.data.puppets} cast={v.cast} english={lang === 'en'} onToggle={(id) => set('cast', toggleCast(v.cast, id))} />
                : <Text className="text-xs text-slate-500">Đang tải nhân vật hoạt hình…</Text>}
              <Label text="Khung hình">
                <View className="md:w-60">
                  <Select value={v.aspect} onChange={(x) => set('aspect', x === '16:9' ? '16:9' : '9:16')} testID="aspect"
                    options={[{ value: '9:16', label: '9:16 dọc (Shorts / Reels / TikTok)' }, { value: '16:9', label: '16:9 ngang (YouTube)' }]} />
                </View>
              </Label>
              <TextLink small label="Duyệt / thêm nhân vật: Làm hoạt hình 2D → Nhân vật" onPress={() => router.push('/anim?tab=nhan-vat' as never)} testID="open-puppets" />
            </View>
          ) : null}
          <View className="gap-4 md:flex-row">
            <View className="md:flex-1">
              <Label text="Đối tượng người xem" hint={cartoon && forChildren(v.anim_mode) ? `Để trống = ${KIDS_AUDIENCE}.` : 'Để trống = mặc định trong config (jobs.default_audience).'}>
                <Input value={v.audience} onChangeText={(x) => set('audience', x)} maxLength={200} placeholder="Gen Z Việt Nam 18–25" testID="audience" />
              </Label>
            </View>
            <View className="md:w-40">
              <Label text="Độ dài (giây)" hint={story ? `15–${LONG_STORY_MAX_S} (truyện dài tới 12 phút)` : `15–${SHORT_MAX_S}`}>
                <Input value={v.duration} onChangeText={(x) => set('duration', x.replace(/[^0-9]/g, ''))} keyboardType="number-pad" maxLength={3} testID="duration" />
              </Label>
            </View>
          </View>
          {story ? (
            <View className="gap-2" testID="duration-long">
              <View className="flex-row flex-wrap items-center gap-2">
                <Text className="text-xs text-slate-600 dark:text-slate-400">Truyện dài:</Text>
                {LONG_PRESETS.map((s) => (
                  <Button key={s} small kind={Number(v.duration) === s ? 'primary' : 'ghost'} label={`${s / 60} phút`}
                    onPress={() => set('duration', String(s))} testID={`duration-long-${s}`} />
                ))}
              </View>
              {longEstimate(Number(v.duration), undefined, lang) ? (
                <Text className="text-xs text-amber-700 dark:text-amber-400" testID="duration-long-estimate">{longEstimate(Number(v.duration), undefined, lang)}</Text>
              ) : null}
            </View>
          ) : null}
          {cartoon ? null : (<>
          <Label text="Nhân vật cố định" hint={chars.length ? 'Mọi cảnh có người sẽ là nhân vật này (mô tả + seed, LoRA nếu đã train).' : 'Chưa có nhân vật nào trong library/characters/.'}>
            <Select value={v.character} disabled={!chars.length} onChange={(x) => set('character', x)}
              options={[{ value: '', label: '— Không dùng —' }, ...chars.map((c) => ({ value: c.id, label: `${c.name || c.id}${c.lora ? ' · có LoRA' : ''}` }))]} />
          </Label>
          <Label text="Giọng đọc" hint={lang === 'en' ? 'Giọng tiếng Anh Kokoro-82M (cài một lần: ./scripts/tts_en.sh install).'
            : voiceList.length ? 'Chọn từ VieNeu-TTS, ZeroTTS hoặc Kokoro · English. Nghe thử ở Kho giọng; đổi sau được ở bước Giọng · ảnh · nhạc.' : 'Chưa có danh sách giọng — mở Kho giọng → Tải danh sách giọng.'}>
            <Select value={voiceList.some((x) => x.id === v.voice) ? v.voice : ''} onChange={(x) => set('voice', x)} testID="voice"
              options={[{ value: '', label: `Theo ${voiceFallback}` }, ...voiceList.map((x) => ({ value: x.id, label: x.label, group: x.group }))]} />
          </Label>
          <View className="gap-2">
            <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Nhạc nền</Text>
            {musicModes.map(([mode, title, hint]) => (
              <View key={mode || 'ask'} className="gap-2">
                <Radio checked={v.music === mode} onPress={() => set('music', mode)} title={title} hint={hint} />
                {mode === 'track' && v.music === 'track' ? (
                  <View className="ml-6 gap-2">
                    <Select value={v.music_track || tracks[0]?.name || ''} onChange={(x) => set('music_track', x)} testID="music-track"
                      options={tracks.map((t) => ({ value: t.name, label: `${t.name}${t.duration_s ? ` · ${mmss(t.duration_s)}` : ''}` }))} />
                    {v.music_track ? <AudioView src={musicFileUrl(v.music_track)} /> : null}
                  </View>
                ) : null}
              </View>
            ))}
            {goneTrack ? (
              <Text testID="music-gone" className="text-xs text-amber-600 dark:text-amber-400">
                Bài “{goneTrack}” của kênh không còn trong thư viện nhạc — chuyển sang hỏi khi tới bước nhạc.
              </Text>
            ) : null}
            {tracks.length ? null : <Text className="text-xs text-slate-500">Thư viện nhạc trống — thêm bài ở trang Thư viện nhạc để chọn ngay ở đây.</Text>}
          </View>
          </>)}
          {engines.data ? (
            <Label text="Engine & model cho job này" hint="Trống = theo mặc định ở trang Trạng thái. Bước nào dùng AI chat: Brief, Research, Góc video, Kịch bản, Cảnh, Caption.">
              <EnginePicker cat={engines.data} value={{ engine: v.engine, model: v.model, claude_model: v.claude_model }}
                inherit={{ engine: engines.data.default?.engine, model: engines.data.default?.creative?.model || engines.data.default?.local_model }}
                onChange={(e) => setV((cur) => ({ ...cur, ...e }))} />
            </Label>
          ) : null}
          <View className="gap-1 rounded-lg border border-indigo-500/30 bg-indigo-500/5 p-3">
            <Checkbox checked={v.auto_approve} onChange={(x) => set('auto_approve', x)} testID="auto-approve">
              <Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">🤖 Tự duyệt — ra video luôn, không dừng chờ duyệt</Text>
            </Checkbox>
            {['• Góc video: tự chọn góc model đề xuất.', '• Kịch bản, Cảnh: tự qua khi QA đạt (chưa đạt thì model tự sửa lại).',
              '• Nhạc nền: bài đã chọn ở trên; “Hỏi khi tới bước nhạc” thì theo config (thư viện: bài + đoạn được gợi ý đầu tiên).',
              '• Giọng · ảnh · nhạc, Render: tự qua khi đủ asset / QA video đạt.',
              'Lịch sử ghi “tự duyệt” (không phải người duyệt). Bước nào cũng sửa / làm lại được sau; tắt ở trang chi tiết video.'].map((t) => (
              <Text key={t} className="ml-7 text-xs text-slate-500">{t}</Text>
            ))}
          </View>
          <AutoPublishFields value={auto} onChange={setAuto} channel={v.channel} />
          <ModeInfo status={status.data} />
          <View className="flex-row items-center gap-3">
            <Button kind="cta" icon={WandSparkles} label={create.isPending ? 'Đang tạo…' : 'Tạo video'} busy={create.isPending} onPress={submit} testID="create-submit" />
            <TextLink label="Huỷ" onPress={() => router.push('/videos' as never)} />
          </View>
        </View>
      </View>
    </ScrollView>
  );
}
