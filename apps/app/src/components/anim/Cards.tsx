// The cards of a cartoon episode (ADR-0053 K2): each real picture with who made it and its licence, each line of big text.
// The person checks them at the scene plan and changes them before the video is built: another free picture from
// Wikimedia Commons (their own words, or the script's), a text card instead, or no card — PUT /api/anim/jobs/<id>/card,
// the steps after the scene plan "chưa làm" like a line edit.
import { ExternalLink, ImageOff, RefreshCw, Trash2, Type } from 'lucide-react-native';
import { useState } from 'react';
import { Image, Linking, Text, View } from 'react-native';

import { fileUrl } from '@/api/files';
import type { AnimCard, AnimCardEdit, AnimEpisode } from '@/api/types';
import { Button, Input, TextLink } from '@/components/ui';
import { cardEdit, cardSavedText } from '@/lib/anim';
import { useEditAnimCard } from '@/queries/anim';
import { toast } from '@/stores/feedback';

const key = (c: Pick<AnimCard, 'scene' | 'index'>) => `${c.scene}-${c.index}`;

function CardRow({ c, job, v, disabled, busy, onEdit }: {
  c: AnimCard; job: string; v: number; disabled: boolean; busy: boolean; onEdit: (e: AnimCardEdit) => void;
}) {
  const [typed, setTyped] = useState('');
  const photo = c.kind !== 'note';
  return (
    <View className="flex-row gap-3 border-b border-slate-100 py-2 dark:border-slate-800" testID={`card-${key(c)}`}>
      {photo && c.image ? (
        <Image source={{ uri: fileUrl(job, c.image, v) }} accessibilityLabel={c.caption || c.subject || 'ảnh minh hoạ'} resizeMode="cover"
          style={{ width: 96, height: 72, borderRadius: 6 }} className="bg-slate-100 dark:bg-slate-900" />
      ) : (
        <View className="h-[72px] w-24 items-center justify-center rounded-md bg-amber-500/10 px-1">
          <Text className="text-center text-xs font-bold text-amber-700 dark:text-amber-300" numberOfLines={3}>{c.text}</Text>
        </View>
      )}
      <View className="min-w-0 flex-1 gap-1">
        <Text className="text-xs text-slate-500">
          Cảnh {c.scene + 1} · thẻ {c.index + 1} · {photo ? `${c.video ? 'phim' : 'ảnh'}${c.subject ? ` “${c.subject}”` : ''}` : 'thẻ chữ'}
          {c.video ? ` · 🎞 ${c.video_s ? `${c.video_s.toFixed(1)} s, ` : ''}tắt tiếng` : ''}
          {c.by ? ' · người duyệt đã chọn' : ''}
        </Text>
        {photo ? (
          <View className="flex-row flex-wrap items-center gap-x-2">
            <Text className="text-xs text-slate-700 dark:text-slate-300">{c.credit || 'chưa ghi tác giả'}</Text>
            {c.source_url?.startsWith('https://') ? <TextLink small label="nguồn ↗" onPress={() => void Linking.openURL(c.source_url!)} /> : null}
          </View>
        ) : null}
        <Input value={typed} editable={!disabled} onChangeText={setTyped} maxLength={photo ? 120 : 80} className="py-1 text-xs"
          placeholder={photo ? (c.commons ? `từ khoá tìm ảnh khác (trống = “${c.query ?? ''}”)` : 'chữ cho thẻ chữ (trống = tên ảnh)') : 'chữ mới cho thẻ'}
          testID={`card-text-${key(c)}`} />
        <View className="flex-row flex-wrap gap-1.5">
          {photo && c.commons ? <Button small icon={RefreshCw} label={c.video ? 'Phim khác' : 'Ảnh khác'} disabled={disabled} busy={busy}
            testID={`card-other-${key(c)}`} onPress={() => onEdit(cardEdit(c, 'other', typed))}
            hint={`${c.video ? 'Đoạn phim (≤ 6 s, tắt tiếng)' : 'Ảnh'} giấy phép tự do khác trên Wikimedia Commons (không lấy lại cái đã đổi)`} /> : null}
          <Button small icon={Type} label={photo ? 'Thành thẻ chữ' : 'Sửa chữ'} disabled={disabled || (!photo && !typed.trim())} busy={busy}
            testID={`card-note-${key(c)}`} onPress={() => onEdit(cardEdit(c, 'note', photo && c.commons ? '' : typed))} />
          <Button small kind="danger" icon={Trash2} label="Bỏ thẻ" disabled={disabled} busy={busy} testID={`card-remove-${key(c)}`}
            onPress={() => onEdit(cardEdit(c, 'remove'))} />
        </View>
      </View>
    </View>
  );
}

export function CardsPanel({ ep, disabled }: { ep: AnimEpisode; disabled: boolean }) {
  const edit = useEditAnimCard(ep.job);
  const cards = ep.cards ?? [];
  const missing = ep.missing_pictures ?? [];
  if (!cards.length && !missing.length) return null;
  const onEdit = (e: AnimCardEdit) => edit.mutate(e, {
    onSuccess: (r) => { const m = cardSavedText(r); toast(m.text, { type: m.warn ? 'warn' : 'success', ms: 9000 }); },
    onError: (err) => toast(err.message, { type: 'error', ms: 9000 }),
  });
  return (
    <View className="gap-1" testID="anim-cards">
      <Text className="text-sm font-semibold text-slate-800 dark:text-slate-200">Thẻ minh hoạ ({cards.length})</Text>
      <Text className="text-[11px] text-slate-500">
        Xem từng thẻ trước khi dựng: đổi ảnh khác, đổi thành thẻ chữ hoặc bỏ. Các bước sau (dựng, render, caption) về “chưa làm”.
      </Text>
      {cards.map((c) => <CardRow key={key(c)} c={c} job={ep.job} v={ep.page_v} disabled={disabled} busy={edit.isPending} onEdit={onEdit} />)}
      {missing.map((m) => (
        <View key={`${m.section}-${m.subject}`} className="flex-row items-center gap-2 py-1">
          <ImageOff size={14} color="#94a3b8" />
          <Text className="flex-1 text-xs text-slate-500">{m.section} “{m.subject}”: không có ảnh — {m.reason}</Text>
        </View>
      ))}
      <View className="flex-row items-center gap-1">
        <ExternalLink size={12} color="#94a3b8" />
        <Text className="text-[11px] text-slate-500">Ảnh và phim chỉ lấy từ Wikimedia Commons, giấy phép CC0 / Public Domain / CC BY / CC BY-SA.</Text>
      </View>
    </View>
  );
}
