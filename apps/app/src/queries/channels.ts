// Kênh: profile save / create / default, prompt preview, lessons, the channel's series + videos, publish accounts.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  channelLearnings, channelPreview, createChannel, publishAccounts, publishConnect, publishGuide, publishDisconnect, setDefaultChannel,
  updateChannel,
} from '@/api/channels';
import { listSeries } from '@/api/series';
import type { ChannelProfile, PublishAccounts } from '@/api/types';

import { keys } from './keys';

export const useChannelLearnings = (cid: string) =>
  useQuery({ queryKey: keys.channel.learnings(cid), queryFn: () => channelLearnings(cid), enabled: !!cid, staleTime: 60_000 });

/** fetched on demand ("Xem prompt"), dropped when the profile is saved */
export const useChannelPreview = (cid: string, on: boolean) =>
  useQuery({ queryKey: keys.channel.preview(cid), queryFn: () => channelPreview(cid), enabled: !!cid && on });

export const useSeriesList = (channel?: string) =>
  useQuery({ queryKey: keys.series.list(channel ?? ''), queryFn: () => listSeries(channel), select: (d) => d.items });

function useReloadChannels() {
  const qc = useQueryClient();
  return () => Promise.all([
    qc.invalidateQueries({ queryKey: keys.library.channels }),
    qc.invalidateQueries({ queryKey: keys.channel.all }),
  ]);
}

export function useCreateChannel() {
  const reload = useReloadChannels();
  return useMutation({ mutationFn: createChannel, onSuccess: reload });
}

export function useSaveChannel(cid: string) {
  const reload = useReloadChannels();
  return useMutation({ mutationFn: (p: ChannelProfile) => updateChannel(cid, p), onSuccess: reload });
}

export function useDefaultChannel() {
  const reload = useReloadChannels();
  return useMutation({ mutationFn: setDefaultChannel, onSuccess: reload });
}

/** poll(data, updatedAt): every 2 s while a login runs in another tab (accountsFlow.js waitFor) */
export const usePublishAccounts = (channel = '', poll?: (d: PublishAccounts | undefined, at: number) => number | false) =>
  useQuery({
    queryKey: keys.publish.accounts(channel), queryFn: () => publishAccounts(channel || undefined),
    refetchInterval: poll ? (query) => poll(query.state.data, query.state.dataUpdatedAt) : false,
  });

export const usePublishConnect = () => useMutation({
  mutationFn: (v: { platform: string; channel: string; page_id: string }) =>
    publishConnect(v.platform, { channel: v.channel || null, page_id: v.page_id || null }),
});

export function usePublishDisconnect(channel = '') {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (platform: string) => publishDisconnect(platform, channel || undefined),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.publish.accounts(channel) }),
  });
}

/** Hướng dẫn tạo app đăng bài: the doc + this machine's state ("↻ kiểm tra lại" = refetch) */
export const usePublishGuide = () => useQuery({ queryKey: keys.publish.guide, queryFn: publishGuide });
