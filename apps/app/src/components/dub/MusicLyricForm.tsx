// Lồng nhạc + chạy lyric (ADR-0065): form on /dub?tab=tao when mode = music_lyric.
// Background = video (YouTube/Reel, Tách beat, upload) OR 1 static image; Audio = upload, library, or video's own sound;
// Lyrics = pasted / .lrc / .srt / auto Whisper; Style = 5 ASS presets (typewriter_left, karaoke_amber, scroll_3line, pop_center, minimal_box).
import { useRouter } from 'expo-router';
import { Minus, Music2, Plus } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import { uploadMusicLyricFile } from '@/api/dub';
import { musicFileUrl } from '@/api/files';
import { AudioView } from '@/components/media/Media';
import { AutoPublishFields } from '@/components/publish/AutoPublishFields';
import { Button, canPickFiles, Checkbox, FilePick, Input, Label, Radio, Select, TextLink } from '@/components/ui';
import { channelOptions } from '@/lib/createForm';
import {
  beatOption, checkMusicLyric, clampDb, dubBeats, FIT_MODES, LICENCES, LYRIC_POSITIONS, LYRIC_STYLES,
  ML_AUDIO_KINDS, ML_BG_KINDS, MUSIC_DB, MUSIC_LYRIC_EMPTY, musicTrackOptions, toMusicLyricBody,
  type MusicLyricValues,
} from '@/lib/dub';
import { AUTO_OFF, autoPublishError, type AutoPublishDraft } from '@/lib/publishAuto';
import { useBeats } from '@/queries/beat';
import { useCreateJob } from '@/queries/jobs';
import { useChannels, useMusic } from '@/queries/library';
import { toast } from '@/stores/feedback';

const HINT = 'text-xs text-slate-500';
const DIM_STEPS = [0, 0.2, 0.35, 0.5, 0.65] as const;

export function MusicLyricForm() {
  const router = useRouter();
  const beats = useBeats();
  const tracks = useMusic();
  const channels = useChannels();
  const create = useCreateJob();
  const [v, setV] = useState<MusicLyricValues>(MUSIC_LYRIC_EMPTY);
  const [auto, setAuto] = useState<AutoPublishDraft>(AUTO_OFF);
  const [busyUpload, setBusyUpload] = useState<'bg' | 'audio' | 'lyrics' | null>(null);

  const set = <K extends keyof MusicLyricValues>(k: K, val: MusicLyricValues[K]) => setV((cur) => ({ ...cur, [k]: val }));
  const isImage = v.bg_kind === 'upload_image';
  const priv = v.licence === 'private';
  const songs = dubBeats(beats.data?.items);

  const onBgKind = (bg_kind: MusicLyricValues['bg_kind']) => {
    setV((cur) => ({
      ...cur,
      bg_kind,
      ...(bg_kind === 'upload_image' && cur.audio_kind === 'video' ? { audio_kind: 'upload' } : {}),
    }));
  };

  const handleUpload = async (file: Blob & { name: string }, kind: 'bg' | 'audio' | 'lyrics') => {
    setBusyUpload(kind);
    try {
      const r = await uploadMusicLyricFile(file, kind);
      if (kind === 'lyrics') {
        set('lyrics', r.text ?? '');
        toast(`Đã nạp lời từ ${r.name}.`, { type: 'success' });
      } else if (kind === 'bg' && r.file) {
        setV((cur) => ({ ...cur, bg_file: r.file!, bg_name: r.name }));
        toast(`Đã tải nền: ${r.name}`, { type: 'success' });
      } else if (kind === 'audio' && r.file) {
        setV((cur) => ({ ...cur, audio_file: r.file!, audio_name: r.name }));
        toast(`Đã tải nhạc: ${r.name}`, { type: 'success' });
      }
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    } finally {
      setBusyUpload(null);
    }
  };

  const submit = () => {
    const bad = checkMusicLyric(v, auto) || (priv ? '' : autoPublishError(auto));
    if (bad) { toast(bad, { type: 'warn' }); return; }
    create.mutate(toMusicLyricBody(v, auto) as never, {
      onSuccess: (r) => {
        toast([r.reply, ...r.notes].join('\n'), { type: 'success', ms: 7000 });
        router.replace(`/videos/${r.job}` as never);
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };

  return (
    <View testID="music-lyric-form" className="gap-5">
      <Label text="Tiêu đề video" hint="Tên job + gợi ý tiêu đề khi đăng.">
        <Input value={v.topic} onChangeText={(x) => set('topic', x)} maxLength={200} placeholder="Đêm mưa lofi — Lyric video" testID="ml-topic" />
      </Label>

      <View className="gap-2" testID="ml-bg">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Nền video (Video hoặc 1 Ảnh)</Text>
        {ML_BG_KINDS.map((b) => (
          <View key={b.value} testID={`ml-bg-${b.value}`}>
            <Radio checked={v.bg_kind === b.value} onPress={() => onBgKind(b.value)} title={b.label} hint={b.hint} />
          </View>
        ))}
        {v.bg_kind === 'youtube' ? (
          <View className="ml-6">
            <Input value={v.link} onChangeText={(x) => set('link', x)} maxLength={300} placeholder="https://youtu.be/… · https://www.facebook.com/reel/…" testID="ml-link" />
          </View>
        ) : null}
        {v.bg_kind === 'beat' ? (
          <View className="ml-6">
            <Select value={v.beat_id} onChange={(x) => set('beat_id', x)} testID="ml-beat" placeholder="Chọn bài…" options={songs.map(beatOption)} />
          </View>
        ) : null}
        {(v.bg_kind === 'upload_image' || v.bg_kind === 'upload_video') && canPickFiles ? (
          <View className="ml-6 gap-1.5">
            <FilePick
              accept={isImage ? 'image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp' : 'video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm,.mkv'}
              picked={[]}
              label={busyUpload === 'bg' ? 'Đang tải…' : v.bg_name ? `Đã chọn: ${v.bg_name} (đổi)` : isImage ? 'Chọn 1 ảnh nền (.jpg, .png, .webp)' : 'Chọn video nền (.mp4, .mov, .webm)'}
              onPick={(f) => { if (f[0]) void handleUpload(f[0], 'bg'); }}
              testID="ml-bg-file"
            />
          </View>
        ) : null}

        <View className="mt-1 gap-2 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
          <Text className="text-xs font-medium text-slate-700 dark:text-slate-300">Độ tối phủ nền (giúp chữ lyric nổi bật như video mẫu)</Text>
          <View className="flex-row flex-wrap gap-1.5">
            {DIM_STEPS.map((d) => {
              const on = Math.abs(v.overlay_dim - d) < 0.02;
              return (
                <Pressable key={d} onPress={() => set('overlay_dim', d)} testID={`ml-dim-${Math.round(d * 100)}`}
                  className={`rounded-md border px-2.5 py-1 ${on ? 'border-indigo-500 bg-indigo-500/15' : 'border-slate-300 dark:border-slate-700'}`}>
                  <Text className={`text-xs ${on ? 'font-semibold text-indigo-600 dark:text-indigo-300' : 'text-slate-600 dark:text-slate-300'}`}>{`${Math.round(d * 100)}%`}</Text>
                </Pressable>
              );
            })}
          </View>
          {isImage ? (
            <Checkbox checked={v.ken_burns} onChange={(x) => set('ken_burns', x)} testID="ml-ken-burns">
              Chuyển động zoom chậm nhẹ cho ảnh nền (Ken Burns)
            </Checkbox>
          ) : null}
        </View>
      </View>

      <View className="gap-2" testID="ml-audio">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Nhạc có lời</Text>
        {ML_AUDIO_KINDS.filter((a) => !(isImage && a.value === 'video')).map((a) => (
          <View key={a.value} testID={`ml-audio-${a.value}`}>
            <Radio checked={v.audio_kind === a.value} onPress={() => set('audio_kind', a.value)} title={a.label} hint={a.hint} />
          </View>
        ))}
        {v.audio_kind === 'upload' && canPickFiles ? (
          <View className="ml-6">
            <FilePick
              accept="audio/*,video/mp4,.mp3,.wav,.m4a,.flac,.ogg,.mp4"
              picked={[]}
              label={busyUpload === 'audio' ? 'Đang tải…' : v.audio_name ? `Đã chọn: ${v.audio_name} (đổi)` : 'Chọn file nhạc (.mp3, .wav, .m4a, .mp4…)'}
              onPick={(f) => { if (f[0]) void handleUpload(f[0], 'audio'); }}
              testID="ml-audio-file"
            />
          </View>
        ) : null}
        {v.audio_kind === 'library' ? (
          <View className="ml-6 gap-1">
            {tracks.data ? <Select value={v.music_track} onChange={(x) => set('music_track', x)} options={musicTrackOptions(tracks.data)} testID="ml-music-track" /> : null}
            {v.music_track ? <AudioView src={musicFileUrl(v.music_track)} /> : null}
          </View>
        ) : null}
        <View className="flex-row items-center gap-2">
          <Button small icon={Minus} label="" hint="Nhỏ hơn 1 dB" disabled={v.music_db <= MUSIC_DB.min} onPress={() => set('music_db', clampDb(v.music_db - 1))} />
          <Text className="min-w-16 text-center font-mono text-sm text-slate-700 dark:text-slate-200">{`${v.music_db} dB`}</Text>
          <Button small icon={Plus} label="" hint="To hơn 1 dB" disabled={v.music_db >= MUSIC_DB.max} onPress={() => set('music_db', clampDb(v.music_db + 1))} />
          {v.music_db !== 0 ? <TextLink small label="Mặc định 0 dB" onPress={() => set('music_db', 0)} /> : null}
        </View>
      </View>

      <View className="gap-1.5">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Lời bài hát (tuỳ chọn — có thể dán .lrc hoặc lời thuần)</Text>
        <Input value={v.lyrics} onChangeText={(x) => set('lyrics', x)} multiline numberOfLines={6} maxLength={20000}
          placeholder="Dán lời bài hát hoặc nội dung file .lrc (để trống = Whisper tự nghe và tách lời từ nhạc)" className="min-h-32" testID="ml-lyrics" />
        {canPickFiles ? (
          <FilePick accept=".lrc,.srt,.txt,text/plain" picked={[]} label={busyUpload === 'lyrics' ? 'Đang đọc…' : 'Nạp từ file (.lrc, .srt, .txt)'}
            onPick={(f) => { if (f[0]) void handleUpload(f[0], 'lyrics'); }} testID="ml-lyrics-file" />
        ) : null}
      </View>

      <View className="gap-2" testID="ml-styles">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Mẫu hiển thị Lyrics</Text>
        <View className="gap-2">
          {LYRIC_STYLES.map((st) => {
            const on = v.lyric_style === st.value;
            return (
              <Pressable key={st.value} onPress={() => set('lyric_style', st.value)} testID={`ml-style-${st.value}`}
                className={`flex-row items-center justify-between gap-3 rounded-lg border p-3 ${on ? 'border-indigo-500 bg-indigo-500/10' : 'border-slate-200 dark:border-slate-800'}`}>
                <View className="flex-1 gap-0.5">
                  <Text className={`text-sm font-semibold ${on ? 'text-indigo-600 dark:text-indigo-300' : 'text-slate-800 dark:text-slate-200'}`}>{st.label}</Text>
                  <Text className={HINT}>{st.hint}</Text>
                </View>
                <View className="min-w-28 items-center justify-center rounded bg-slate-900 px-2.5 py-2">
                  <Text className="text-center font-mono text-[11px] text-white">{st.preview}</Text>
                </View>
              </Pressable>
            );
          })}
        </View>
        <View className="gap-1.5">
          <Text className="text-xs font-medium text-slate-700 dark:text-slate-300">Vị trí hiển thị trên khung hình</Text>
          <View className="flex-row flex-wrap gap-1.5">
            {LYRIC_POSITIONS.map((p) => {
              const on = v.lyric_pos === p.value;
              return (
                <Pressable key={p.value} onPress={() => set('lyric_pos', p.value)} testID={`ml-pos-${p.value}`}
                  className={`rounded-md border px-2.5 py-1 ${on ? 'border-indigo-500 bg-indigo-500/15' : 'border-slate-300 dark:border-slate-700'}`}>
                  <Text className={`text-xs ${on ? 'font-semibold text-indigo-600 dark:text-indigo-300' : 'text-slate-600 dark:text-slate-300'}`}>{p.label}</Text>
                </Pressable>
              );
            })}
          </View>
        </View>
        <Checkbox checked={v.strip_accents} onChange={(x) => set('strip_accents', x)} testID="ml-strip-accents">
          Bỏ dấu tiếng Việt khi hiển thị (vd: “man dem den” — kiểu aesthetic như video mẫu)
        </Checkbox>
      </View>

      <View className="gap-2" testID="ml-licence">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Nguồn quyền dùng của nền/nhạc <Text className="text-red-500">*</Text></Text>
        {LICENCES.map((l) => (
          <Radio key={l.value} checked={v.licence === l.value} onPress={() => { set('licence', l.value); if (l.value === 'private') setAuto((a) => ({ ...a, on: false })); }} title={l.label} hint={l.hint} />
        ))}
      </View>

      <View className="gap-4 md:flex-row">
        <View className="md:w-60">
          <Label text="Khung hình">
            <Select value={v.aspect} onChange={(x) => set('aspect', x === '16:9' ? '16:9' : '9:16')} testID="ml-aspect"
              options={[{ value: '9:16', label: '9:16 dọc (Shorts / Reels / TikTok)' }, { value: '16:9', label: '16:9 ngang (YouTube)' }]} />
          </Label>
        </View>
        {!isImage ? (
          <View className="md:flex-1">
            <Label text="Khi video gốc khác khung">
              <Select value={v.fit_mode} onChange={(x) => set('fit_mode', x === 'crop' ? 'crop' : 'blur')}
                options={FIT_MODES.map((f) => ({ value: f.value, label: f.label }))} />
            </Label>
          </View>
        ) : null}
      </View>

      <View className="gap-4 md:flex-row">
        <View className="md:w-48">
          <Label text="Bỏ đầu (giây)" hint="Cắt đoạn đầu file nhạc / video.">
            <Input value={v.start_s} onChangeText={(x) => set('start_s', x.replace(/[^0-9.,]/g, ''))} keyboardType="decimal-pad" maxLength={6} placeholder="0" testID="ml-start" />
          </Label>
        </View>
        <View className="md:w-48">
          <Label text="Cắt tới giây" hint="Vd 150 (= 2p30s). Trống = hết file.">
            <Input value={v.end_s} onChangeText={(x) => set('end_s', x.replace(/[^0-9.,]/g, ''))} keyboardType="decimal-pad" maxLength={6} placeholder="hết" testID="ml-end" />
          </Label>
        </View>
      </View>

      <Label text="📺 Kênh" hint="Tài khoản đăng bài + hashtag của kênh.">
        <Select value={v.channel} options={channelOptions(channels.data)} onChange={(x) => set('channel', x)} disabled={!channels.data} testID="ml-channel" />
      </Label>

      <Checkbox checked={v.auto_approve} onChange={(x) => set('auto_approve', x)} testID="ml-auto-approve">
        🤖 Tự duyệt — không dừng chờ kiểm tra lại lyric trước khi render
      </Checkbox>

      {priv ? (
        <View className="gap-1 rounded-lg border border-slate-300 p-3 opacity-70 dark:border-slate-700">
          <Text className="text-sm font-semibold text-slate-700 dark:text-slate-300">📤 Tự đăng — tắt</Text>
          <Text className={HINT}>Nguồn “chỉ dùng riêng”: studio không bao giờ đăng video này.</Text>
        </View>
      ) : <AutoPublishFields value={auto} onChange={setAuto} channel={v.channel} />}

      <View className="flex-row items-center gap-3">
        <Button kind="cta" icon={Music2} label={create.isPending ? 'Đang tạo…' : 'Tạo video nhạc + lyric'} busy={create.isPending} onPress={submit} testID="ml-submit" />
        <TextLink label="Huỷ" onPress={() => router.push('/videos' as never)} />
      </View>
    </View>
  );
}
