// Làm hoạt hình 2D · Phông + Sản xuất (components/anim/Production.js, docs/ANIMATION-PLAN.md A6).
// Phông: each square background as the 9:16 and the 16:9 video show it (object-fit cover, bottom / 76 %).
// Sản xuất: topic → 1 video (POST /api/jobs, pipeline animation) or a series (POST /api/series), the cast (approved
// puppets only), format, length, channel, engine & model (as Tạo video / Series); the list of cartoon jobs (→ /anim/job/<id>)
// and cartoon series.
import { useRouter } from 'expo-router';
import { Clapperboard, ListVideo, Pencil } from 'lucide-react-native';
import { useState } from 'react';
import { Image, Platform, Pressable, Text, View } from 'react-native';

import { animBackgroundUrl, animPuppetImg } from '@/api/files';
import type { AnimOverview, Puppet } from '@/api/types';
import { EmptyState } from '@/components/states';
import { Button, Card, Checkbox, EnginePicker, FallbackPicker, Input, Label, Select, TextLink } from '@/components/ui';
import {
  ANIM_MODES, BG_LABEL, castOff, forChildren, jobNext, KIDS_AUDIENCE, kidsChannelNote, LESSON_KINDS, NEW_ANIM, newAnimError, newAnimRequest, progressPct,
  toggleCast, TOPIC_LABEL, type AnimMode, type LessonKind, type NewAnim,
} from '@/lib/anim';
import { AutoPublishFields } from '@/components/publish/AutoPublishFields';
import { SeriesAutoPublishFields } from '@/components/publish/SeriesAutoPublishFields';
import {
  AUTO_OFF, autoPublishBody, autoPublishError, SERIES_AUTO_OFF, seriesAutoBody, seriesAutoError, type AutoPublishDraft, type SeriesAutoDraft,
} from '@/lib/publishAuto';
import { LANGUAGES } from '@/lib/createForm';
import { EPISODES_HINT, episodesOk, usesFallbacks } from '@/lib/series';
import { useNewAnim } from '@/queries/anim';
import { useChannels, useEngines } from '@/queries/library';
import { useEnableSeriesPublish } from '@/queries/series';
import { toast } from '@/stores/feedback';

const PAPER = '#fbf6ec';
// web: the 16:9 crop shows the band at 76 % from the top, as studio/puppet.py does
const WIDE_CROP = Platform.OS === 'web' ? ({ objectPosition: '50% 76%' } as object) : {};
const TALL_CROP = Platform.OS === 'web' ? ({ objectPosition: '50% 100%' } as object) : {};

export function BackgroundsTab({ d }: { d: AnimOverview }) {
  return (
    <View className="gap-3">
      <Text className="text-xs text-slate-500">
        Mỗi phông là 1 file vuông 1920×1920 dùng cho cả 2 khổ: dọc 9:16 lấy cột giữa, ngang 16:9 lấy dải giữa–dưới.
        Vẽ lại: python3 scripts/anim_backgrounds.py library/animation/backgrounds
      </Text>
      <View className="gap-4 sm:flex-row sm:flex-wrap">
        {d.backgrounds.map((bg) => (
          <View key={bg} className="gap-2 rounded-xl border border-slate-200 p-3 sm:w-[48%] xl:w-[31%] dark:border-slate-800" testID={`bg-${bg}`}>
            <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">{BG_LABEL[bg] || bg} <Text className="font-mono text-[11px] text-slate-500">{bg}</Text></Text>
            <View className="flex-row items-end gap-2">
              <Image source={{ uri: animBackgroundUrl(bg) }} accessibilityLabel={`${bg} 9:16`} resizeMode="cover" style={[{ width: '27%', aspectRatio: 9 / 16, borderRadius: 4 }, TALL_CROP]} />
              <Image source={{ uri: animBackgroundUrl(bg) }} accessibilityLabel={`${bg} 16:9`} resizeMode="cover" style={[{ flex: 1, aspectRatio: 16 / 9, borderRadius: 4 }, WIDE_CROP]} />
            </View>
          </View>
        ))}
      </View>
    </View>
  );
}

export function CastPicker({ puppets, cast, onToggle, english = false }: {
  puppets: Puppet[]; cast: string[]; onToggle: (id: string) => void;
  /** an English cartoon (ADR-0062): only characters with an English (Kokoro) voice */
  english?: boolean;
}) {
  return (
    <View className="gap-1">
      <Text className="text-xs text-slate-500">
        {english ? 'Dàn nhân vật (2–4, đã duyệt và có giọng tiếng Anh — chọn ở tab Nhân vật)' : 'Dàn nhân vật (2–4, chỉ nhân vật đã duyệt — bấm vào ảnh để chọn)'}
      </Text>
      <View className="flex-row flex-wrap gap-2">
        {puppets.filter((p) => !p.error).map((p) => {
          const off = castOff(p, english);
          const on = cast.includes(p.id);
          return (
            <Pressable key={p.id} accessibilityRole="checkbox" accessibilityState={{ checked: on, disabled: off }} disabled={off} onPress={() => onToggle(p.id)}
              accessibilityHint={off ? (english && p.voice ? 'Chưa có giọng tiếng Anh — chọn ở tab Nhân vật' : 'Chưa duyệt / chưa có giọng — duyệt ở tab Nhân vật')
                : `${p.species || ''} · giọng ${english ? p.voice_en : p.voice}`} testID={`cast-${p.id}`}
              className={`w-24 overflow-hidden rounded-xl border-2 ${on ? 'border-indigo-500' : 'border-slate-200 dark:border-slate-800'} ${off ? 'opacity-40' : ''}`}>
              {p.avatar_v ? (
                <Image source={{ uri: animPuppetImg(p.id, 'avatar', p.avatar_v) }} accessibilityLabel={p.name} resizeMode="contain" style={{ width: '100%', aspectRatio: 5 / 6, backgroundColor: PAPER }} />
              ) : <View className="items-center justify-center" style={{ aspectRatio: 5 / 6, backgroundColor: PAPER }}><Text className="text-xs text-slate-400">{p.name}</Text></View>}
              <View className="px-1.5 py-1">
                <Text className="text-center text-xs font-bold text-slate-800 dark:text-slate-200">{on ? '☑ ' : ''}{p.name}</Text>
                {off ? <Text className="text-center text-[10px] text-amber-600">{english && p.voice && p.status !== 'draft' ? 'chưa có giọng EN' : 'nháp'}</Text>
                  : p.species ? <Text numberOfLines={1} className="text-center text-[10px] text-slate-500">{p.species}</Text> : null}
              </View>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

function NewAnimForm({ d }: { d: AnimOverview }) {
  const router = useRouter();
  const channels = useChannels();
  const engines = useEngines();
  const cat = engines.data;
  const create = useNewAnim();
  const publish = useEnableSeriesPublish();
  const [f, setF] = useState<NewAnim>(NEW_ANIM);
  const [pubVideo, setPubVideo] = useState<AutoPublishDraft>(AUTO_OFF);         // tự đăng (ADR-0036)
  const [pubSeries, setPubSeries] = useState<SeriesAutoDraft>(SERIES_AUTO_OFF);
  const set = (p: Partial<NewAnim>) => setF((x) => ({ ...x, ...p }));
  const chs = channels.data?.channels ?? [];
  // not picked yet: the channel "hoat-hinh" when it exists (Production.js), else the default channel
  const channel = f.channel ?? (chs.some((c) => c.id === 'hoat-hinh') ? 'hoat-hinh' : '');
  const series = f.kind === 'series';
  const picked = chs.find((c) => c.id === (channel || channels.data?.default));     // '' = the default channel
  const kidsNote = kidsChannelNote(f.mode, picked);
  const submit = () => {
    const form = { ...f, channel };
    const bad = newAnimError(form) || (series ? seriesAutoError(pubSeries) : autoPublishError(pubVideo));
    if (bad) { toast(bad, { type: 'warn' }); return; }
    const req = newAnimRequest(form);
    create.mutate(req.kind === 'video' ? { ...req, body: { ...req.body, publish_auto: autoPublishBody(pubVideo) } } : req, {
      onSuccess: (r) => {
        if (r.kind === 'series' && pubSeries.on) {
          publish.mutate({ sid: r.series.id, body: seriesAutoBody(pubSeries) }, {
            onError: (e) => toast(`Series đã tạo nhưng chưa bật được tự đăng: ${e.message} — bật lại ở Lịch đăng của series.`, { type: 'error', ms: 10000 }),
          });
        }
        if (r.kind === 'series') {
          toast(form.engine || form.model ? 'Đã tạo series (chưa lập kế hoạch) — bấm Lập kế hoạch.'
            : 'Đã tạo series (chưa lập kế hoạch) — chọn engine & model rồi bấm Lập kế hoạch.', { type: 'success', ms: 8000 });
          router.push(`/series/${r.series.id}`);
        } else {
          toast(`Đã tạo tập #${r.job}.`, { type: 'success' });
          setF(NEW_ANIM);                                        // a new video starts from an empty form
          setPubVideo(AUTO_OFF);
        }
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 9000 }),
    });
  };
  return (
    <Card testID="anim-new">
      <View className="flex-row flex-wrap items-end gap-3">
        <View className="w-56"><Label text="Loại video"><Select value={f.mode} onChange={(v) => set({ mode: v as AnimMode })}
          options={ANIM_MODES} testID="anim-mode" /></Label></View>
        {f.mode === 'lesson' ? (
          <View className="w-72"><Label text="Nhóm bài"><Select value={f.lessonKind} onChange={(v) => set({ lessonKind: v as LessonKind })}
            options={LESSON_KINDS} testID="anim-lesson-kind" /></Label></View>
        ) : null}
        <View className="w-48"><Label text="Ngôn ngữ"><Select value={f.language} onChange={(v) => set({ language: v === 'en' ? 'en' : 'vi' })}
          options={LANGUAGES.map((l) => ({ value: l.value, label: l.label }))} testID="anim-language" /></Label></View>
      </View>
      {f.language === 'en' ? (
        <Text className="text-xs text-slate-500" testID="anim-language-note">
          Lời thoại, phụ đề, chữ trên cảnh, caption tiếng Anh; mỗi nhân vật đọc bằng giọng Kokoro của mình (tab Nhân vật).{f.mode === 'lesson' ? ' Bài dạy chữ / số tiếng Anh.' : ''}
        </Text>
      ) : null}
      <Label text={TOPIC_LABEL[f.mode]}>
        <Input value={f.topic} onChangeText={(topic) => set({ topic })} maxLength={200} placeholder={f.mode === 'facts' ? 'Vì sao hamster phồng má?' : undefined} testID="anim-topic" />
      </Label>
      <CastPicker puppets={d.puppets} cast={f.cast} english={f.language === 'en'} onToggle={(id) => set({ cast: toggleCast(f.cast, id) })} />
      <View className="flex-row flex-wrap items-end gap-3">
        <View className="w-40"><Label text="Làm"><Select value={f.kind} onChange={(v) => set({ kind: v as NewAnim['kind'] })}
          options={[{ value: 'video', label: '1 video' }, { value: 'series', label: 'Series nhiều tập' }]} testID="anim-kind" /></Label></View>
        {f.kind === 'series' ? (
          <View className="w-28"><Label text="Số tập (3–10)" hint={episodesOk(f.episodes) ? undefined
            : <Text testID="anim-episodes-error" className="text-xs text-red-600">{EPISODES_HINT}</Text>}>
            <Input value={f.episodes} onChangeText={(x) => set({ episodes: x.replace(/[^0-9]/g, '') })} keyboardType="number-pad" maxLength={2} testID="anim-episodes" />
          </Label></View>
        ) : null}
        <View className="w-36"><Label text="Khổ"><Select value={f.aspect} onChange={(v) => set({ aspect: v as NewAnim['aspect'] })}
          options={[{ value: '9:16', label: 'Dọc 9:16' }, { value: '16:9', label: 'Ngang 16:9' }]} /></Label></View>
        <View className="w-24"><Label text="Giây / tập"><Input value={f.duration} onChangeText={(duration) => set({ duration })} keyboardType="number-pad" maxLength={3} /></Label></View>
        <View className="w-48"><Label text="Kênh"><Select value={channel} onChange={(v) => set({ channel: v })}
          options={[{ value: '', label: 'Kênh mặc định' }, ...chs.map((c) => ({ value: c.id, label: c.name || c.id }))]} /></Label></View>
        <Checkbox checked={f.auto} onChange={(auto) => set({ auto })}>Tự duyệt khi đạt QA</Checkbox>
      </View>
      {kidsNote ? <Text testID="anim-kids-channel" className="text-xs text-amber-600">{kidsNote}</Text> : null}
      <Label text={forChildren(f.mode) ? `Người xem (trống = ${KIDS_AUDIENCE})` : 'Người xem (trống = theo kênh)'}>
        <Input value={f.audience} onChangeText={(audience) => set({ audience })} maxLength={200} testID="anim-audience" />
      </Label>
      {cat ? (
        <Label text={series ? 'Engine & model cho series' : 'Engine & model cho job này'}
          hint={`Trống = theo mặc định ở trang Trạng thái. Bước nào dùng AI chat: Brief, Research, Góc video, Kịch bản, Phân cảnh, Caption${series ? ' — và lập kế hoạch series' : ''}.`}>
          <EnginePicker cat={cat} value={{ engine: f.engine, model: f.model, claude_model: f.claude_model }} testID="anim-engine"
            inherit={{ engine: cat.default?.engine, model: cat.default?.creative?.model || cat.default?.local_model }}
            onChange={(e) => set(e)} />
        </Label>
      ) : null}
      {cat && series && usesFallbacks(f.engine, cat.default?.engine) ? (
        <Label text="Model dự phòng" hint="Model chính lỗi 503 / quá tải / hết quota → tự chuyển sang model này (lần lượt), không dừng series. Chỉ dùng khi engine là Local-AI.">
          <FallbackPicker cat={cat} value={f.fallbacks} onChange={(fallbacks) => set({ fallbacks })} inherit={cat.default?.creative?.fallback_models ?? []} testID="anim-fallback" />
        </Label>
      ) : null}
      {series ? <SeriesAutoPublishFields value={pubSeries} onChange={setPubSeries} />
        : <AutoPublishFields value={pubVideo} onChange={setPubVideo} channel={channel} />}
      {f.aspect === '16:9' && (series ? pubSeries.on : pubVideo.on) ? (
        <Text className="text-xs text-amber-600">Khổ ngang 16:9: kiểm tra trước khi đăng hiện chỉ nhận video 1080×1920 — tự đăng sẽ dừng lại.</Text>
      ) : null}
      <View className="self-start"><Button kind="primary" icon={Clapperboard} label="Tạo" busy={create.isPending} onPress={submit} testID="anim-create" /></View>
    </Card>
  );
}

export function ProductionTab({ d }: { d: AnimOverview }) {
  const router = useRouter();
  return (
    <View className="gap-6">
      <NewAnimForm d={d} />
      <View className="gap-2" testID="anim-jobs">
        <Text className="text-sm font-semibold text-slate-700 dark:text-slate-200">Tập hoạt hình ({d.jobs.length})</Text>
        {d.jobs.length ? d.jobs.map((j) => (
          <View key={j.id} className="flex-row flex-wrap items-center gap-3 border-b border-slate-100 py-2 dark:border-slate-800">
            <TextLink label={`#${j.id} · ${j.topic ?? ''}`} onPress={() => router.push(`/anim/job/${j.id}`)} />
            <Text className="text-xs text-slate-500">{j.cast.join(', ')} · {j.aspect}{j.episode ? ` · tập ${j.episode}` : ''}</Text>
            <View accessibilityLabel={`${j.done}/${j.total} bước`} className="h-1.5 w-24 overflow-hidden rounded bg-slate-200 dark:bg-slate-800">
              <View className="h-full bg-indigo-500" style={{ width: `${progressPct(j)}%` }} />
            </View>
            <Text className={`text-xs ${j.next?.status === 'awaiting_human' ? 'text-amber-600 dark:text-amber-400' : 'text-slate-500'}`}>{jobNext(j)}</Text>
            {j.final ? <Text className="text-xs text-emerald-600 dark:text-emerald-400">🎬 có video</Text> : null}
            <View className="ml-auto"><Button small icon={Pencil} label="Xem + sửa" onPress={() => router.push(`/anim/job/${j.id}`)} /></View>
          </View>
        )) : <EmptyState title="Chưa có tập nào" hint="Nhập chủ đề, chọn nhân vật rồi bấm Tạo." />}
      </View>
      {d.series.length ? (
        <View className="gap-2">
          <Text className="text-sm font-semibold text-slate-700 dark:text-slate-200">Series hoạt hình ({d.series.length})</Text>
          {d.series.map((s) => (
            <View key={s.id} className="flex-row flex-wrap items-center gap-3 border-b border-slate-100 py-2 dark:border-slate-800">
              <TextLink label={`${s.id} · ${s.theme}`} onPress={() => router.push(`/series/${s.id}`)} />
              <Text className="text-xs text-slate-500">{s.cast.join(', ')} · {s.made}/{s.episodes} tập · {s.state}</Text>
              <View className="ml-auto"><Button small icon={ListVideo} label="Kế hoạch & tiến độ" onPress={() => router.push(`/series/${s.id}`)} /></View>
            </View>
          ))}
        </View>
      ) : null}
    </View>
  );
}
