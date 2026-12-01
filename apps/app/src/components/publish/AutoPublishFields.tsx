// Ô "Tự đăng" của form Tạo video / Tạo hoạt hình (ADR-0036): which platforms, YouTube privacy, now or at a time. Posted
// only after the person presses "Duyệt & đăng" on the finished video (job page).
import { Text, View } from 'react-native';

import { Checkbox, Select } from '@/components/ui';
import { AUTO_PLATFORMS, togglePlatform, YT_PRIVACY, type AutoPublishDraft } from '@/lib/publishAuto';
import { usePublishAccounts } from '@/queries/channels';

import { SchedulePicker } from './SchedulePicker';

export function AutoPublishFields({ value, onChange, channel = '' }: {
  value: AutoPublishDraft; onChange: (v: AutoPublishDraft) => void; channel?: string;
}) {
  const accounts = usePublishAccounts(channel);
  const set = (p: Partial<AutoPublishDraft>) => onChange({ ...value, ...p });
  return (
    <View className="gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3" testID="auto-publish">
      <Checkbox checked={value.on} onChange={(on) => set({ on })} testID="auto-publish-on">
        <Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">📤 Tự đăng lên kênh khi xong</Text>
      </Checkbox>
      <Text className="ml-7 text-xs text-slate-500">
        Video xong → báo LINE; bạn xem rồi bấm “Duyệt & đăng” ở trang video là studio đăng ngay, không mở hộp Đăng bài. Caption: lựa chọn số 1 của bước Caption.
      </Text>
      {value.on ? (
        <View className="ml-7 gap-3">
          <View className="gap-1">
            {AUTO_PLATFORMS.map((p) => {
              const acc = accounts.data?.platforms?.[p.id];
              return (
                <Checkbox key={p.id} checked={value.platforms.includes(p.id)} onChange={() => set({ platforms: togglePlatform(value.platforms, p.id) })}
                  testID={`auto-publish-${p.id}`}>
                  {`${p.label}${acc && !acc.connected ? ' — chưa kết nối (Hướng dẫn đăng bài)' : ''}`}
                </Checkbox>
              );
            })}
          </View>
          {value.platforms.includes('youtube') ? (
            <Select value={value.youtube} options={YT_PRIVACY} onChange={(youtube) => set({ youtube })} label="Quyền xem YouTube" testID="auto-publish-yt" />
          ) : null}
          <SchedulePicker at={value.at} scheduling={value.scheduling} onChange={(at) => set({ at, scheduling: true })}
            onScheduling={(s) => set(s ? { scheduling: true } : { scheduling: false, at: '' })} testID="auto-publish-when" />
        </View>
      ) : null}
    </View>
  );
}
