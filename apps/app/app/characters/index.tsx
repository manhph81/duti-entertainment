// Nhân vật (CharactersView, list): one card per character (cover, 4 LoRA steps, what runs) + "Thêm nhân vật".
import { useRouter } from 'expo-router';
import { UserPlus } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import type { CharacterSummary as Character } from '@/api/types';
import { CharacterSteps, Cover, TaskChips } from '@/components/characters/parts';
import { SkeletonCard, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Button, Dialog, Input, Label, PageHeader, TextLink } from '@/components/ui';
import { checkNewCharacter, coverOf, DESC_HINT, type NewCharacterValues } from '@/lib/character';
import { useCreateCharacter } from '@/queries/characters';
import { useCharacters } from '@/queries/library';
import { toast } from '@/stores/feedback';

function CharacterCard({ c, onPress }: { c: Character; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="link" onPress={onPress} testID={`character-${c.id}`}
      className="flex-row gap-3 rounded-xl border border-slate-200 bg-white p-3 hover:border-brand-500/60 dark:border-slate-800 dark:bg-slate-900">
      <Cover c={c} cover={coverOf(c)} />
      <View className="min-w-0 flex-1 gap-2">
        <View>
          <Text className="font-semibold text-slate-900 dark:text-slate-100">👤 {c.name || c.id}</Text>
          <Text numberOfLines={1} className="font-mono text-[11px] text-slate-400">library/characters/{c.id}{c.trigger ? ` · ${c.trigger}` : ''}</Text>
        </View>
        <Text numberOfLines={2} className="text-xs text-slate-500">{c.description}</Text>
        <CharacterSteps c={c} />
        <TaskChips c={c} />
      </View>
    </Pressable>
  );
}

const EMPTY: NewCharacterValues = { id: '', name: '', description: '', identity: '', seed: '4' };

function NewCharacter({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const [v, setV] = useState(EMPTY);
  const create = useCreateCharacter();
  const set = (k: keyof NewCharacterValues) => (x: string) => setV((cur) => ({ ...cur, [k]: x }));
  const submit = () => {
    const bad = checkNewCharacter(v);
    if (bad) { toast(bad, { type: 'warn' }); return; }
    create.mutate({ id: v.id, name: v.name.trim(), description: v.description, identity: v.identity, seed: Number(v.seed || 4) }, {
      onSuccess: (c) => {
        onClose();
        setV(EMPTY);
        toast(`Đã tạo ${c.name}. Bước tiếp: Tạo ảnh mẫu → Đặt làm ref.`, { type: 'success', ms: 6000 });
        router.push(`/characters/${c.id}` as never);
      },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  return (
    <Dialog open={open} onClose={onClose} title="Thêm nhân vật" size="lg" testID="new-character"
      actions={<><Button label="Huỷ" onPress={onClose} /><Button kind="primary" label="Tạo" busy={create.isPending} onPress={submit} testID="new-character-go" /></>}>
      <View className="gap-3 sm:flex-row">
        <View className="sm:flex-1"><Label text="Mã thư mục (a-z, 0-9, -)"><Input value={v.id} onChangeText={(x) => set('id')(x.trim())} placeholder="vd: mai-toc-ngan" autoCapitalize="none" maxLength={40} testID="new-character-id" /></Label></View>
        <View className="sm:flex-1"><Label text="Tên"><Input value={v.name} onChangeText={set('name')} maxLength={40} placeholder="vd: Mai" testID="new-character-name" /></Label></View>
      </View>
      <Label text="Mô tả" hint={DESC_HINT}>
        <Input value={v.description} onChangeText={set('description')} multiline numberOfLines={4} maxLength={3000} style={{ minHeight: 104 }} textAlignVertical="top"
          placeholder="Mai, a 22-year-old Vietnamese woman with short black hair, …" testID="new-character-desc" />
      </Label>
      <Label text="Nhận dạng ngắn (tuỳ chọn)" hint="Chỉ gương mặt/tóc — dùng khi tạo dataset để giữ đúng mặt. Trống = lấy phần đầu của mô tả.">
        <Input value={v.identity} onChangeText={set('identity')} multiline numberOfLines={2} maxLength={1000} style={{ minHeight: 60 }} textAlignVertical="top"
          placeholder="a 22-year-old Vietnamese woman with a soft oval face, short black bob…" />
      </Label>
      <View className="w-32"><Label text="Seed"><Input value={v.seed} onChangeText={set('seed')} keyboardType="number-pad" /></Label></View>
      <Text className="text-[11px] text-amber-600 dark:text-amber-400">Nhân vật là người do AI tạo. Ảnh tham chiếu chỉ dùng ảnh AI hoặc ảnh của người đã đồng ý.</Text>
    </Dialog>
  );
}

export default function Characters() {
  const router = useRouter();
  const q = useCharacters();
  const skeleton = useSkeleton(q.isPending);
  const [adding, setAdding] = useState(false);
  const list = q.data ?? [];
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6">
      <PageHeader title="Nhân vật" subtitle="Nhân vật cố định xuất hiện trong mọi cảnh có người. Chi tiết: docs/COMMANDS.md mục 9."
        right={<Button kind="primary" icon={UserPlus} label="Thêm nhân vật" onPress={() => setAdding(true)} testID="add-character" />} />
      {/* cartoon characters (Truffle, Cloud…) are puppets with their own voice — not here (job 0008, 2026-12-07) */}
      <View className="flex-row flex-wrap items-center gap-1 rounded-lg border border-sky-500/30 bg-sky-500/5 px-3 py-2" testID="puppet-voice-note">
        <Text className="text-xs text-slate-600 dark:text-slate-300">
          Trang này là nhân vật ảnh AI cho video thường. Nhân vật hoạt hình 2D (Truffle, Cloud…) và giọng đọc của họ chỉnh ở
        </Text>
        <TextLink small label="Làm hoạt hình 2D → Nhân vật" onPress={() => router.push('/anim?tab=nhan-vat' as never)} testID="open-puppets" />
      </View>
      {q.data ? (list.length ? (
        <View className="flex-row flex-wrap gap-4">
          {list.map((c) => (
            <View key={c.id} className="w-full lg:w-[48%] 2xl:w-[31%]">
              <CharacterCard c={c} onPress={() => router.push(`/characters/${c.id}` as never)} />
            </View>
          ))}
        </View>
      ) : <EmptyState title="Chưa có nhân vật" hint="Bấm “Thêm nhân vật” để tạo nhân vật đầu tiên." />)
        : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <View className="gap-4 lg:flex-row"><SkeletonCard /><SkeletonCard /></View> : null}
      <NewCharacter open={adding} onClose={() => setAdding(false)} />
    </ScrollView>
  );
}
