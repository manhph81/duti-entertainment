// Đăng bài (PublishDialog.js, docs/PUBLISH-PLAN.md §6): pick platforms + caption + privacy (+ time), read what would be
// sent, tick the checklist, confirm → background task "publish". Nothing is posted by this dialog itself: the task runs
// ./scripts/publish.sh, which checks everything again. Every change asks POST …/post/check again (a query keyed by the
// choice: a late answer of an older choice never wins); posts still processing are asked again every 30 s.
import { useRouter } from 'expo-router';
import { AlarmClock, Copy, RefreshCw, Save, Send } from 'lucide-react-native';
import { useState } from 'react';
import { Image, Linking, Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import type { PlatformCheck, PostCheck, PostRecord } from '@/api/types';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { Button, Checkbox, Chip, Dialog, Input, Radio, Select, TextLink } from '@/components/ui';
import { copyText } from '@/lib/clipboard';
import { safeUrl } from '@/lib/format';
import {
  canPost, cancelText, checkBody, checklistDone, keepExtras, LABEL, LABEL_HOW, NEW_PLAYLIST, playlistEdits, playlistValue, PLATFORMS, postConfirm,
  postParams, STATE, TT_PRIVACY, YT_PRIVACY, type PublishPick,
} from '@/lib/publish';
import { relative, toLocal, when } from '@/lib/schedule';
import { useJob, usePlaylists, usePostAct, usePostCheck } from '@/queries/jobs';
import { confirm, toast } from '@/stores/feedback';

import { SchedulePicker } from './SchedulePicker';

const opts = (m: Record<string, string>) => Object.entries(m).map(([value, label]) => ({ value, label }));

function Lines({ items, block }: { items?: string[]; block?: boolean }) {
  return (items ?? []).map((t) => (
    <Text key={t} className={`text-xs ${block ? 'text-red-600 dark:text-red-400' : 'text-amber-600 dark:text-amber-400'}`}>{block ? '✘' : '⚠'} {t}</Text>
  ));
}

// ------------------------------------------------------------------------------------------- posts of this job
function PostHistory({ posts, onCancel, onResched }: { posts: PostRecord[]; onCancel: (p: PostRecord) => void; onResched: (p: PostRecord) => void }) {
  if (!posts.length) return <Text className="text-xs text-slate-500">Chưa đăng lần nào.</Text>;
  return [...posts].reverse().map((p) => {
    const [label, tone] = STATE[p.state] ?? [p.state, 'gray' as const];
    const url = safeUrl(p.url);
    return (
      <View key={p.id} testID={`post-${p.id}`} className="gap-1 rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
        <View className="flex-row flex-wrap items-center gap-2">
          <Text className="text-xs font-semibold text-slate-800 dark:text-slate-100">{LABEL[p.platform] ?? p.platform}</Text>
          <Text className="text-xs text-slate-500">v{p.release ?? '?'} · {when(p.at)}{p.publish_at ? ` · hẹn ${when(p.publish_at)}` : ''}</Text>
          <Chip label={label} tone={tone} />
          {url.startsWith('https://') ? <TextLink small label="mở bài" onPress={() => void Linking.openURL(url)} /> : null}
          {p.platform === 'tiktok' && p.text && ['inbox', 'processing'].includes(p.state)
            ? <TextLink small label="sao chép caption" onPress={() => void copyText(p.text!, 'Đã sao chép caption TikTok — dán trong app.')} /> : null}
          {p.state === 'scheduled' && p.publish_at ? (
            <>
              <Text className="text-xs text-slate-500">{relative(toLocal(new Date(p.publish_at)))}</Text>
              {p.platform !== 'facebook' ? <TextLink small label="đổi giờ" onPress={() => onResched(p)} /> : null}
              <TextLink small label="huỷ hẹn" onPress={() => onCancel(p)} />
            </>
          ) : null}
        </View>
        {p.playlist || p.thumbnail ? (
          <Text className="text-xs text-slate-500">
            {p.thumbnail ? `hình thu nhỏ: ảnh ${p.thumbnail}${p.thumbnail_set ? ' ✓' : ''}` : ''}{p.thumbnail && p.playlist ? ' · ' : ''}
            {p.playlist ? `danh sách phát: ${p.playlist.title}${p.playlist.added ? ' ✓' : ''}` : ''}
          </Text>
        ) : null}
        {p.error ? <Text className="text-xs text-red-600 dark:text-red-400">{p.error}</Text> : null}
        {p.note ? <Text className="text-xs text-amber-600 dark:text-amber-400">{p.note}</Text> : null}
      </View>
    );
  });
}

// ------------------------------------------------------------------------------------------- one platform
function YouTubeExtras({ res, post, pick, set, newName, setNewName }: {
  res: PostCheck; post: NonNullable<PlatformCheck['post']>; pick: PublishPick; set: (p: Partial<PublishPick>) => void;
  newName: string; setNewName: (s: string) => void;
}) {
  const lists = usePlaylists(res.job, !!res.accounts.youtube?.connected);
  const pics = res.pictures ?? [];
  const thumb = pics.find((x) => x.id === post.thumbnail);
  const pl = playlistValue(pick.edits);
  const edit = (field: string, v: string) => set({ edits: { ...pick.edits, youtube: { ...(pick.edits.youtube ?? {}), [field]: v } } });
  return (
    <View className="gap-2 md:flex-row">
      <View className="flex-1 gap-1">
        <Text className="text-[11px] text-slate-500">Hình thu nhỏ</Text>
        <View className="flex-row items-center gap-2">
          {/* as tall as the Select (38 px, 9:16): a taller picture pushed this Select below the playlist one */}
          {thumb ? <Image source={{ uri: fileUrl(res.job, thumb.file) }} accessibilityLabel={thumb.id} className="h-[38px] w-[22px] rounded border border-slate-200 dark:border-slate-800" /> : null}
          <View className="flex-1">
            <Select value={post.thumbnail ?? 'none'} label="Hình thu nhỏ" onChange={(v) => edit('thumbnail', v)}
              options={[...pics.map((x) => ({ value: x.id, label: `Ảnh cảnh ${x.id}` })), { value: 'none', label: 'Để YouTube tự chọn khung hình' }]} />
          </View>
        </View>
      </View>
      <View className="flex-1 gap-1">
        <Text className="text-[11px] text-slate-500">Danh sách phát{lists.isPending && lists.fetchStatus !== 'idle' ? ' — đang tải…' : ''}</Text>
        <Select value={pl} label="Danh sách phát" disabled={lists.isPending && lists.fetchStatus !== 'idle'}
          onChange={(v) => set({ edits: playlistEdits(pick.edits, v, lists.data ?? []) })}
          options={[{ value: '', label: '— Không thêm vào danh sách phát —' },
            ...(lists.data ?? []).map((x) => ({ value: x.id, label: `${x.title}${x.count != null ? ` (${x.count})` : ''}` })),
            { value: NEW_PLAYLIST, label: '+ Tạo danh sách phát mới…' }]} />
        {pl === NEW_PLAYLIST ? (
          <Input value={newName} maxLength={150} placeholder="Tên danh sách phát mới" onChangeText={setNewName}
            onBlur={() => edit('playlist_new', newName.trim())} onSubmitEditing={() => edit('playlist_new', newName.trim())} />
        ) : null}
        {lists.isError ? <Text className="text-[11px] text-amber-600 dark:text-amber-400">{lists.error.message}</Text> : null}
      </View>
    </View>
  );
}

function PlatformBlock({ p, res, pick, set }: { p: string; res: PostCheck; pick: PublishPick; set: (x: Partial<PublishPick>) => void }) {
  const router = useRouter();
  const acc = res.accounts[p] ?? {};
  const on = pick.to.includes(p);
  const r = res.posts?.[p];
  const post = r?.post;
  // text being typed: sent when the box is left (each change asks the server again)
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [newName, setNewName] = useState('');
  const val = (f: 'title' | 'text') => typed[f] ?? post?.[f] ?? '';
  const commit = (f: 'title' | 'text') => {
    if (typed[f] === undefined) return;
    set({ edits: { ...pick.edits, [p]: { ...(pick.edits[p] ?? {}), [f]: typed[f]! } } });
    setTyped(({ [f]: _gone, ...rest }) => rest);
  };
  return (
    <View testID={`pub-${p}`} className={`gap-2 rounded-lg border p-3 ${on ? 'border-indigo-500/40 bg-indigo-500/5' : 'border-slate-200 dark:border-slate-800'}`}>
      <View className="flex-row flex-wrap items-center gap-2">
        <Checkbox checked={on} testID={`pub-toggle-${p}`} onChange={(v) => set({ to: PLATFORMS.filter((x) => (x === p ? v : pick.to.includes(x))) })}>
          <Text className="text-sm font-medium text-slate-800 dark:text-slate-100">{LABEL[p]}</Text>
        </Checkbox>
        {acc.connected ? (
          <Text className="text-xs text-emerald-600 dark:text-emerald-400">✓ {acc.account?.name || 'đã kết nối'}{acc.channel ? <Text className="text-slate-500"> · tài khoản của kênh {acc.channel}</Text> : null}</Text>
        ) : <TextLink small label="chưa kết nối — Trạng thái & cấu hình" onPress={() => router.push('/system' as never)} />}
        <View className="flex-1" />
        {on && r ? <Text className={`text-xs ${r.ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500'}`}>{r.ok ? '✓ đăng được' : '✘ chưa đăng được'}</Text> : null}
      </View>
      {on && r ? (
        <>
          <Lines items={r.blocks} block /><Lines items={r.warnings} />
          {post ? (
            <>
              {p === 'youtube' ? (
                <>
                  <View className="gap-2 md:flex-row">
                    <Input className="md:flex-1" maxLength={100} value={val('title')} accessibilityLabel="Tiêu đề YouTube"
                      onChangeText={(t) => setTyped({ ...typed, title: t })} onBlur={() => commit('title')} />
                    <View className="md:w-48"><Select value={post.privacy ?? ''} options={opts(YT_PRIVACY)} label="Quyền xem YouTube"
                      onChange={(v) => set({ privacy: { ...pick.privacy, youtube: v } })} /></View>
                  </View>
                  <YouTubeExtras res={res} post={post} pick={pick} set={set} newName={newName} setNewName={setNewName} />
                </>
              ) : null}
              {p === 'tiktok' && post.mode === 'direct' ? (
                <Select value={post.privacy ?? ''} placeholder="— chọn quyền xem —" options={opts(TT_PRIVACY)} label="Quyền xem TikTok"
                  onChange={(v) => set({ privacy: { ...pick.privacy, tiktok: v } })} />
              ) : null}
              <Input multiline numberOfLines={p === 'youtube' ? 4 : 3} style={{ minHeight: p === 'youtube' ? 96 : 76, textAlignVertical: 'top' }}
                className="font-mono text-xs" value={val('text')} accessibilityLabel={`Nội dung ${LABEL[p]}`}
                onChangeText={(t) => setTyped({ ...typed, text: t })} onBlur={() => commit('text')} />
              <Text className="text-[11px] text-slate-500">
                caption {post.caption}{post.edited ? ' · đã sửa tay' : ''} · nhãn AI {post.ai_label ? 'tự bật' : 'bật tay'}{post.publish_at ? ` · hẹn ${when(post.publish_at)}` : ''}
              </Text>
              {post.made_for_kids ? (                                   // ADR-0053 K5: seen before pressing Đăng
                <Text testID={`kids-${p}`} className="text-xs font-semibold text-sky-700 dark:text-sky-300">
                  🧒 Dành cho trẻ em: Có — YouTube tắt bình luận và quảng cáo cá nhân hoá
                </Text>
              ) : null}
              {(r.requests ?? []).length ? (
                <Text selectable className="rounded bg-slate-100 p-2 font-mono text-[10px] text-slate-500 dark:bg-slate-950">
                  request sẽ gửi ({r.requests!.length}):{'\n'}{JSON.stringify(r.requests, null, 2)}
                </Text>
              ) : null}
            </>
          ) : null}
        </>
      ) : null}
    </View>
  );
}

// ------------------------------------------------------------------------------------------- music licence + AI label
function MusicLicenceForm({ m, busy, onSave }: {
  m: NonNullable<PostCheck['music_licence']>; busy: boolean; onSave: (b: { kind: string; tool: string; author: string; licence: string; url: string }) => void;
}) {
  const [kind, setKind] = useState(m.suggest_ai ? 'ai' : 'licensed');
  const [tool, setTool] = useState(m.suggest_ai ? 'ACE-Step 1.5' : '');
  const [author, setAuthor] = useState('');
  const [licence, setLicence] = useState('');
  const [url, setUrl] = useState('');
  return (
    <View testID="music-licence" className="gap-2 rounded-lg border border-red-500/40 bg-red-500/5 p-3">
      <Text className="text-sm font-semibold text-slate-900 dark:text-slate-100">Nguồn nhạc nền — cần ghi trước khi đăng</Text>
      <Text className="text-xs text-slate-700 dark:text-slate-300">Nhạc <Text className="font-semibold">{m.name || '?'}</Text> là file có sẵn: chọn nhạc do AI tạo, hoặc ghi tác giả + giấy phép. Lưu một lần cho bài này — các video sau dùng cùng bài sẽ tự điền.</Text>
      {m.hint ? <Text className="text-xs text-slate-500">Ghi chú trong thư viện: {m.hint}</Text> : null}
      <View className="flex-row flex-wrap items-center gap-2">
        <View className="w-48"><Radio checked={kind === 'ai'} onPress={() => setKind('ai')} title="Nhạc do AI tạo" /></View>
        <Input className="w-56" value={tool} onChangeText={setTool} placeholder="công cụ, vd ACE-Step 1.5, Suno" />
      </View>
      <View className="flex-row flex-wrap items-center gap-2">
        <View className="w-48"><Radio checked={kind === 'licensed'} onPress={() => setKind('licensed')} title="Nhạc có giấy phép" /></View>
        <Input className="w-44" value={author} onChangeText={setAuthor} placeholder="tác giả" />
        <Input className="w-44" value={licence} onChangeText={setLicence} placeholder="giấy phép, vd CC BY 4.0" />
        <Input className="w-56" value={url} onChangeText={setUrl} placeholder="link (tuỳ chọn)" autoCapitalize="none" />
      </View>
      <View className="flex-row"><Button kind="primary" icon={Save} label="Lưu nguồn nhạc" busy={busy} onPress={() => onSave({ kind, tool, author, licence, url })} /></View>
    </View>
  );
}

function AiLabel({ res }: { res: PostCheck }) {
  const lab = res.ai_label ?? {};
  const plats = Object.entries(lab.platforms ?? {});
  if (!plats.length && !(res.after ?? []).length) return null;
  return (
    <View className="gap-1.5 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
      {plats.length ? <Text className="text-xs font-semibold text-slate-800 dark:text-slate-100">Nhãn nội dung AI{lab.made ? <Text className="font-normal text-slate-500"> — do AI tạo: {lab.made}</Text> : null}</Text> : null}
      {plats.map(([p, h]) => {
        const [t, warn] = LABEL_HOW[h] ?? LABEL_HOW.manual!;
        return <Text key={p} className="text-xs text-slate-700 dark:text-slate-300">{LABEL[p] ?? p}: <Text className={warn ? 'text-amber-600 dark:text-amber-400' : 'text-emerald-600 dark:text-emerald-400'}>{t}</Text></Text>;
      })}
      {(res.after ?? []).length ? <Text className="pt-1 text-xs font-semibold text-slate-800 dark:text-slate-100">Sau khi đăng (không cần tick trước)</Text> : null}
      {(res.after ?? []).map((t) => <Text key={t} className="text-xs text-slate-700 dark:text-slate-300">• {t}</Text>)}
    </View>
  );
}

// ------------------------------------------------------------------------------------------- the dialog
function Reschedule({ post, busy, onSave, onClose }: { post: PostRecord; busy: boolean; onSave: (at: string) => void; onClose: () => void }) {
  const [at, setAt] = useState(post.publish_at ? toLocal(new Date(post.publish_at)) : '');
  return (
    <Dialog open onClose={onClose} title="Đổi giờ đăng" testID="reschedule"
      actions={<><Button label="Thôi" onPress={onClose} /><Button kind="primary" label="Lưu giờ mới" busy={busy}
        onPress={() => (at ? onSave(at) : toast('Chưa chọn giờ.', { type: 'warn' }))} /></>}>
      <SchedulePicker at={at} onChange={setAt} testID="resched-when" />
    </Dialog>
  );
}

/** captions: the job's captions.md (the job page has it; from the video list it is read here) */
export function PublishDialog({ id, captions: given, onClose }: { id: string; captions?: string; onClose: () => void }) {
  const job = useJob(given === undefined ? id : '');
  const captions = given ?? job.data?.captions ?? '';
  const [pick, setPick] = useState<Partial<PublishPick>>({});
  // ticks belong to the checklist text they were ticked on (n items): another checklist → nothing ticked
  const [ticks, setTicks] = useState<{ sig: string; on: boolean[]; n: number }>({ sig: '', on: [], n: 0 });
  const [resched, setResched] = useState<PostRecord | null>(null);
  const first = usePostCheck(id, null, true);
  const d0 = first.data?.defaults;
  const p: PublishPick = {
    to: pick.to ?? d0?.platforms ?? [], caption: pick.caption ?? d0?.caption ?? null, privacy: pick.privacy ?? {}, edits: pick.edits ?? {},
    at: pick.at ?? '', scheduling: pick.scheduling ?? false, again: pick.again ?? false,
  };
  const prev = first.data;
  const allTicked = ticks.n > 0 ? ticks.on.filter(Boolean).length === ticks.n : !(prev?.checklist ?? []).length;
  const body = d0 && p.to.length ? checkBody(p, allTicked) : null;
  const check = usePostCheck(id, body, !!body);
  // the newest answer for what is picked now ({} posts when nothing is picked: no request, was a 400)
  const res: PostCheck | undefined = body ? check.data ?? prev : prev && { ...prev, posts: {} };
  const resSig = (res?.checklist ?? []).join('\n');
  const tickOn = ticks.sig === resSig ? ticks.on : [];
  const done = checklistDone(res, tickOn);
  const act = usePostAct(id);
  const task = useRunTask();
  const set = (x: Partial<PublishPick>) => setPick({ ...p, ...x });
  const loading = check.isFetching || first.isFetching;

  const post = async () => {
    if (!res) return;
    if (loading || !canPost(res, p) || !done) { toast('Đang kiểm tra lại lựa chọn / checklist — chờ một chút rồi bấm Đăng.', { type: 'warn' }); return; }
    if (!(await confirm(postConfirm(id, res, p)))) return;
    await task.run('publish', postParams(id, p));
  };
  const cancel = async (x: PostRecord) => {
    if (!(await confirm({ title: 'Huỷ hẹn đăng?', confirmLabel: 'Huỷ hẹn', danger: true, text: cancelText(x.platform) }))) return;
    act.mutate({ kind: 'cancel', pid: x.id }, { onSuccess: (r) => toast(r.post?.note || 'Đã huỷ hẹn.', { type: 'success' }), onError: (e) => toast(e.message, { type: 'error', ms: 8000 }) });
  };

  return (
    <Dialog open onClose={onClose} title={`Đăng bài #${id}`} size="xl" testID="publish-dialog">
      {!res ? (first.isError ? <Text className="text-sm text-red-500">{first.error.message}</Text> : <Text className="text-sm text-slate-500">Đang kiểm tra…</Text>) : (
        <>
          <View className="flex-row flex-wrap items-center gap-3">
            <Text className="text-sm text-slate-700 dark:text-slate-200">Bản phát hành <Text className="font-semibold">v{res.release ?? '?'}</Text></Text>
            <Text className="text-sm text-slate-700 dark:text-slate-200">Caption</Text>
            <View className="w-20"><Select value={String(p.caption ?? '')} label="Caption" testID="pub-caption"
              options={[1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: String(n) }))}
              onChange={(v) => set({ caption: Number(v), edits: keepExtras(p.edits) })} /></View>
            {loading ? <Text className="text-xs text-slate-400">đang kiểm tra…</Text> : null}
          </View>
          <SchedulePicker at={p.at} scheduling={p.scheduling} onChange={(at) => set({ at, scheduling: true })}
            onScheduling={(s) => set(s ? { scheduling: true } : { scheduling: false, at: '' })} testID="pub-when" />
          <Lines items={res.blocks} block /><Lines items={res.warnings} />
          {PLATFORMS.map((x) => <PlatformBlock key={x} p={x} res={res} pick={p} set={set} />)}
          {res.music_licence ? (
            <MusicLicenceForm m={res.music_licence} busy={act.isPending} onSave={(b) => act.mutate({ kind: 'licence', body: b }, {
              onSuccess: () => toast('Đã lưu nguồn nhạc — checklist đã cập nhật.', { type: 'success' }), onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
            })} />
          ) : null}
          <AiLabel res={res} />
          {(res.checklist ?? []).length ? (
            <View testID="pub-checklist" className="gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3">
              <Text className="text-xs font-semibold text-slate-800 dark:text-slate-100">Checklist trước khi đăng — làm xong rồi tick từng mục</Text>
              {res.checklist!.map((t, i) => (
                <Checkbox key={`${i}-${t}`} checked={!!tickOn[i]} testID={`pub-tick-${i}`}
                  onChange={(v) => { const next = [...tickOn]; next[i] = v; setTicks({ sig: resSig, on: next, n: res.checklist!.length }); }}>
                  <Text className="flex-1 text-xs text-slate-700 dark:text-slate-300">{t}</Text>
                </Checkbox>
              ))}
            </View>
          ) : null}
          <Checkbox checked={p.again} onChange={(v) => set({ again: v })}><Text className="text-xs text-slate-600 dark:text-slate-300">Đăng lại dù bản này đã đăng lên nền tảng đó</Text></Checkbox>
          <View className="flex-row flex-wrap gap-2">
            <Button kind="primary" icon={p.at ? AlarmClock : Send} label={`${p.at ? 'Hẹn đăng' : 'Đăng ngay'} ${p.to.length} nền tảng`} testID="pub-post"
              disabled={!canPost(res, p) || !done} busy={task.pending} onPress={() => void post()} />
            <Button icon={RefreshCw} label="Làm mới trạng thái" busy={act.isPending} onPress={() => act.mutate({ kind: 'refresh' }, {
              onSuccess: (r) => (r.problems ?? []).forEach((m) => toast(m, { type: 'warn', ms: 8000 })), onError: (e) => toast(e.message, { type: 'error' }),
            })} />
            {captions ? <Button icon={Copy} label="Sao chép caption" onPress={() => void copyText(captions, 'Đã sao chép toàn bộ caption.')} /> : null}
          </View>
          <Text className="text-xs font-semibold uppercase tracking-wide text-slate-500">Đã đăng</Text>
          <PostHistory posts={res.history ?? []} onCancel={(x) => void cancel(x)} onResched={setResched} />
        </>
      )}
      {resched ? (
        <Reschedule post={resched} busy={act.isPending} onClose={() => setResched(null)} onSave={(at) => act.mutate({ kind: 'reschedule', pid: resched.id, at }, {
          onSuccess: () => { toast('Đã đổi giờ hẹn.', { type: 'success' }); setResched(null); }, onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
        })} />
      ) : null}
    </Dialog>
  );
}
