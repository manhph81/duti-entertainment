// Series tự đăng (PB8, PublishSchedule.js — docs/PUBLISH-PLAN.md §7): the settings (only a person switches it on, after
// the consent box), the plan (episode × platform: time · state · link) and pause / resume / retry / skip / cancel.
import { useRouter } from 'expo-router';
import { CalendarCheck, CalendarX, Pause, Play, Power } from 'lucide-react-native';
import { useState } from 'react';
import { Linking, Text, View } from 'react-native';

import type { SeriesPublishView } from '@/api/types';
import { SchedulePicker } from '@/components/publish/SchedulePicker';
import { SkeletonText } from '@/components/skeleton';
import { ErrorCard } from '@/components/states';
import { Button, Card, Checkbox, Chip, Input, Label, Select, TextLink } from '@/components/ui';
import { safeUrl } from '@/lib/format';
import { PLATFORM_LABEL, PLATFORMS, POST_STATE, problem, startOf, when } from '@/lib/schedule';
import { useSeriesPublish, useSeriesPublishAct, useSetSeriesPublish } from '@/queries/series';
import { confirm, toast } from '@/stores/feedback';

interface Form {
  platforms: string[];
  interval_h: string;
  when: 'all_done' | 'rolling';
  playlist: boolean;
  start: string;
  confirmed: boolean;
}

const formOf = (v: SeriesPublishView): Form => ({
  platforms: v.settings.platforms, interval_h: String(v.settings.interval_h), when: v.settings.when,
  playlist: v.settings.playlist, start: startOf(v), confirmed: v.on,
});

function SettingsForm({ v, sid, onDone }: { v: SeriesPublishView; sid: string; onDone: () => void }) {
  const router = useRouter();
  const [f, setF] = useState<Form>(() => formOf(v));
  const save = useSetSeriesPublish(sid);
  const set = <K extends keyof Form>(k: K, x: Form[K]) => setF((cur) => ({ ...cur, [k]: x }));
  const submit = () => {
    if (!f.confirmed) { toast('Tick ô cho phép tự đăng (đã đọc checklist) trước khi bật.', { type: 'warn', ms: 6000 }); return; }
    const h = Number(f.interval_h);
    if (!Number.isFinite(h) || h < 0.5 || h > 48) { toast('Cách nhau 0.5–48 giờ.', { type: 'warn' }); return; }
    save.mutate({ auto: true, platforms: f.platforms, interval_h: h, when: f.when, playlist: f.playlist, confirmed: true, start: f.start || null }, {
      onSuccess: () => { toast('Đã bật tự đăng — studio lên lịch từng tập khi tới lượt.', { type: 'success' }); onDone(); },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  return (
    <View testID="sp-form" className="gap-3">
      <View className="flex-row flex-wrap gap-4">
        {PLATFORMS.map((p) => (
          <View key={p} className="flex-row items-center gap-1">
            <Checkbox checked={f.platforms.includes(p)} testID={`sp-platform-${p}`}
              onChange={(on) => set('platforms', on ? [...f.platforms, p] : f.platforms.filter((x) => x !== p))}>
              <Text className="text-sm text-slate-800 dark:text-slate-200">{PLATFORM_LABEL[p]}</Text>
            </Checkbox>
            {v.accounts[p]?.connected ? <Text className="text-[11px] text-emerald-600 dark:text-emerald-400">✓</Text>
              : <TextLink small label="chưa kết nối" onPress={() => router.push('/system' as never)} />}
          </View>
        ))}
      </View>
      <View className="gap-3 md:flex-row md:items-end">
        <View className="md:w-32"><Label text="Cách nhau (giờ)"><Input value={f.interval_h} onChangeText={(x) => set('interval_h', x)} keyboardType="decimal-pad" testID="sp-interval" /></Label></View>
        <View className="md:w-80">
          <Label text="Bắt đầu lên lịch">
            <Select value={f.when} onChange={(x) => set('when', x as Form['when'])}
              options={[{ value: 'all_done', label: 'Khi cả series xong' }, { value: 'rolling', label: 'Xong tập nào lên lịch tập đó' }]} />
          </Label>
        </View>
        <Checkbox checked={f.playlist} onChange={(x) => set('playlist', x)}>
          <Text className="text-sm text-slate-700 dark:text-slate-300">YouTube: 1 danh sách phát cho cả series</Text>
        </Checkbox>
      </View>
      <View className="gap-1">
        <View className="flex-row flex-wrap items-center gap-2">
          <Text className="text-xs text-slate-500">Giờ đăng tập 1 — trống = lúc bắt đầu lên lịch + 30 phút (tròn giờ).</Text>
          {f.start ? <TextLink small label="để trống" onPress={() => set('start', '')} /> : null}
        </View>
        <SchedulePicker at={f.start} onChange={(x) => set('start', x)} testID="sp-start" />
      </View>
      <View className="rounded-lg border border-amber-500/40 bg-amber-500/5 p-2">
        <Checkbox checked={f.confirmed} onChange={(x) => set('confirmed', x)} testID="sp-confirm">
          <Text className="text-xs text-slate-700 dark:text-slate-300">
            Tôi cho phép studio <Text className="font-semibold">tự đăng mọi tập của series này</Text> theo lịch, công khai đúng giờ. Tôi đã đọc
            checklist trước khi đăng (nhãn AI, nguồn nhạc, nguồn nghiên cứu) — tập nào chưa đạt kiểm tra thì studio dừng lại, không đăng.
          </Text>
        </Checkbox>
      </View>
      <View className="flex-row flex-wrap gap-2">
        <Button kind="primary" icon={CalendarCheck} label={v.on ? 'Lưu' : 'Bật tự đăng'} busy={save.isPending} onPress={submit} testID="sp-save" />
        {v.on ? <OffButton v={v} sid={sid} onDone={onDone} /> : null}
      </View>
    </View>
  );
}

function OffButton({ v, sid, onDone }: { v: SeriesPublishView; sid: string; onDone: () => void }) {
  const save = useSetSeriesPublish(sid);
  const off = async () => {
    if (!(await confirm({ title: 'Tắt tự đăng?', confirmLabel: 'Tắt',
      text: 'Studio không lên lịch thêm tập nào. Các tập đã hẹn giờ vẫn giữ lịch (huỷ bằng "Huỷ các lịch chưa phát").' }))) return;
    const s = v.settings;
    save.mutate({ auto: false, platforms: s.platforms, interval_h: s.interval_h, when: s.when, playlist: s.playlist, start: s.start ?? null }, {
      onSuccess: onDone, onError: (e) => toast(e.message, { type: 'error' }),
    });
  };
  return <Button icon={Power} label="Tắt tự đăng" busy={save.isPending} onPress={() => void off()} testID="sp-off" />;
}

function Table({ v, onAct }: { v: SeriesPublishView; onAct: (a: string, n: number) => void }) {
  const plats = v.settings.platforms;
  if (!v.rows.length) return <Text className="text-sm text-slate-500">Chưa có tập nào.</Text>;
  return (
    <View testID="sp-table">
      {v.rows.map((r) => (
        <View key={r.n} className="flex-row flex-wrap items-start gap-3 border-t border-slate-200 py-2 dark:border-slate-800">
          <View className="min-w-48 flex-1">
            <Text className="text-xs text-slate-800 dark:text-slate-200"><Text className="font-bold">{r.n}</Text> {r.title}{r.job ? ` · #${r.job}` : ''}</Text>
            {r.ready ? null : <Text className="text-[11px] text-slate-500">chờ video xong</Text>}
          </View>
          <View className="w-48">
            <Text className="text-xs text-slate-700 dark:text-slate-300">{when(r.at)} {r.fixed
              ? <Text className="text-[11px] text-emerald-600 dark:text-emerald-400">✓ đã xếp</Text>
              : <Text className="text-[11px] text-slate-500">(dự kiến)</Text>}</Text>
            {r.shifted_from ? <Text className="text-[11px] text-amber-600 dark:text-amber-400">dời từ {when(r.shifted_from)}</Text> : null}
          </View>
          {plats.map((p) => {
            const post = r.posts?.[p];
            const [label, tone] = post ? POST_STATE[post.state] ?? [post.state, 'gray' as const] : ['—', 'gray' as const];
            const url = safeUrl(post?.url);
            return (
              <View key={p} className="w-28 gap-0.5">
                <Text className="text-[10px] text-slate-400">{PLATFORM_LABEL[p]}</Text>
                {post ? <Chip label={label} tone={tone} /> : <Text className="text-[11px] text-slate-400">—</Text>}
                {post?.error || post?.note ? <Text numberOfLines={2} className="text-[10px] text-slate-500">{post.error || post.note}</Text> : null}
                {url.startsWith('https://') ? <TextLink small label="mở" onPress={() => void Linking.openURL(url)} /> : null}
              </View>
            );
          })}
          {problem(r, plats) ? (
            <View className="flex-row gap-2">
              <TextLink small label="thử lại" onPress={() => onAct('retry', r.n)} />
              <TextLink small label="bỏ qua" onPress={() => onAct('skip', r.n)} />
            </View>
          ) : null}
        </View>
      ))}
    </View>
  );
}

export function PublishSchedule({ sid }: { sid: string }) {
  const q = useSeriesPublish(sid);
  const act = useSeriesPublishAct(sid);
  const [showForm, setShowForm] = useState(false);
  const v = q.data;

  const run = async (a: string, n: number | null = null) => {
    if (a === 'cancel' && !(await confirm({ title: 'Huỷ các lịch chưa phát?', confirmLabel: 'Huỷ lịch', danger: true,
      text: 'YouTube: bỏ giờ hẹn (video ở lại riêng tư) · Facebook: xoá Reel hẹn giờ · TikTok: rút khỏi hàng chờ. Bài đã đăng giữ nguyên. Tự đăng sẽ tắt.' }))) return;
    if (a === 'skip' && !(await confirm({ title: `Bỏ qua tập ${n}?`, confirmLabel: 'Bỏ qua',
      text: 'Tập này không được đăng tự động nữa; các tập sau tiếp tục theo lịch.' }))) return;
    act.mutate({ action: a, n }, {
      onSuccess: (r) => {
        if (a !== 'cancel') return;
        const problems = r.result?.problems ?? [];
        toast(`Đã huỷ ${r.result?.cancelled ?? 0} lịch chưa phát${problems.length ? ` · lỗi: ${problems.join('; ')}` : ''}.`,
          { type: problems.length ? 'warn' : 'success', ms: 8000 });
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };

  const status = !v ? null : v.on ? (v.paused ? <Chip label="⏸ Tạm dừng" tone="amber" /> : <Chip label="● Đang tự đăng" tone="emerald" />)
    : <Chip label="Tắt" tone="gray" />;
  const right = v ? <TextLink small label={showForm ? 'ẩn cài đặt' : v.on ? 'cài đặt' : 'bật tự đăng…'} onPress={() => setShowForm(!showForm)} /> : null;
  const playlist = safeUrl(v?.playlist_url);
  return (
    <Card title="Lịch đăng" icon={CalendarCheck} right={right} testID="series-publish">
      {!v ? (q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} /> : <SkeletonText lines={3} />) : (
        <>
          <View className="flex-row flex-wrap items-center gap-2">
            {status}
            {playlist ? <TextLink small label="▶ danh sách phát YouTube" onPress={() => void Linking.openURL(playlist)} /> : null}
          </View>
          {v.paused ? <Text className="text-xs text-amber-700 dark:text-amber-300">{v.paused}</Text> : null}
          {v.wait_quota ? <Text className="text-xs text-sky-700 dark:text-sky-300">⏳ Tập {v.wait_quota.n}: hết quota YouTube hôm nay — studio tự đăng tiếp sau 0h giờ Thái Bình Dương (~14–15h VN), các tập sau dời theo.</Text> : null}
          {v.wait_limit?.until ? (
            <Text className="text-xs text-sky-700 dark:text-sky-300">
              ⏳ Tập {v.wait_limit.n}: kênh YouTube đã chạm giới hạn số video tải lên trong ngày — studio tự thử lại lúc {when(v.wait_limit.until)} (lần {v.wait_limit.tries}/8),
              các tập sau dời theo. Xác minh kênh bằng số điện thoại (youtube.com/verify) để được tải nhiều hơn.
            </Text>
          ) : null}
          {v.on && v.waiting && !v.paused ? (
            <Text className="rounded-lg border border-sky-500/40 bg-sky-500/5 px-2.5 py-1.5 text-xs text-sky-700 dark:text-sky-300">
              ⏳ Chưa lên lịch tập nào: đang chờ cả series làm xong (xong {v.rows.filter((r) => r.ready || r.fixed).length}/{v.rows.length} tập).
              Muốn đăng ngay các tập đã xong → cài đặt → Bắt đầu lên lịch: Xong tập nào lên lịch tập đó.
            </Text>
          ) : null}
          {v.on ? (
            <Text className="text-xs text-slate-500">
              {v.settings.platforms.map((p) => PLATFORM_LABEL[p]).join(' · ')} · cách nhau {v.settings.interval_h} giờ ·{' '}
              {v.settings.when === 'all_done' ? 'lên lịch khi cả series xong' : 'xong tập nào lên lịch tập đó'}{v.waiting ? ' — đang chờ các tập làm xong' : ''}.
              YouTube / Facebook giữ lịch hộ; TikTok: máy + ./run.sh phải bật lúc đến giờ.
            </Text>
          ) : null}
          {showForm ? <SettingsForm key={JSON.stringify(v.settings)} v={v} sid={sid} onDone={() => setShowForm(false)} />
            : v.on ? null : <Text className="text-xs text-slate-500">Bật để studio tự hẹn giờ đăng từng tập (cách nhau vài giờ), YouTube gom vào 1 danh sách phát và điền link phần trước / phần tiếp.</Text>}
          <Table v={v} onAct={(a, n) => void run(a, n)} />
          {v.on ? (
            <View className="flex-row flex-wrap gap-2">
              {v.paused ? <Button icon={Play} label="Tiếp tục" busy={act.isPending} onPress={() => void run('resume')} testID="sp-resume" />
                : <Button icon={Pause} label="Dừng tự đăng" busy={act.isPending} onPress={() => void run('pause')} testID="sp-pause" />}
              <Button kind="danger" icon={CalendarX} label="Huỷ các lịch chưa phát" onPress={() => void run('cancel')} testID="sp-cancel" />
            </View>
          ) : null}
        </>
      )}
    </Card>
  );
}
