// Kênh (library/channels/<id>/channel.json) and the publish accounts (studio's or a channel's own).
import { get, send } from './client';
import type { ChannelLearnings, ChannelProfile, ChannelSummary, PublishAccounts, PublishGuide } from './types';

const enc = encodeURIComponent;

export const createChannel = (body: { id: string; name: string }) => send<ChannelSummary>('post', '/channels', body);
export const updateChannel = (cid: string, profile: ChannelProfile) => send<ChannelSummary>('put', `/channels/${enc(cid)}`, { profile });
export const setDefaultChannel = (cid: string) => send<{ default: string | null }>('put', `/channels/${enc(cid)}/default`);
/** what each creative step's prompt receives from this channel: {stage: text} */
export const channelPreview = (cid: string) => get<Record<string, string>>(`/channels/${enc(cid)}/preview`);
export const channelLearnings = (cid: string) => get<ChannelLearnings>(`/channels/${enc(cid)}/learnings`);

export const publishAccounts = (channel?: string) => get<PublishAccounts>('/publish/accounts', { channel });
/** Hướng dẫn tạo app đăng bài: the doc + this machine's state */
export const publishGuide = () => get<PublishGuide>('/publish/guide');
/** → the platform's login URL (opened in a new tab; the gateway receives the redirect) */
export const publishConnect = (platform: string, body: { channel: string | null; page_id: string | null }) =>
  send<{ url: string }>('post', `/publish/connect/${enc(platform)}`, body);
export const publishDisconnect = (platform: string, channel?: string) =>
  send<{ ok: boolean; revoked: boolean }>('post', `/publish/disconnect/${enc(platform)}${channel ? `?channel=${enc(channel)}` : ''}`);
