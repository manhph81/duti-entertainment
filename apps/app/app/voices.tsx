// Kho giọng (VoicesView): current tts config · Đọc thử (voice + your own sentence → task tts_try → listen) · the tries ·
// voice list per engine (task tts_voices, cached) · "Dùng giọng này" (PUT /api/config/tts) · the voice of the latest video.
import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { AudioLines, CheckCircle, Headphones, List, ListRestart, Mic, Play, Volume2 } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { fileUrl, voiceSampleUrl } from '@/api/files';
import { getJob, listJobs } from '@/api/jobs';
import type { JobDetail, TtsConfig, VoiceList, VoiceSample } from '@/api/types';
import { VramButton } from '@/components/library/VramButton';
import { AudioView } from '@/components/media/Media';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { SkeletonCard, SkeletonText, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, CapOff, Card, Chip, Command, Field, Input, Label, PageHeader, Select, TextLink } from '@/components/ui';
import { duration, timeAgo } from '@/lib/format';
import { ENGINES, isCurrent, voiceList, voiceOptions } from '@/lib/voices';
import { keys } from '@/queries/keys';
import { useSetVoice, useVoices } from '@/queries/library';
import { useTaskOff } from '@/queries/system';
import { toast } from '@/stores/feedback';

function UseButton({ tts, provider, voice, onUse }: { tts: TtsConfig; provider: string; voice: string; onUse: (p: string, v: string) => void }) {
  if (isCurrent(tts, provider, voice)) return <Chip label="✓ đang dùng" tone="emerald" />;
  return <Button small icon={CheckCircle} label="Dùng giọng này" onPress={() => onUse(provider, voice)} testID={`use-${provider}-${voice}`} />;
}

function CurrentVoice({ tts }: { tts: TtsConfig }) {
  return (
    <>
      <Field label="Engine">{ENGINES[tts.provider ?? ''] ?? tts.provider}</Field>
      <Field label="Dự phòng">{ENGINES[tts.fallback ?? ''] ?? tts.fallback}</Field>
      <Field label="Giọng">{tts.voice}</Field>
      <Field label="Sample rate">{tts.sample_rate ? `${tts.sample_rate} Hz` : ''}</Field>
      <Field label="Tốc độ đọc">{tts.syllables_per_s ? `${tts.syllables_per_s} âm tiết/giây (ước độ dài kịch bản)` : ''}</Field>
      <Field label="Giọng tiếng Anh">{`${tts.en?.voice || 'af_heart'} · Kokoro${tts.en?.words_per_s ? ` · ${tts.en.words_per_s} từ/giây` : ''} (video English)`}</Field>
      <Text className="text-[11px] text-slate-500">
        Đổi giọng áp dụng cho lần tạo giọng tiếp theo (job mới, hoặc Công cụ → Giọng · ảnh · nhạc → Phần: chỉ giọng + “làm lại”).
        Tốc độ đọc đo với Trúc Ly — giọng khác đọc nhanh/chậm hơn thì kịch bản có thể lệch vài giây.
      </Text>
    </>
  );
}

function SampleList({ samples, tts, onUse }: { samples: VoiceSample[]; tts: TtsConfig; onUse: (p: string, v: string) => void }) {
  if (!samples.length) return <Text className="text-sm text-slate-500">Chưa có bản đọc thử nào. Bấm Đọc thử ở trên.</Text>;
  return (
    <View className="gap-3">
      {samples.map((s) => (
        <View key={s.name} testID={`sample-${s.name}`} className="gap-2 border-b border-slate-100 pb-3 md:flex-row md:items-center dark:border-slate-800">
          <View className="min-w-0 md:w-56">
            <Text numberOfLines={1} className="text-sm font-medium text-slate-900 dark:text-slate-100">{s.voice}</Text>
            <Text className="text-xs text-slate-500">
              {ENGINES[s.provider] ?? s.provider} · {s.audio_s ? duration(s.audio_s) : '?'}{s.rtf ? ` · RTF ${s.rtf}` : ''} · {timeAgo(s.mtime)}
            </Text>
          </View>
          <View className="min-w-0 md:flex-1"><AudioView src={voiceSampleUrl(s.name, s.mtime)} /></View>
          <UseButton tts={tts} provider={s.provider} voice={s.voice} onUse={onUse} />
        </View>
      ))}
    </View>
  );
}

function Voices({ provider, list, tts, onTry, onUse, onList }: {
  provider: string; list: VoiceList | null | undefined; tts: TtsConfig;
  onTry?: (p: string, v: string) => void; onUse: (p: string, v: string) => void; onList?: (p: string) => void;
}) {
  if (!list) {
    return (
      <View className="items-center gap-3">
        <EmptyState title={`Chưa có danh sách giọng ${ENGINES[provider]}`} hint="Bấm nút để engine liệt kê giọng có sẵn (lần đầu tải model)." />
        {onList ? <Button kind="primary" icon={ListRestart} label="Lấy danh sách giọng" onPress={() => onList(provider)} testID="list-voices" /> : null}
      </View>
    );
  }
  return (
    <View className="gap-2">
      <View className="flex-row flex-wrap items-center justify-between gap-2">
        <Text className="text-xs text-slate-500">{list.voices.length} giọng{list.listed ? ` · cập nhật ${timeAgo(list.listed)}` : ''}</Text>
        {onList ? <Button small icon={ListRestart} label="Tải lại danh sách" onPress={() => onList(provider)} testID="list-voices" /> : null}
      </View>
      {list.voices.map((v) => (
        <View key={v.id} className={`flex-row flex-wrap items-center gap-2 border-b border-slate-100 py-2 dark:border-slate-800 ${isCurrent(tts, provider, v.id) ? 'rounded-lg bg-emerald-500/5 px-2' : ''}`}>
          <View className="min-w-0 flex-1">
            <Text className="text-sm font-medium text-slate-900 dark:text-slate-100">{v.id}</Text>
            {v.label && v.label !== v.id ? <Text className="text-xs text-slate-500">{v.label}</Text> : null}
          </View>
          {onTry ? <Button small icon={Play} label="Đọc thử" hint="Đọc câu trong khung Đọc thử (trống = đoạn mẫu)" onPress={() => onTry(provider, v.id)} /> : null}
          <UseButton tts={tts} provider={provider} voice={v.id} onUse={onUse} />
        </View>
      ))}
    </View>
  );
}

/** Newest finished job that kept its voice (loadLatestVideo of VoicesView). */
async function latestVoiced(): Promise<JobDetail | null> {
  for (const j of (await listJobs({ view: 'done', size: 5 })).items) {
    const d = await getJob(j.id);
    if (d.assets?.voice) return d;
  }
  return null;
}

function LatestVideo() {
  const router = useRouter();
  const q = useQuery({ queryKey: [...keys.library.voices, 'latest-video'], queryFn: latestVoiced, staleTime: 60_000 });
  if (q.isPending) return <SkeletonText lines={3} />;
  const d = q.data;
  const v = d?.assets?.voice;
  if (!d || !v) return <Text className="text-sm text-slate-500">Chưa có video nào có giọng đọc để nghe thử.</Text>;
  return (
    <View className="gap-2">
      <View className="flex-row flex-wrap items-center gap-1">
        <Text className="text-xs text-slate-500">Từ job</Text>
        <TextLink small label={`#${d.card.id}`} onPress={() => router.push(`/videos/${d.card.id}` as never)} />
        <Text className="text-xs text-slate-500">· {v.provider} · {v.voice}</Text>
      </View>
      {v.sections.slice(0, 4).map((s) => (
        <View key={s.section_id} className="flex-row items-center gap-3">
          <Text className="w-20 font-mono text-xs text-slate-500">{s.section_id}</Text>
          <View className="min-w-0 flex-1"><AudioView src={fileUrl(d.card.id, s.file, d.files_v)} /></View>
          <Text className="w-14 text-right text-xs text-slate-500">{s.duration_s}s</Text>
        </View>
      ))}
    </View>
  );
}

export default function VoicesScreen() {
  const q = useVoices();
  const setVoice = useSetVoice();
  const task = useRunTask();
  const skeleton = useSkeleton(q.isPending);
  const tts = q.data?.tts ?? {};
  const lists = q.data?.lists ?? {};
  const [tab, setTab] = useState('');
  const [form, setForm] = useState<{ provider: string; voice: string; text: string } | null>(null);
  const shownTab = tab || tts.provider || 'vieneu';
  // the form starts from the voice in use, then keeps what the person typed across refreshes
  const f = form ?? { provider: tts.provider || 'vieneu', voice: tts.voice ?? '', text: '' };

  const use = (provider: string, voice: string) => {
    const v = voice.trim();
    if (!v) { toast('Nhập tên giọng trước.', { type: 'warn' }); return; }
    setVoice.mutate({ voice: v, provider }, {
      onSuccess: () => toast(provider === 'kokoro'
        ? `Đã chọn giọng tiếng Anh ${v} — mặc định cho video English mới (Tạo video vẫn đổi được).`
        : `Đã chọn giọng ${v} (${ENGINES[provider] ?? provider}) — áp dụng cho lần tạo giọng tiếp theo.`, { type: 'success', ms: 6000 }),
      onError: (e) => toast(e.message, { type: 'error' }),
    });
  };
  const tryVoice = (provider: string, voice: string) => {
    const v = voice.trim();
    if (!v) { toast('Nhập tên giọng trước.', { type: 'warn' }); return; }
    void task.run('tts_try', { provider, voice: v, ...(f.text.trim() ? { text: f.text.trim() } : {}) });
  };
  const listVoices = (provider: string) => void task.run('tts_voices', { provider });
  const ttsOff = useTaskOff('tts_try');                   // reading needs the voice models of this machine

  if (q.isError) {
    return (
      <View className="p-3 md:p-6"><ErrorCard error={q.error} onRetry={() => void q.refetch()} /></View>
    );
  }
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <PageHeader title="Kho giọng" subtitle="Giọng đọc chạy local: tiếng Việt (VieNeu-TTS, dự phòng ZeroTTS) · tiếng Anh (Kokoro, cho video English)." />
      {q.data ? (
        <>
          <View className="gap-5 xl:flex-row">
            <View className="xl:flex-1"><Card title="Đang dùng (config/studio.yaml → tts)" icon={Mic}><CurrentVoice tts={tts} /></Card></View>
            <View className="xl:flex-1">
              <Card title="Đọc thử" icon={AudioLines}>
                <View className="gap-3 md:flex-row">
                  <View className="md:w-40">
                    <Label text="Engine">
                      <Select value={f.provider} testID="try-provider"
                        onChange={(provider) => setForm({ ...f, provider,
                          voice: provider === 'kokoro' ? (tts.en?.voice || 'af_heart') : f.provider === 'kokoro' ? (tts.voice ?? '') : f.voice })}
                        options={Object.entries(ENGINES).map(([value, label]) => ({ value, label }))} />
                    </Label>
                  </View>
                  <View className="min-w-0 md:flex-1">
                    <Label text="Giọng (gõ hoặc chọn trong danh sách)">
                      <Input value={f.voice} maxLength={40} onChangeText={(voice) => setForm({ ...f, voice })} testID="try-voice" autoCapitalize="none" />
                    </Label>
                  </View>
                </View>
                {voiceOptions(lists, f.provider).length ? (
                  <Select value="" placeholder="Chọn trong danh sách…" options={voiceOptions(lists, f.provider)}
                    onChange={(voice) => setForm({ ...f, voice })} label="Giọng" />
                ) : null}
                <Label text={`Câu đọc thử (trống = đoạn mẫu context/tts_sample_${f.provider === 'kokoro' ? 'en' : 'vi'}.txt · tối đa 600 ký tự)`}>
                  <Input value={f.text} multiline numberOfLines={3} maxLength={600} onChangeText={(text) => setForm({ ...f, text })}
                    placeholder={f.provider === 'kokoro' ? 'e.g. She came back to sell the lighthouse. Someone had kept the lamp burning.'
                      : 'vd: Thức trắng một đêm, não bạn mất gì? Câu trả lời sẽ khiến bạn bất ngờ.'} className="min-h-20" testID="try-text" />
                </Label>
                <View className="flex-row flex-wrap items-center gap-2">
                  {ttsOff ? null : <Button kind="primary" icon={Play} label="Đọc thử" busy={task.pending} onPress={() => tryVoice(f.provider, f.voice)} testID="try" />}
                  <Button icon={CheckCircle} label="Dùng giọng này" busy={setVoice.isPending} onPress={() => use(f.provider, f.voice)} testID="use-form" />
                  <VramButton />
                </View>
                <CapOff reason={ttsOff} what="Đọc thử / lấy danh sách giọng" />
                <Text className="text-[11px] text-slate-500">
                  {f.provider === 'kokoro' ? 'Kokoro cần cài một lần bằng lệnh dưới (tải ~330 MB); chưa cài thì Đọc thử sẽ tự tải, lâu hơn. Sau đó vài giây/câu.'
                    : 'Lần đầu mỗi engine tải model (5–15 phút) — xem tiến độ trong khung log. Sau đó vài giây/câu.'}
                </Text>
                <Command cmd={f.provider === 'kokoro' ? './scripts/tts_en.sh install' : './scripts/tts_test.sh vieneu --voice "<giọng>" [--text-file cau.txt]'} />
              </Card>
            </View>
          </View>
          <Card title={`Bản đọc thử · ${q.data.samples?.length ?? 0}`} icon={Headphones}>
            <SampleList samples={q.data.samples ?? []} tts={tts} onUse={use} />
          </Card>
          <Card title="Danh sách giọng" icon={List}>
            <View className="flex-row gap-1">
              {Object.entries(ENGINES).map(([k, label]) => (
                <Pressable key={k} accessibilityRole="tab" accessibilityState={{ selected: k === shownTab }} onPress={() => setTab(k)} testID={`tab-${k}`}
                  className={`rounded-lg border px-3 py-1.5 ${k === shownTab ? 'border-brand-600 bg-brand-600' : 'border-slate-300 dark:border-slate-700'}`}>
                  <Text className={`text-sm ${k === shownTab ? 'text-white' : 'text-slate-700 dark:text-slate-200'}`}>{label}</Text>
                </Pressable>
              ))}
            </View>
            <Voices provider={shownTab} list={voiceList(lists, shownTab)} tts={tts} onTry={ttsOff ? undefined : tryVoice} onUse={use}
              onList={ttsOff || shownTab === 'kokoro' ? undefined : listVoices} />
          </Card>
          <Card title="Giọng trong video gần nhất" icon={Volume2}><LatestVideo /></Card>
        </>
      ) : skeleton ? (
        <View className="gap-5"><SkeletonCard /><SkeletonCard /><SkeletonCard /></View>
      ) : null}
    </ScrollView>
  );
}
