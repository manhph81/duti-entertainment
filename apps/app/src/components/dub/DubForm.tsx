// Tab "Tạo" of Lồng tiếng truyện (ADR-0059, docs/STORY-DUB-PLAN.md D6): a written story (pasted or from a file) + the video
// (a YouTube link or a Tách beat song with its video) + its licence, frame, voice, karaoke subtitles, music level, the part
// of the video used, nhạc nền (the video's own sound or a library track, ADR-0061), Tự đăng (ADR-0036; never for a "chỉ dùng riêng" video) → POST /api/jobs (pipeline story-dub) → the
// job page, where the person listens to the separated sound, reads the lines, approves and posts.
import { useRouter } from 'expo-router';
import { BookAudio, Minus, Music2, Play, Plus } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import { MusicLyricForm } from './MusicLyricForm';

import { storyFromFile } from '@/api/dub';
import { musicFileUrl, voiceSampleUrl } from '@/api/files';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { AudioView } from '@/components/media/Media';
import { AutoPublishFields } from '@/components/publish/AutoPublishFields';
import { Button, canPickFiles, Checkbox, FilePick, Input, Label, Radio, Select, TextLink } from '@/components/ui';
import { channelOptions, KOKORO_VOICES, LANGUAGES, voicesOf } from '@/lib/createForm';
import {
  beatOption, beatUsable, checkDub, clampDb, cleanStory, DUB_EMPTY, dubBeats, FIT_MODES, LICENCES, loopsFor, MAX_LOOPS, minutesText,
  MUSIC_DB, MUSIC_KINDS, musicTrackOptions, paragraphs, STORY_MAX, storyStats, titleOf, toDubBody, type DubValues,
} from '@/lib/dub';
import { duration } from '@/lib/format';
import { AUTO_OFF, autoPublishError, type AutoPublishDraft } from '@/lib/publishAuto';
import { OUTLINE_ACCEPT } from '@/lib/series';
import { useBeats } from '@/queries/beat';
import { useCreateJob } from '@/queries/jobs';
import { useChannels, useMusic, useVoices } from '@/queries/library';
import { useTaskOff } from '@/queries/system';
import { toast } from '@/stores/feedback';

const HINT = 'text-xs text-slate-500';
const WARN = 'text-xs text-amber-700 dark:text-amber-400';

/** the length the story will be read in, and what that means for where it can be posted */
function Estimate({ story, language }: { story: string; language: DubValues['language'] }) {
  const s = storyStats(story, undefined, language);
  if (!s.chars) return <Text className={HINT} testID="dub-estimate">Dán truyện viết sẵn: studio đọc nguyên văn, không viết lại.</Text>;
  const over = s.chars > STORY_MAX;
  return (
    <View className="gap-0.5">
      <Text className={over ? 'text-xs text-red-500' : HINT} testID="dub-estimate">
        {`${s.chars}/${STORY_MAX} ký tự · ${s.syllables} ${s.unit} · ${s.sentences} câu · ${s.paragraphs} đoạn · ${minutesText(s.seconds)} giọng đọc`}
      </Text>
      {s.seconds > 180 ? (
        <Text className={WARN} testID="dub-estimate-long">
          {`Dài hơn 3 phút: đăng YouTube / Facebook dạng video thường (không phải Shorts / Reels)${s.seconds > 600 ? ' · TikTok chỉ nhận ≤ 10 phút' : ''}.`}
        </Text>
      ) : null}
    </View>
  );
}

/** the voice of the job (Kho giọng) + Đọc thử the first paragraph of the story with it (task tts_try) */
function VoiceField({ value, onChange, story, language }: {
  value: string; onChange: (v: string) => void; story: string; language: DubValues['language'];
}) {
  const voices = useVoices();
  const task = useRunTask();
  const off = useTaskOff('tts_try');
  const en = language === 'en';                                    // an English story: the Kokoro voices (ADR-0062)
  const list = voicesOf(voices.data, language);
  const fallback = en ? voices.data?.tts?.en?.voice || KOKORO_VOICES[0]!.id : voices.data?.tts?.voice || '';
  const voice = value || fallback;
  const provider = en ? 'kokoro' : list.find((x) => x.id === voice)?.provider || voices.data?.tts?.provider || 'vieneu';
  const sample = (voices.data?.samples ?? []).filter((s) => s.provider === provider && s.voice === voice).sort((a, b) => b.mtime - a.mtime)[0];
  const tryIt = () => {
    if (!voice) { toast('Chọn giọng trước.', { type: 'warn' }); return; }
    const text = (paragraphs(cleanStory(story))[0] ?? '').replace(/\s+/g, ' ').slice(0, 300);
    void task.run('tts_try', { provider, voice, ...(text ? { text } : {}) });
  };
  return (
    <Label text="Giọng đọc" hint={list.length ? 'Đọc thử đọc đoạn đầu của truyện bằng giọng đang chọn; nghe ở dưới khi xong.' : 'Chưa có danh sách giọng — mở Kho giọng → Lấy danh sách giọng.'}>
      <View className="gap-2">
        <View className="flex-row flex-wrap items-center gap-2">
          <View className="min-w-64 flex-1">
            <Select value={list.some((x) => x.id === value) ? value : ''} onChange={onChange} testID="dub-voice"
              options={[{ value: '', label: `Theo mặc định: ${fallback || 'config'}` }, ...list.map((x) => ({ value: x.id, label: x.label, group: x.group }))]} />
          </View>
          {off ? null : <Button small icon={Play} label="Đọc thử" busy={task.pending} onPress={tryIt} testID="dub-voice-try" />}
        </View>
        {sample ? (
          <View className="gap-0.5">
            <Text className="text-[11px] text-slate-500">Bản đọc thử gần nhất · {sample.voice}{sample.audio_s ? ` · ${duration(sample.audio_s)}` : ''}</Text>
            <AudioView src={voiceSampleUrl(sample.name, sample.mtime)} testID="dub-voice-sample" />
          </View>
        ) : null}
      </View>
    </Label>
  );
}

/** nhạc nền (ADR-0061): the video's own sound (voice removed) or a track of the music library, and how loud under the voice.
 * Also on the job page (DubSteps RenderStep) to change it after the job was made. */
export function MusicFields({ music, track, db, onMusic, onTrack, onDb }: {
  music: DubValues['music']; track: string; db: number;
  onMusic: (m: DubValues['music']) => void; onTrack: (t: string) => void; onDb: (db: number) => void;
}) {
  const tracks = useMusic();
  const lib = music === 'library';
  return (
    <View className="gap-2" testID="dub-music">
      <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Nhạc nền</Text>
      {MUSIC_KINDS.map((m) => (
        <View key={m.value} testID={`dub-music-${m.value}`}>
          <Radio checked={music === m.value} onPress={() => onMusic(m.value)} title={m.label} hint={m.hint} />
        </View>
      ))}
      {lib ? (
        <View className="ml-6 gap-1">
          {tracks.data ? (
            <Select value={track} onChange={onTrack} options={musicTrackOptions(tracks.data)} testID="dub-music-track" />
          ) : <Text className={HINT}>{tracks.isError ? 'Không đọc được Thư viện nhạc.' : 'Đang tải Thư viện nhạc…'}</Text>}
          {tracks.data && !tracks.data.length ? <Text className={WARN}>Thư viện nhạc trống — thêm bài ở Thư viện → Nhạc.</Text> : null}
          {track ? <AudioView src={musicFileUrl(track)} testID="dub-music-play" /> : null}
          <Text className={HINT}>Bài ngắn hơn lời đọc thì lặp lại, nối mờ 2 giây. Trước khi đăng, checklist hỏi tác giả / giấy phép của bài.</Text>
        </View>
      ) : null}
      <View className="flex-row items-center gap-2">
        <Button small icon={Minus} label="" hint="Nhỏ hơn 1 dB" disabled={db <= MUSIC_DB.min} onPress={() => onDb(clampDb(db - 1))} testID="dub-music-down" />
        <Text className="min-w-16 text-center font-mono text-sm text-slate-700 dark:text-slate-200" testID="dub-music-db">{`${db} dB`}</Text>
        <Button small icon={Plus} label="" hint="To hơn 1 dB" disabled={db >= MUSIC_DB.max} onPress={() => onDb(clampDb(db + 1))} testID="dub-music-up" />
        {db !== MUSIC_DB.default ? <TextLink small label={`Mặc định ${MUSIC_DB.default}`} onPress={() => onDb(MUSIC_DB.default)} /> : null}
      </View>
      <Text className={HINT}>{`${MUSIC_DB.min} … ${MUSIC_DB.max} dB; tự nhỏ đi khi có lời đọc.`}</Text>
    </View>
  );
}

export function DubForm({ beat }: { beat?: string }) {
  const router = useRouter();
  const beats = useBeats();
  const channels = useChannels();
  const create = useCreateJob();
  const [mode, setMode] = useState<'story' | 'music_lyric'>('story');
  const [v, setV] = useState<DubValues>(DUB_EMPTY);
  const [auto, setAuto] = useState<AutoPublishDraft>(AUTO_OFF);
  const [reading, setReading] = useState(false);
  const topicTouched = useRef(false);
  const preset = useRef('');

  // /dub?beat=<id> (the button on a Tách beat song): that song is the video
  useEffect(() => {
    if (!beat || preset.current === beat) return;
    preset.current = beat;
    setV((cur) => ({ ...cur, source: 'beat', beat_id: beat }));
  }, [beat]);

  const set = <K extends keyof DubValues>(k: K, val: DubValues[K]) => setV((cur) => ({ ...cur, [k]: val }));
  const setStory = (story: string) => setV((cur) => {
    const t = titleOf(story);                                    // a "# Title" on top fills the title until it is typed by hand
    return { ...cur, story, ...(t && !topicTouched.current ? { topic: t } : {}) };
  });
  const setLicence = (licence: DubValues['licence']) => {
    set('licence', licence);
    if (licence === 'private') setAuto((a) => ({ ...a, on: false }));   // never posted (ADR-0059 §9)
  };
  const readFile = async (file: Blob & { name: string }) => {
    setReading(true);
    try {
      const r = await storyFromFile(file);
      setStory(r.text);
      toast(`Đã đọc ${r.name}: ${r.chars} ký tự — xem lại rồi tạo.`, { type: 'success' });
    } catch (e) {
      toast((e as Error).message, { type: 'error', ms: 8000 });
    } finally {
      setReading(false);
    }
  };

  const songs = dubBeats(beats.data?.items);
  const song = beats.data?.items.find((x) => x.id === v.beat_id);
  const songNote = v.source !== 'beat' || !v.beat_id || !beats.data ? ''
    : !song ? `Không thấy bài ${v.beat_id} ở Tách beat.`
    : !beatUsable(song) ? 'Bài này tải lên từ file, không có video — chọn bài YouTube.'
    : song.has_video ? '' : 'Bài chưa có video: studio tải video từ YouTube ở bước Nguồn video.';
  const spoken = storyStats(v.story, undefined, v.language).seconds;
  const loops = v.source === 'beat' ? loopsFor(spoken, song?.source?.duration_s, v) : null;
  const priv = v.licence === 'private';

  const submit = () => {
    const bad = checkDub(v, auto) || (priv ? '' : autoPublishError(auto));
    if (bad) { toast(bad, { type: 'warn' }); return; }
    create.mutate(toDubBody(v, auto), {
      onSuccess: (r) => {
        toast([r.reply, ...r.notes].join('\n'), { type: 'success', ms: 7000 });
        router.replace(`/videos/${r.job}` as never);
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };

  return (
    <View testID="dub-form" className="mx-auto w-full max-w-2xl gap-5 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      <View className="flex-row gap-2" testID="dub-mode-switch">
        <Pressable onPress={() => setMode('story')} testID="dub-mode-story"
          className={`flex-1 flex-row items-center justify-center gap-1.5 rounded-lg border px-3 py-2 ${mode === 'story' ? 'border-indigo-500 bg-indigo-500/10' : 'border-slate-200 dark:border-slate-800'}`}>
          <BookAudio size={16} color={mode === 'story' ? '#6366f1' : '#64748b'} />
          <Text className={`text-sm font-medium ${mode === 'story' ? 'text-indigo-600 dark:text-indigo-300' : 'text-slate-600 dark:text-slate-400'}`}>Lồng tiếng truyện</Text>
        </Pressable>
        <Pressable onPress={() => setMode('music_lyric')} testID="dub-mode-music-lyric"
          className={`flex-1 flex-row items-center justify-center gap-1.5 rounded-lg border px-3 py-2 ${mode === 'music_lyric' ? 'border-indigo-500 bg-indigo-500/10' : 'border-slate-200 dark:border-slate-800'}`}>
          <Music2 size={16} color={mode === 'music_lyric' ? '#6366f1' : '#64748b'} />
          <Text className={`text-sm font-medium ${mode === 'music_lyric' ? 'text-indigo-600 dark:text-indigo-300' : 'text-slate-600 dark:text-slate-400'}`}>Lồng nhạc & Lyric</Text>
        </Pressable>
      </View>

      {mode === 'music_lyric' ? <MusicLyricForm /> : <>
      <Label text="Ngôn ngữ của truyện" hint={v.language === 'en'
        ? 'Truyện viết sẵn tiếng Anh, đọc nguyên văn bằng giọng Kokoro; phụ đề karaoke theo từng từ, caption tiếng Anh.'
        : 'Truyện tiếng Việt, giọng VieNeu (Kho giọng).'}>
        <View className="md:w-60">
          <Select value={v.language} testID="dub-language" options={LANGUAGES.map((l) => ({ value: l.value, label: l.label }))}
            onChange={(x) => setV((cur) => ({ ...cur, language: x === 'en' ? 'en' : 'vi', voice: '' }))} />
        </View>
      </Label>

      <View className="gap-1.5">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Truyện</Text>
        <Input value={v.story} onChangeText={setStory} multiline numberOfLines={v.story ? 12 : 6} maxLength={STORY_MAX * 2}
          placeholder="Dán truyện viết sẵn ở đây — studio đọc nguyên văn từng câu, phụ đề giữ đúng chữ của bạn." className={v.story ? 'min-h-64' : 'min-h-32'} testID="dub-story" />
        <View className="flex-row flex-wrap items-center gap-2">
          {canPickFiles ? (
            <FilePick accept={OUTLINE_ACCEPT} picked={[]} label={reading ? 'Đang đọc…' : 'Chọn file (.txt, .md, .docx)'}
              onPick={(f) => { if (f[0]) void readFile(f[0]); }} testID="dub-story-file" />
          ) : null}
        </View>
        <Estimate story={v.story} language={v.language} />
      </View>

      <Label text="Tiêu đề truyện" hint="Tên job + gợi ý tiêu đề khi đăng. Dòng “# Tiêu đề” đầu file .md tự điền vào đây.">
        <Input value={v.topic} onChangeText={(x) => { topicTouched.current = true; set('topic', x); }} maxLength={200} placeholder="Cô dâu bị bỏ rơi ngày cưới" testID="dub-topic" />
      </Label>

      <View className="gap-2" testID="dub-source">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Video nền</Text>
        <Radio checked={v.source === 'link'} onPress={() => set('source', 'link')} title="Link YouTube / Facebook Reel"
          hint={v.music === 'library' ? 'Studio tải video (≤ 15 phút); tiếng gốc bỏ hẳn (nhạc nền là nhạc thư viện).'
            : 'Studio tải video (≤ 15 phút), tách lời gốc bằng Tách beat, giữ nhạc + tiếng động.'} />
        {v.source === 'link' ? (
          <View className="ml-6">
            <Input value={v.link} onChangeText={(x) => set('link', x)} maxLength={300} placeholder="https://youtu.be/… · https://www.facebook.com/reel/…" testID="dub-link" />
          </View>
        ) : null}
        <Radio checked={v.source === 'beat'} onPress={() => set('source', 'beat')} title="Một bài ở Tách beat"
          hint="Bài lấy từ YouTube / Facebook Reel (có video, hoặc studio tải video): dùng lại bản đã tách lời." />
        {v.source === 'beat' ? (
          <View className="ml-6 gap-1">
            {beats.data ? (
              <Select value={v.beat_id} onChange={(x) => set('beat_id', x)} testID="dub-beat" placeholder="Chọn bài…"
                options={[...(song && !beatUsable(song) ? [{ value: song.id, label: `${song.title} · không có video`, disabled: true }] : []), ...songs.map(beatOption)]} />
            ) : <Text className={HINT}>{beats.isError ? 'Không đọc được danh sách Tách beat.' : 'Đang tải danh sách Tách beat…'}</Text>}
            {beats.data && !songs.length ? <Text className={HINT}>Chưa có bài YouTube nào ở Tách beat — dán link ở trên hoặc thêm bài ở Tách beat.</Text> : null}
            {songNote ? <Text className={WARN} testID="dub-beat-note">{songNote}</Text> : null}
            <TextLink small label="Mở Tách beat" onPress={() => router.push('/beat' as never)} />
          </View>
        ) : null}
        {loops !== null && loops > MAX_LOOPS ? (
          <Text className={WARN} testID="dub-loops">
            {`Video dùng ${duration(song?.source?.duration_s)} — truyện ${minutesText(spoken).slice(2)}: video lặp ≈ ${Math.ceil(loops)} vòng (> ${MAX_LOOPS} dễ nhàm). Nên chọn video dài hơn.`}
          </Text>
        ) : null}
      </View>

      <View className="gap-2" testID="dub-licence">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Nguồn quyền dùng của video <Text className="text-red-500">*</Text></Text>
        {LICENCES.map((l) => (
          <View key={l.value} testID={`dub-licence-${l.value}`}>
            <Radio checked={v.licence === l.value} onPress={() => setLicence(l.value)} title={l.label} hint={l.hint} />
          </View>
        ))}
        <Text className={HINT}>Đăng lại video của người khác dễ bị Content ID / gỡ. Caption ghi nguồn video gốc + nhãn giọng AI.</Text>
      </View>

      <View className="gap-4 md:flex-row">
        <View className="md:w-60">
          <Label text="Khung hình">
            <Select value={v.aspect} onChange={(x) => set('aspect', x === '16:9' ? '16:9' : '9:16')} testID="dub-aspect"
              options={[{ value: '9:16', label: '9:16 dọc (Shorts / Reels / TikTok)' }, { value: '16:9', label: '16:9 ngang (YouTube)' }]} />
          </Label>
        </View>
        <View className="md:flex-1">
          <Label text="Khi video gốc khác khung" hint={FIT_MODES.find((f) => f.value === v.fit_mode)?.hint}>
            <Select value={v.fit_mode} onChange={(x) => set('fit_mode', x === 'crop' ? 'crop' : 'blur')} testID="dub-fit"
              options={FIT_MODES.map((f) => ({ value: f.value, label: f.label }))} />
          </Label>
        </View>
      </View>

      <VoiceField value={v.voice} onChange={(x) => set('voice', x)} story={v.story} language={v.language} />

      <MusicFields music={v.music} track={v.music_track} db={v.music_db}
        onMusic={(m) => set('music', m)} onTrack={(t) => set('music_track', t)} onDb={(x) => set('music_db', x)} />

      <View className="gap-4 md:flex-row md:items-start">
        <View className="gap-1 md:flex-1">
          <Checkbox checked={v.subtitles} onChange={(x) => set('subtitles', x)} testID="dub-subtitles">Phụ đề karaoke (tô màu từng chữ khi đọc)</Checkbox>
        </View>
      </View>

      <View className="gap-4 md:flex-row">
        <View className="md:w-48">
          <Label text="Bỏ đầu video (giây)" hint="Bỏ đoạn mở đầu / logo.">
            <Input value={v.start_s} onChangeText={(x) => set('start_s', x.replace(/[^0-9.,]/g, ''))} keyboardType="decimal-pad" maxLength={6} placeholder="0" testID="dub-start" />
          </Label>
        </View>
        <View className="md:w-48">
          <Label text="Chỉ dùng tới giây" hint="Trống = tới hết video.">
            <Input value={v.end_s} onChangeText={(x) => set('end_s', x.replace(/[^0-9.,]/g, ''))} keyboardType="decimal-pad" maxLength={6} placeholder="hết" testID="dub-end" />
          </Label>
        </View>
      </View>

      <Label text="📺 Kênh" hint="Tài khoản đăng bài + hashtag của kênh.">
        <Select value={v.channel} options={channelOptions(channels.data)} onChange={(x) => set('channel', x)} disabled={!channels.data} testID="dub-channel" />
      </Label>

      <View className="gap-1 rounded-lg border border-indigo-500/30 bg-indigo-500/5 p-3">
        <Checkbox checked={v.auto_approve} onChange={(x) => set('auto_approve', x)} testID="dub-auto-approve">
          <Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">🤖 Tự duyệt — không dừng chờ nghe nguồn / đọc khúc</Text>
        </Checkbox>
        <Text className="ml-7 text-xs text-slate-500">Lịch sử ghi “tự duyệt”. Nên để tắt lần đầu với một loại video: nghe xem lời gốc đã sạch chưa.</Text>
      </View>

      {priv ? (
        <View className="gap-1 rounded-lg border border-slate-300 p-3 opacity-70 dark:border-slate-700" testID="auto-publish-off">
          <Text className="text-sm font-semibold text-slate-700 dark:text-slate-300">📤 Tự đăng — tắt</Text>
          <Text className={HINT}>Video nguồn “chỉ dùng riêng”: studio không bao giờ đăng video này.</Text>
        </View>
      ) : <AutoPublishFields value={auto} onChange={setAuto} channel={v.channel} />}

      <View className="flex-row items-center gap-3">
        <Button kind="cta" icon={BookAudio} label={create.isPending ? 'Đang tạo…' : 'Tạo job lồng tiếng'} busy={create.isPending} onPress={submit} testID="dub-submit" />
        <TextLink label="Huỷ" onPress={() => router.push('/videos' as never)} />
      </View>
      </>}
    </View>
  );
}
