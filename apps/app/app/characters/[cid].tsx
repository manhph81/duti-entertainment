// One character (CharactersView detail): the 4 steps, what runs (polls every 5 s while a task runs), pictures & ref,
// dataset, LoRA (prepare → check → train → export), information (character.json + prompt.txt).
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Images, Library, Pencil, Sparkles } from 'lucide-react-native';
import { ScrollView, Text, View } from 'react-native';

import { CharacterSteps, DatasetGrid, PictureGallery, TaskChips, UploadPictures } from '@/components/characters/parts';
import { Box, DatasetForm, EditCharacterForm, LoraState, LoraTools, PreviewForm } from '@/components/characters/tools';
import { SkeletonCard, useSkeleton } from '@/components/skeleton';
import { EmptyState, ErrorCard } from '@/components/states';
import { Card, PageHeader, TextLink } from '@/components/ui';
import { useCharacters } from '@/queries/library';

export default function CharacterDetail() {
  const router = useRouter();
  const { cid = '' } = useLocalSearchParams<{ cid: string }>();
  const q = useCharacters();
  const skeleton = useSkeleton(q.isPending);
  const c = q.data?.find((x) => x.id === cid);
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      {q.data ? (c ? (
        <>
          <PageHeader title={`👤 ${c.name || c.id}`} subtitle={`library/characters/${c.id}${c.trigger ? ` · trigger ${c.trigger}` : ''}`}
            right={(
              <View className="flex-row items-center gap-3">
                <TextLink label="← Tất cả nhân vật" onPress={() => router.push('/characters' as never)} />
                <TextLink label="Tạo video với nhân vật →" onPress={() => router.push('/create' as never)} />
              </View>
            )} />
          <CharacterSteps c={c} />
          <TaskChips c={c} />
          <Card title="Ảnh mẫu & ảnh tham chiếu (ref)" icon={Images}>
            <PictureGallery c={c} />
            <View className="gap-4 xl:flex-row">
              <View className="xl:flex-1"><Box title="Tạo ảnh mẫu"><PreviewForm key={c.id} c={c} /></Box></View>
              <View className="xl:flex-1">
                <Box title="Tải ảnh có sẵn">
                  <UploadPictures c={c} to="folder" />
                  <Text className="text-[11px] text-amber-600 dark:text-amber-400">Chỉ ảnh do AI tạo hoặc ảnh của người đã đồng ý. PNG/JPG/WEBP ≤ 20 MB.</Text>
                </Box>
              </View>
            </View>
          </Card>
          <Card title={`Dataset · ${c.dataset ?? 0} ảnh`} icon={Library}>
            <DatasetGrid c={c} />
            <View className="gap-4 xl:flex-row">
              <View className="xl:flex-1"><Box title="Tạo dataset từ ảnh ref"><DatasetForm c={c} /></Box></View>
              <View className="xl:flex-1">
                <Box title="Thêm ảnh của nhân vật vào dataset">
                  <UploadPictures c={c} to="dataset" label="Tải vào dataset" />
                  <Text className="text-[11px] text-slate-500">Đa dạng có chủ đích: cận / nửa người / toàn thân, nhiều bối cảnh, ánh sáng, trang phục. Tốt nhất 15–25 ảnh cùng một gương mặt.</Text>
                </Box>
              </View>
            </View>
          </Card>
          <Card title="LoRA nhân vật (cùng gương mặt ở mọi cảnh)" icon={Sparkles}>
            <LoraState c={c} />
            <LoraTools key={c.id} c={c} />
          </Card>
          <Card title="Thông tin" icon={Pencil}><EditCharacterForm key={c.id} c={c} /></Card>
        </>
      ) : <EmptyState title={`Không có nhân vật ${cid}`} hint="Quay lại trang Nhân vật." />)
        : q.isError ? <ErrorCard error={q.error} onRetry={() => void q.refetch()} />
        : skeleton ? <View className="gap-5"><SkeletonCard /><SkeletonCard /></View> : null}
    </ScrollView>
  );
}
