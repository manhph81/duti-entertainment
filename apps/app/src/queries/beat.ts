// Tách beat + karaoke: the song list (polls while a song downloads / separates), the takes of a song (polls while one
// scores), its lyrics (polls while they are made), the karaoke history, and the actions.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  beatFromLink, beatHistory, beatLyrics, beatTakes, beatToLibrary, chooseBeatVersion, listBeats, removeBeat, removeTake,
  saveLyrics, setKaraokePitch, setTakeSinger, uploadBeat, uploadTake,
} from '@/api/beat';
import type { BeatHistoryFilter } from '@/api/types';

import { POLL } from './intervals';
import { keys } from './keys';

export const useBeats = () => useQuery({
  queryKey: keys.beat.list,
  queryFn: listBeats,
  refetchInterval: (q) => (q.state.data && (q.state.data.installing || q.state.data.items.some((x) => x.busy)) ? POLL.beat : false),
});

export const useBeatHistory = (f: BeatHistoryFilter) => useQuery({ queryKey: keys.beat.history(f), queryFn: () => beatHistory(f) });

export const useBeatTakes = (id: string) => useQuery({
  queryKey: keys.beat.takes(id),
  queryFn: () => beatTakes(id),
  enabled: !!id,
  // a take still scoring (page reopened) or the song still busy (its video / lyrics being fetched)
  refetchInterval: (q) => (q.state.data && (q.state.data.takes.some((t) => t.scoring) || q.state.data.item.busy) ? POLL.karaoke * 2 : false),
});

export const useBeatLyrics = (id: string) => useQuery({
  queryKey: keys.beat.lyrics(id),
  queryFn: () => beatLyrics(id),
  enabled: !!id,
  refetchInterval: (q) => (q.state.data?.making ? POLL.karaoke : false),
});

function useReloadBeat() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: keys.beat.all });
}

export function useBeatAct() {
  const reload = useReloadBeat();
  return useMutation({
    mutationFn: (a: { do: 'upload'; file: Blob; name: string } | { do: 'link'; link: string } | { do: 'library'; id: string; note: string }
      | { do: 'version'; id: string; model: string } | { do: 'delete'; id: string }) => {
      switch (a.do) {
        case 'upload': return uploadBeat(a.file, a.name);
        case 'link': return beatFromLink(a.link);
        case 'library': return beatToLibrary(a.id, a.note);
        case 'version': return chooseBeatVersion(a.id, a.model);
        default: return removeBeat(a.id);
      }
    },
    onSuccess: () => reload(),
  });
}

export function useTakeAct(id: string) {
  const reload = useReloadBeat();
  return useMutation({
    mutationFn: (a: { do: 'upload'; file: Blob; name: string; start: number; singer: string } | { do: 'singer'; n: number; singer: string }
      | { do: 'delete'; n: number } | { do: 'pitch'; pitch: boolean }) => {
      switch (a.do) {
        case 'upload': return uploadTake(id, a.file, a.name, a.start, a.singer);
        case 'singer': return setTakeSinger(id, a.n, a.singer);
        case 'delete': return removeTake(id, a.n);
        default: return setKaraokePitch(id, a.pitch);
      }
    },
    onSuccess: () => reload(),
  });
}

export function useSaveLyrics(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { lrc?: string; text?: string; offset_s?: number }) => saveLyrics(id, body),
    onSuccess: (_r, body) => { if (body.offset_s === undefined) void qc.invalidateQueries({ queryKey: keys.beat.lyrics(id) }); },
  });
}
