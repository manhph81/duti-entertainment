// Tách beat (BeatView.js, docs/BEAT-PLAN.md): a song (file or YouTube link) → its beat without the voice, optionally
// without applause / crowd and noise too (Demucs on this machine). Downloading and separating are background tasks;
// this screen adds, lists, plays, copies to the library, deletes. Karaoke: /beat/<id>/sing.
import { AudioWaveform, History, Plus } from 'lucide-react-native';
import { ScrollView, View } from 'react-native';

import { AddForms, BeatRow, InstallCard } from '@/components/beat/BeatParts';
import { KaraokeHistory } from '@/components/beat/History';
import { SkeletonTable, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { CapOff, Card, PageHeader } from '@/components/ui';
import { separatorsOf } from '@/lib/beat';
import { useBeats } from '@/queries/beat';
import { useTaskOff } from '@/queries/system';

export default function Beat() {
  const off = useTaskOff('beat_split');
  const q = useBeats();
  const skeleton = useSkeleton(q.isPending);
  const d = q.data;
  const seps = separatorsOf(d?.status.separators);
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <PageHeader title="Tách beat" subtitle="Gửi 1 bài nhạc hoặc link YouTube → lấy beat, bỏ lời (và vỗ tay, tạp âm nếu chọn). Chạy trên máy này bằng Demucs." />
      <CapOff reason={off} what="Tách beat / karaoke" />
      {d && !off ? <InstallCard data={d} /> : null}
      {off ? null : <Card title="Thêm bài" icon={Plus}><AddForms data={d} /></Card>}
      <Card title={d ? `${d.items.length} bài` : 'Danh sách'} icon={AudioWaveform} testID="beat-list">
        <View>
          {d ? (d.items.length ? d.items.map((it) => <BeatRow key={it.id} it={it} seps={seps} />)
            : <EmptyState title="Chưa có bài nào" hint="Tải file nhạc lên hoặc dán link YouTube ở trên." />)
            : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
            : skeleton ? <SkeletonTable rows={3} columns={3} /> : null}
        </View>
      </Card>
      <Card title="Lịch sử karaoke" icon={History}><KaraokeHistory /></Card>
    </ScrollView>
  );
}
