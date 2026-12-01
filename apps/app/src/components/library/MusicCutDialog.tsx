// "Dùng cho job…" (UseForm of MusicView.js): a library track → a job, cut where the suggestion says (start / length you
// can change) → task music_use (cut + new contact sheet). From the music library the track is fixed and you pick the job;
// from a job page the job is fixed and you pick the track.
import { useQuery } from '@tanstack/react-query';
import { Scissors } from 'lucide-react-native';
import { useState } from 'react';
import { Text, View } from 'react-native';

import { musicFileUrl } from '@/api/files';
import { listJobs } from '@/api/jobs';
import { suggestMusic } from '@/api/library';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { AudioView } from '@/components/media/Media';
import { Button, Command, Dialog, Input, Label, Select } from '@/components/ui';
import { duration } from '@/lib/format';
import { clockSeconds, cutJobs, musicUseParams, suggestFields, suggestText } from '@/lib/music';
import { keys } from '@/queries/keys';
import { useMusic } from '@/queries/library';
import { toast } from '@/stores/feedback';

export function MusicCutDialog({ open, onClose, name: fixedName, job: fixedJob }: {
  open: boolean; onClose: () => void; name?: string; job?: string;
}) {
  const [pickedName, setName] = useState('');
  const [pickedJob, setJob] = useState('');
  const name = fixedName ?? pickedName;
  const job = fixedJob ?? pickedJob;
  // start / length follow the suggestion for this job + track until the person types their own
  const pair = `${job}|${name}`;
  const [typed, setTyped] = useState<{ pair: string; start?: string; length?: string }>({ pair: '' });
  const task = useRunTask();
  const music = useMusic();
  const jobs = useQuery({
    queryKey: [...keys.jobs.all, 'music-cut'], queryFn: () => listJobs({ size: 200 }),
    enabled: open && !fixedJob, select: (d) => cutJobs(d.items),
  });
  const sg = useQuery({
    queryKey: [...keys.library.music, 'suggest', job, name], queryFn: () => suggestMusic(job, name),
    enabled: open && !!job && !!name, retry: false, staleTime: 60_000,
  });

  const fromSg = sg.data ? suggestFields(sg.data) : { start: '0:00', length: '' };
  const mine = typed.pair === pair ? typed : { pair };
  const start = mine.start ?? fromSg.start;
  const length = mine.length ?? fromSg.length;
  const setStart = (s: string) => setTyped({ ...mine, start: s });
  const setLength = (s: string) => setTyped({ ...mine, length: s });

  const submit = async () => {
    if (!job) { toast('Chọn job trước.', { type: 'warn' }); return; }
    if (!name) { toast('Chọn bài nhạc trước.', { type: 'warn' }); return; }
    onClose();
    await task.run('music_use', musicUseParams(job, name, start, length));
  };
  const from = clockSeconds(start);
  return (
    <Dialog open={open} onClose={onClose} title={fixedName ? `Dùng “${fixedName}” cho job` : `Chọn nhạc thư viện cho #${fixedJob}`} testID="music-cut"
      actions={(
        <>
          <Button label="Huỷ" onPress={onClose} />
          <Button kind="primary" icon={Scissors} label="Cắt nhạc vào job" busy={task.pending} onPress={() => void submit()} testID="music-cut-go" />
        </>
      )}>
      {fixedJob ? null : (
        <Label text="Job">
          <Select value={job} testID="music-cut-job" placeholder={jobs.isPending ? 'Đang tải…' : '— chọn job —'} onChange={setJob} label="Job"
            options={(jobs.data ?? []).map((j) => ({ value: j.id, label: `#${j.id} · ${j.topic}${j.via === 'line' ? ' (LINE)' : ''}` }))} />
        </Label>
      )}
      {fixedName ? null : (
        <Label text="Bài nhạc (mới nhất trước)">
          <Select value={name} testID="music-cut-name" placeholder={music.isPending ? 'Đang tải…' : '— chọn bài —'} onChange={setName} label="Bài nhạc"
            options={(music.data ?? []).map((t) => ({ value: t.name, label: `${t.name}${t.duration_s ? ` · ${duration(t.duration_s)}` : ''}` }))} />
        </Label>
      )}
      <Text testID="music-cut-suggest" className="text-xs text-slate-500">
        {!job || !name ? 'Chọn job và bài để xem đoạn nên cắt.' : sg.isPending ? 'Đang tìm đoạn hay nhất…'
          : sg.isError ? `Không gợi ý được: ${sg.error.message}` : sg.data ? suggestText(sg.data) : ''}
      </Text>
      <View className="flex-row gap-3">
        <View className="flex-1"><Label text="Bắt đầu từ (vd 0:45)"><Input value={start} onChangeText={setStart} testID="music-cut-start" /></Label></View>
        <View className="flex-1"><Label text="Độ dài (trống = đúng độ dài video)"><Input value={length} onChangeText={setLength} placeholder="giây hoặc 1:05" testID="music-cut-length" /></Label></View>
      </View>
      {name ? (
        <Label text="Nghe từ điểm bắt đầu">
          <AudioView src={`${musicFileUrl(name)}${from ? `#t=${from}` : ''}`} />
        </Label>
      ) : null}
      <Text className="text-[11px] text-slate-500">Cắt nhạc vào job (giữ bài gốc). Job đã có giọng/ảnh thì contact sheet được làm lại → duyệt rồi render lại.</Text>
      <Command cmd={`./scripts/music_cut.sh <job> --src "${name || '<bài>'}" --from <bắt đầu> --length <giây>`} />
    </Dialog>
  );
}
