// Series pieces (SeriesParts.js): list card, state chips, episode status, the episodes as videos (timeline), research
// pool, story bible, the plan's warnings with recommended fixes, the outline field (typed or read from a file).
import { useRouter } from 'expo-router';
import { BookOpen, Check, WandSparkles } from 'lucide-react-native';
import { useState } from 'react';
import { Image, Linking, Pressable, Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import { outlineFromFile } from '@/api/series';
import type { SeriesData, SeriesDetail, SeriesEpisode, SeriesFact, SeriesJob, SeriesRow, StoryBible as Bible } from '@/api/types';
import { Button, canPickFiles, Chip, Dialog, FilePick, Input, TextLink } from '@/components/ui';
import { copyText } from '@/lib/clipboard';
import { costLine, safeUrl, stageLabel, timeAgo } from '@/lib/format';
import { progressLine } from '@/lib/progress';
import { epState, modeSwitchable, OUTLINE_ACCEPT, OUTLINE_EXAMPLE, OUTLINE_EXAMPLE_FACTS, OUTLINE_EXAMPLE_STORY, OUTLINE_MAX, outlineHint, readingEstimate, seriesState } from '@/lib/series';
import { useOutlineSkill } from '@/queries/series';
import { toast } from '@/stores/feedback';

export function StateChip({ state }: { state: string }) {
  const [label, tone] = seriesState(state);
  return <Chip label={label} tone={tone} />;
}

export function SeriesCard({ c }: { c: SeriesRow }) {
  const router = useRouter();
  return (
    <Pressable testID={`series-${c.id}`} onPress={() => router.push(`/series/${c.id}` as never)}
      className="gap-2 rounded-xl border border-slate-200 bg-white p-4 hover:border-brand-500/50 dark:border-slate-800 dark:bg-slate-900">
      <View className="flex-row flex-wrap items-center gap-2">
        <Text className="font-mono text-xs text-slate-500">{c.id}</Text>
        <StateChip state={c.state} />
        {c.settings?.mode === 'story' ? <Chip label="📖 Truyện" tone="indigo" /> : null}
        {c.settings?.auto_approve ? <Chip label="🤖 Tự duyệt" solid="bg-indigo-500 border-indigo-500" /> : null}
        {c.settings?.channel ? <Chip label={`📺 ${c.settings.channel}`} /> : null}
      </View>
      <Text className="font-semibold text-slate-900 dark:text-slate-100">{c.title || c.theme}</Text>
      {c.title ? <Text className="text-xs text-slate-500">{c.theme}</Text> : null}
      <Text className="text-xs text-slate-500">
        {c.done}/{c.episodes} tập · {c.settings?.duration_s}s/tập{c.hashtag ? ` · ${c.hashtag}` : ''} · {timeAgo(Date.parse(c.created) / 1000)}
      </Text>
      {c.issues ? <Text className="text-xs text-red-500">{c.issues} lỗi kế hoạch</Text> : null}
    </Pressable>
  );
}

export function EpisodeStatus({ e, job, light = false }: { e: Pick<SeriesEpisode, 'status' | 'retries'>; job?: SeriesJob | null; light?: boolean }) {
  const [label, tone] = epState(e.status);
  const step = job && e.status !== 'done'
    ? `${job.done}/${job.total} · ${stageLabel(job.stage)}${job.progress ? ` · ${progressLine(job.progress)}` : ''}` : '';
  return (
    <View className="flex-row flex-wrap items-center gap-1">
      <Chip label={label} tone={tone} />
      {e.retries ? <Text className="text-[11px] text-amber-500">🔁 {e.retries}</Text> : null}
      {step ? <Text className={`text-[11px] ${light ? 'text-slate-300' : 'text-slate-500'}`}>{step}</Text> : null}
    </View>
  );
}

/** the episodes as videos, in order: thumbnail, Phần k/N, status, time + tokens, link to the job */
export function Timeline({ d, eps }: { d: SeriesDetail; eps: SeriesEpisode[] }) {
  const router = useRouter();
  return (
    <View testID="series-timeline" className="flex-row flex-wrap gap-3">
      {eps.map((e) => {
        const j = e.job ? d.jobs[e.job] : null;
        const cost = j ? costLine(j) : '';
        return (
          <Pressable key={e.n} disabled={!e.job} onPress={() => router.push(`/videos/${e.job}` as never)}
            className={`w-36 overflow-hidden rounded-lg bg-slate-800 md:w-40 ${e.job ? '' : 'opacity-80'}`}>
            <View style={{ aspectRatio: 9 / 16 }} className="w-full">
              {j?.thumbnail && e.job ? <Image source={{ uri: fileUrl(e.job, j.thumbnail, j.files_v) }} resizeMode="cover" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }} /> : null}
              <Text className="absolute left-1.5 top-1.5 rounded bg-black/60 px-1.5 py-0.5 text-[10px] font-semibold text-white">Phần {e.n}/{eps.length}</Text>
              <View className="absolute inset-x-0 bottom-0 gap-1 bg-black/70 p-2">
                <Text className="text-xs font-medium leading-snug text-white">{e.title}</Text>
                <EpisodeStatus e={e} job={j} light />
                {cost ? <Text className="text-[10px] text-slate-300">{cost}</Text> : null}
              </View>
            </View>
          </Pressable>
        );
      })}
    </View>
  );
}

export function ResearchPool({ facts }: { facts: SeriesFact[] }) {
  if (!facts.length) return <Text className="text-sm text-slate-500">Chưa có research chung.</Text>;
  return (
    <View className="gap-1.5">
      {facts.map((f) => {
        const url = safeUrl(f.source?.url);
        return (
          <Text key={f.id} className="text-sm text-slate-700 dark:text-slate-300">
            <Text className="font-mono text-xs text-slate-500">{f.id}</Text> {f.claim_vi}
            <Text className="text-xs text-slate-500"> — {f.source?.citation}</Text>
            {url ? <Text className="text-xs text-brand-500" onPress={() => void Linking.openURL(url)}> · nguồn</Text> : null}
          </Text>
        );
      })}
    </View>
  );
}

/** story series: characters, setting, logline (the ending stays folded: it spoils the last episode) */
export function StoryBible({ b }: { b: Bible | null }) {
  const [ending, setEnding] = useState(false);
  if (!b) return <Text className="text-sm text-slate-500">Chưa có bối cảnh truyện.</Text>;
  return (
    <View className="gap-3">
      <Text className="text-sm text-slate-800 dark:text-slate-200">{b.logline}</Text>
      <Text className="text-xs text-slate-500">{b.genre} · {b.tone}</Text>
      <Text className="text-sm text-slate-700 dark:text-slate-300"><Text className="font-semibold">Bối cảnh:</Text> {b.setting}</Text>
      <View className="gap-2 md:flex-row md:flex-wrap">
        {b.characters.map((c) => (
          <View key={c.name} className="gap-0.5 rounded-lg border border-slate-200 p-2.5 md:w-[48%] dark:border-slate-800">
            <Text className="text-sm"><Text className="font-semibold text-slate-900 dark:text-slate-100">{c.name}</Text><Text className="text-xs text-slate-500"> — {c.role}</Text></Text>
            <Text className="text-xs text-slate-600 dark:text-slate-400">{c.traits}{c.want ? ` · muốn: ${c.want}` : ''}</Text>
            <Text className="text-[11px] italic text-slate-500">Mặt: {c.look}</Text>
            {c.outfit ? <Text className="text-[11px] italic text-slate-500">Đồ thường ngày: {c.outfit} (cảnh có dịp riêng tự đổi)</Text> : null}
          </View>
        ))}
      </View>
      {(b.rules ?? []).map((r) => <Text key={r} className="text-xs text-slate-500">• {r}</Text>)}
      <TextLink small label={ending ? 'Ẩn kết truyện' : 'Kết truyện (tập cuối)'} onPress={() => setEnding(!ending)} />
      {ending ? <Text className="text-sm text-slate-700 dark:text-slate-300">{b.ending}</Text> : null}
    </View>
  );
}

/**
 * The plan's warnings: each with a recommended fix gets a card — what is wrong, what we propose, "Đồng ý sửa theo đề xuất"
 * (the model edits only that, the plan comes back for review). Others: one line each.
 */
export function Advice({ s, running, onFix, busy }: { s: SeriesData; running: boolean; onFix: (id: string) => void; busy: boolean }) {
  const advice = s.plan_advice ?? [];
  const texts = new Set(advice.map((a) => a.text));
  const plain = (s.plan_warnings ?? []).filter((w) => !texts.has(w));
  const can = modeSwitchable(s, running);
  if (!advice.length && !plain.length) return null;
  return (
    <View testID="series-advice" className="gap-2">
      {advice.length ? (
        <View className="flex-row flex-wrap items-center gap-2">
          <Text className="text-xs font-semibold text-amber-600 dark:text-amber-400">Lưu ý kèm đề xuất ({advice.length})</Text>
          {can && advice.length > 1 ? <Button small kind="primary" icon={WandSparkles} label="Đồng ý tất cả đề xuất" busy={busy} onPress={() => onFix('')} /> : null}
        </View>
      ) : null}
      {advice.map((a) => (
        <View key={a.id} className="gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/5 p-2.5">
          <Text className="text-xs text-amber-700 dark:text-amber-300">⚠ {a.text}</Text>
          <Text className="text-xs text-slate-700 dark:text-slate-200"><Text className="font-semibold">💡 Đề xuất:</Text> {a.fix}</Text>
          {can ? (
            <View className="flex-row flex-wrap items-center gap-2">
              <Button small kind="primary" icon={Check} label="Đồng ý sửa theo đề xuất" busy={busy} onPress={() => onFix(a.id)} testID={`fix-${a.id}`} />
              <Text className="text-xs text-slate-500">model chỉ sửa chỗ này, phần khác giữ nguyên — xong bạn duyệt lại · hoặc tự sửa ở kế hoạch bên dưới</Text>
            </View>
          ) : <Text className="text-xs text-slate-500">Đã có tập được làm — sửa tay các tập chưa làm ở kế hoạch bên dưới.</Text>}
        </View>
      ))}
      {plain.map((w) => <Text key={w} className="text-xs text-amber-600 dark:text-amber-400">⚠ {w}</Text>)}
    </View>
  );
}

/**
 * Nhân vật & phác thảo (≤ 12000 chars; ký tự + thời gian đọc ước tính dưới ô, owner 2026-12-09): typed, or read from a file (.txt / .md / .docx → PUT /api/outline/extract). A file
 * over text already there asks: replace or add at the end. single: the sườn of one video on Tạo video (ADR-0048).
 * A story: "Xem prompt mẫu" opens example outlines for a single story (docs/prompts/outline-story-single.md: 60 s ·
 * 8 min vi · 12 min en, owner 2026-12-07) / the director skill of a story series (series_story.md).
 */
export function OutlineField({ story, value, onChange, testID = 'outline', single = false }:
  { story: boolean; value: string; onChange: (v: string) => void; testID?: string; single?: boolean }) {
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<{ name: string; text: string; chars: number } | null>(null);
  const [showSkill, setShowSkill] = useState(false);
  const skill = useOutlineSkill(single ? 'story_single' : 'series_story', showSkill);
  const put = (text: string, name: string, chars: number) => {
    onChange(text);
    const heard = readingEstimate(text);
    toast(text.length > OUTLINE_MAX ? `Đã đọc ${name}: ${text.length} ký tự (${heard}) — tối đa ${OUTLINE_MAX}, rút gọn trước khi lưu.`
      : `Đã đọc ${name}: nhận ${chars} ký tự (${heard}) — xem lại rồi lưu.`, { type: text.length > OUTLINE_MAX ? 'warn' : 'success', ms: 8000 });
  };
  const read = async (file: Blob & { name: string }) => {
    setBusy(true);
    try {
      const r = await outlineFromFile(file);
      if (!value.trim()) put(r.text, r.name, r.chars);
      else setAsking({ name: r.name, text: r.text, chars: r.chars });
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    } finally {
      setBusy(false);
    }
  };
  const hint = single ? outlineHint(story) : story
    ? 'Truyện gốc, nhân vật (tên, tuổi, tính cách, muốn gì, sợ gì, ngoại hình), bối cảnh, mở đầu tập 1, diễn biến + chỗ treo cuối từng tập, manh mối cài sẵn, cú twist, kết truyện — viết tự do hoặc chọn file (như ví dụ trong ô). Model GIỮ ĐÚNG những gì bạn viết, chỉ tự nghĩ phần còn trống. Liệt kê nhân vật mỗi người 1 dòng “Tên: …” để studio kiểm tên.'
    : 'Các ý / câu hỏi muốn có, thứ tự tập… — viết hoặc chọn file. Model bám theo, chỉ thêm phần còn trống.';
  return (
    <View testID={testID} className="gap-1.5">
      <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">{single ? 'Sườn kịch bản & nhân vật (tuỳ chọn)' : story ? 'Nhân vật & phác thảo (tuỳ chọn)' : 'Dàn ý / ghi chú (tuỳ chọn)'}</Text>
      <Input value={value} onChangeText={onChange} multiline numberOfLines={value ? 10 : 5} maxLength={OUTLINE_MAX + 2000}
        placeholder={single ? (story ? OUTLINE_EXAMPLE_STORY : OUTLINE_EXAMPLE_FACTS) : story ? OUTLINE_EXAMPLE : 'vd: Tập 1 về cà phê buổi sáng, tập 2 về ngủ trưa…'} className={value ? 'min-h-48' : 'min-h-24'} testID={`${testID}-text`} />
      <View className="flex-row flex-wrap items-center gap-2">
        {canPickFiles ? (
          <FilePick accept={OUTLINE_ACCEPT} picked={[]} label={busy ? 'Đang đọc…' : 'Chọn file (.txt, .md, .docx)'}
            onPick={(f) => { if (f[0]) void read(f[0]); }} testID={`${testID}-file`} />
        ) : null}
        {story ? (
          <Button small icon={BookOpen} label="Xem prompt mẫu" onPress={() => setShowSkill(true)} testID={`${testID}-skill`} />
        ) : null}
        <Text className={`text-xs ${value.length > OUTLINE_MAX ? 'text-red-500' : 'text-slate-500'}`} testID={`${testID}-count`}>
          {`${value.length}/${OUTLINE_MAX} ký tự${value.trim() ? ` · ${readingEstimate(value)}` : ''}`}
        </Text>
      </View>
      <Text className="text-xs text-slate-500">{hint}</Text>
      <Dialog open={!!asking} onClose={() => setAsking(null)} title={`Dùng nội dung ${asking?.name ?? ''}?`} size="sm"
        actions={(
          <>
            <Button label="Thôi" onPress={() => setAsking(null)} />
            <Button label="Thêm vào cuối" onPress={() => { if (asking) put(`${value.trimEnd()}\n\n${asking.text}`, asking.name, asking.chars); setAsking(null); }} />
            <Button kind="primary" label="Thay bằng file" testID="outline-replace"
              onPress={() => { if (asking) put(asking.text, asking.name, asking.chars); setAsking(null); }} />
          </>
        )}>
        <Text className="text-sm text-slate-700 dark:text-slate-300">Ô {single ? 'sườn' : 'phác thảo'} đang có {value.length} ký tự. File có {asking?.chars ?? 0} ký tự.</Text>
      </Dialog>
      <Dialog open={showSkill} onClose={() => setShowSkill(false)} size="lg" testID={`${testID}-skill-dialog`}
        title={single ? 'Sườn mẫu · 📖 Truyện ngắn lẻ' : `Prompt mẫu · ${skill.data?.path ?? 'skills/directors/series_story.md'}`}
        actions={(
          <>
            {skill.data ? <Button label="Sao chép" onPress={() => void copyText(skill.data.text, single ? 'Đã sao chép sườn mẫu.' : 'Đã sao chép prompt mẫu.')} /> : null}
            <Button kind="primary" label="Đóng" onPress={() => setShowSkill(false)} />
          </>
        )}>
        <Text className="text-xs text-slate-500">{single
          ? 'Cách viết sườn và 3 ví dụ: 60 giây, 8 phút tiếng Việt, 12 phút English. Dán "Ý tưởng truyện" vào ô chủ đề, phần trong khung text vào ô sườn, rồi chọn đúng độ dài và ngôn ngữ.'
          : 'Model đọc hướng dẫn này cùng phác thảo của bạn: phác thảo là nguồn chính, phần bạn để trống model tự viết theo hướng dẫn. Sửa hướng dẫn = sửa file trong code.'}</Text>
        {skill.isError ? <Text className="text-sm text-red-500">{(skill.error as Error).message}</Text>
          : skill.data ? <Text selectable testID={`${testID}-skill-text`} className="font-mono text-xs leading-5 text-slate-700 dark:text-slate-300">{skill.data.text}</Text>
          : <Text className="text-sm text-slate-500">Đang tải…</Text>}
      </Dialog>
    </View>
  );
}
