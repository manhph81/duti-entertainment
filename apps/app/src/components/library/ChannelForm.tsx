// Hồ sơ kênh (ChannelProfileForm of ChannelForm.js) + what a channel pre-fills on Tạo video / Series (defaults, P1).
import { Save } from 'lucide-react-native';
import { useState, type ReactNode } from 'react';
import { Text, View } from 'react-native';

import type { ChannelSummary } from '@/api/types';
import { Button, Checkbox, Input, Label, Select } from '@/components/ui';
import { checkChannel, formOf, profileOf, type ChannelForm as Values } from '@/lib/channel';
import { voicesOf } from '@/lib/createForm';
import { useSaveChannel } from '@/queries/channels';
import { useCharacters, useMusic, useVoices } from '@/queries/library';
import { toast } from '@/stores/feedback';

function Area({ value, onChange, rows = 2, max, testID, placeholder }: {
  value: string; onChange: (v: string) => void; rows?: number; max?: number; testID?: string; placeholder?: string;
}) {
  return <Input value={value} onChangeText={onChange} multiline numberOfLines={rows} maxLength={max} testID={testID} placeholder={placeholder}
    style={{ minHeight: rows * 22 + 16 }} textAlignVertical="top" />;
}

const Row = ({ children }: { children: ReactNode }) => <View className="gap-3 md:flex-row">{children}</View>;
const Col = ({ children, grow = 1 }: { children: ReactNode; grow?: number }) => <View className="min-w-0 md:flex-1" style={{ flexGrow: grow }}>{children}</View>;

export function ChannelProfileForm({ c, onSaved }: { c: ChannelSummary; onSaved?: () => void }) {
  const [f, setF] = useState<Values>(() => formOf(c));
  const save = useSaveChannel(c.id);
  const voices = useVoices();
  const characters = useCharacters();
  const music = useMusic();
  const set = <K extends keyof Values>(k: K) => (v: Values[K]) => setF((cur) => ({ ...cur, [k]: v }));

  const voiceList = voicesOf(voices.data);
  const voiceOpts = [
    { value: '', label: 'Theo nhân vật / config' },
    ...(f.tts_voice && !voiceList.some((v) => v.id === f.tts_voice) ? [{ value: f.tts_voice, label: f.tts_voice }] : []),
    ...voiceList.map((v) => ({ value: v.id, label: v.label, group: v.group })),
  ];
  const musicOpts = [
    { value: '', label: 'Theo config / hỏi ở bước nhạc' }, { value: 'ai', label: 'AI tạo (ACE-Step)' },
    { value: 'library', label: 'Thư viện — mỗi video tự chọn bài' },
    ...(music.data ?? []).map((t) => ({ value: `track:${t.name}`, label: `Thư viện: ${t.name}` })),
  ];
  const submit = () => {
    const bad = checkChannel(f);
    if (bad) { toast(bad, { type: 'warn' }); return; }
    save.mutate(profileOf(f), {
      onSuccess: () => { toast('Đã lưu hồ sơ kênh — áp dụng từ bước tiếp theo của mọi video thuộc kênh.', { type: 'success' }); onSaved?.(); },
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  return (
    <View testID="channel-form" className="gap-4">
      <Row>
        <Col><Label text="Tên kênh"><Input value={f.name} onChangeText={set('name')} maxLength={80} testID="ch-name" /></Label></Col>
        <Col><Label text="Handle"><Input value={f.handle} onChangeText={set('handle')} maxLength={60} placeholder="@tenkenh" /></Label></Col>
      </Row>
      <Label text="Khán giả — nói với đúng MỘT người" hint="Cụ thể: tuổi, hoàn cảnh, muốn gì. Không viết “mọi người” hay “creator”.">
        <Area value={f.audience} onChange={set('audience')} max={600} testID="ch-audience" />
      </Label>
      <Label text="Giọng điệu"><Area value={f.tone} onChange={set('tone')} max={400} testID="ch-tone" /></Label>
      <View className="gap-3 lg:flex-row">
        <Col><Label text="Cụm quen của kênh (mỗi dòng 1 cụm)" hint="Dùng tự nhiên, không nhồi."><Area rows={4} value={f.words_use} onChange={set('words_use')} /></Label></Col>
        <Col><Label text="Từ KHÔNG BAO GIỜ dùng (mỗi dòng 1 từ)" hint="QA kịch bản / caption cảnh báo từng chữ."><Area rows={4} value={f.words_never} onChange={set('words_never')} testID="ch-never" /></Label></Col>
        <Col><Label text="Không bao giờ khẳng định / hứa (mỗi dòng 1 ý)"><Area rows={4} value={f.never_claim} onChange={set('never_claim')} /></Label></Col>
      </View>
      <Label text="Kiểu kêu gọi (CTA)"><Input value={f.cta} onChangeText={set('cta')} maxLength={200} /></Label>
      <View className="gap-3 lg:flex-row">
        <Col grow={2}><Label text="Look ảnh AI (tiếng Anh, gắn vào mọi ảnh)" hint="Thành style_bible.look của bước Cảnh. Series: tập 2 trở đi giữ style tập 1."><Area rows={3} max={400} value={f.look} onChange={set('look')} /></Label></Col>
        <Col><Label text="Bảng màu" hint="Kèm mã màu, vd teal #0E3B43, amber #F2A541."><Area rows={3} max={200} value={f.palette} onChange={set('palette')} /></Label></Col>
      </View>
      <Row>
        <Col><Label text="Giọng đọc của kênh" hint="Thứ tự: giọng riêng job > nhân vật > kênh > config.">
          <Select value={f.tts_voice} options={voiceOpts} onChange={set('tts_voice')} label="Giọng đọc của kênh" />
        </Label></Col>
        <Col><Label text="Hashtag kênh (tối đa 3, cách nhau bằng dấu cách)" hint="Chữ thường không dấu. Caption bắt buộc có trên mọi dòng Hashtags.">
          <Input value={f.hashtags} onChangeText={set('hashtags')} placeholder="vd #ngungonmoingay" autoCapitalize="none" testID="ch-tags" />
        </Label></Col>
      </Row>
      <Label text="Ghi chú cho Góc video / Kịch bản"><Area value={f.notes} onChange={set('notes')} max={1500} /></Label>
      <View className="gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
        <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">Điền sẵn khi tạo video / series của kênh</Text>
        <View className="gap-3 md:flex-row">
          <Col grow={2}><Label text="Đối tượng người xem (ngắn, ghi vào brief)"><Input value={f.d_audience} onChangeText={set('d_audience')} maxLength={200} placeholder="vd Bố mẹ có con 3–6 tuổi" /></Label></Col>
          <Col><Label text="Độ dài (giây)"><Input value={f.d_duration_s} onChangeText={set('d_duration_s')} keyboardType="number-pad" placeholder="60" testID="ch-duration" /></Label></Col>
        </View>
        <Row>
          <Col><Label text="Nhân vật cố định">
            <Select value={f.d_character} onChange={set('d_character')} label="Nhân vật cố định"
              options={[{ value: '', label: '— Không —' }, ...(characters.data ?? []).map((x) => ({ value: x.id, label: x.name || x.id }))]} />
          </Label></Col>
          <Col><Label text="Nhạc nền"><Select value={f.d_music} options={musicOpts} onChange={set('d_music')} label="Nhạc nền" /></Label></Col>
        </Row>
        <Checkbox checked={f.d_auto_approve} onChange={set('d_auto_approve')}>
          <Text className="text-sm text-slate-800 dark:text-slate-200">🤖 Tự duyệt (ra video luôn, không dừng chờ duyệt)</Text>
        </Checkbox>
        <Text className="text-[11px] text-slate-500">Giọng đọc lấy từ ô “Giọng đọc của kênh” ở trên. Ô nào để trống thì form tạo dùng mặc định như cũ; người tạo vẫn sửa được từng ô.</Text>
      </View>
      <View className="gap-1 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
        <Checkbox checked={f.made_for_kids} onChange={set('made_for_kids')} testID="ch-kids">
          <Text className="text-sm text-slate-800 dark:text-slate-200">🧒 Dành cho trẻ em</Text>
        </Checkbox>
        <Text className="text-[11px] text-slate-500">
          Bật khi kênh làm video cho trẻ em (luật COPPA, chính sách YouTube — khai sai kênh có thể bị phạt). Video đăng YouTube được khai
          “Dành cho trẻ em”: YouTube tắt bình luận và quảng cáo cá nhân hoá; caption không kêu gọi bình luận.
        </Text>
        {f.made_for_kids && /bình luận|comment/i.test(f.cta) ? (
          <Text testID="ch-kids-cta" className="text-xs text-amber-600">Kiểu kêu gọi (CTA) đang nhắc bình luận — sửa thành lời mời theo dõi / xem tiếp.</Text>
        ) : null}
      </View>
      <Button kind="primary" icon={Save} busy={save.isPending} onPress={submit} testID="ch-save"
        label={c.draft ? 'Lưu & áp dụng cho các job' : 'Lưu hồ sơ kênh'} />
    </View>
  );
}
