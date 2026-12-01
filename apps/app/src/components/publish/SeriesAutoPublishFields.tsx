// Ô "Tự đăng các tập" của form Tạo series / Tạo series hoạt hình (ADR-0036 §3): the PB8 settings of the series' Lịch đăng
// (docs/PUBLISH-PLAN.md §7) chosen up front; the app turns it on (PUT /api/series/{sid}/publish) right after the series is made.
import { Text, View } from 'react-native';

import { Checkbox, Input, Label, Select } from '@/components/ui';
import { AUTO_PLATFORMS, togglePlatform, type SeriesAutoDraft } from '@/lib/publishAuto';

import { SchedulePicker } from './SchedulePicker';

export function SeriesAutoPublishFields({ value, onChange }: { value: SeriesAutoDraft; onChange: (v: SeriesAutoDraft) => void }) {
  const set = (p: Partial<SeriesAutoDraft>) => onChange({ ...value, ...p });
  return (
    <View className="gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3" testID="series-auto-publish">
      <Checkbox checked={value.on} onChange={(on) => set({ on })} testID="series-auto-on">
        <Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">📤 Tự đăng các tập lên kênh</Text>
      </Checkbox>
      <Text className="ml-7 text-xs text-slate-500">
        Như “Lịch đăng” ở trang series: tập xong lên lịch cách nhau vài giờ, YouTube có danh sách phát cho cả series. Đổi / tắt sau ở trang series.
      </Text>
      {value.on ? (
        <View className="ml-7 gap-3">
          <View className="flex-row flex-wrap gap-4">
            {AUTO_PLATFORMS.map((p) => (
              <Checkbox key={p.id} checked={value.platforms.includes(p.id)} onChange={() => set({ platforms: togglePlatform(value.platforms, p.id) })}
                testID={`series-auto-${p.id}`}>
                {p.label}
              </Checkbox>
            ))}
          </View>
          <View className="gap-3 md:flex-row md:items-end">
            <View className="md:w-32">
              <Label text="Cách nhau (giờ)">
                <Input value={value.interval_h} onChangeText={(interval_h) => set({ interval_h })} keyboardType="decimal-pad" testID="series-auto-interval" />
              </Label>
            </View>
            <View className="md:w-72">
              <Label text="Bắt đầu lên lịch">
                <Select value={value.when} onChange={(x) => set({ when: x === 'rolling' ? 'rolling' : 'all_done' })}
                  options={[{ value: 'all_done', label: 'Khi cả series xong' }, { value: 'rolling', label: 'Xong tập nào lên lịch tập đó' }]} />
              </Label>
            </View>
          </View>
          <Checkbox checked={value.playlist} onChange={(playlist) => set({ playlist })}>YouTube: 1 danh sách phát cho cả series</Checkbox>
          <Text className="text-xs text-slate-500">Giờ đăng tập 1 — trống = lúc bắt đầu lên lịch + 30 phút (tròn giờ).</Text>
          <SchedulePicker at={value.start} onChange={(start) => set({ start })} testID="series-auto-start" />
          <View className="rounded-lg border border-amber-500/40 bg-amber-500/5 p-2">
            <Checkbox checked={value.confirmed} onChange={(confirmed) => set({ confirmed })} testID="series-auto-confirm">
              <Text className="text-xs text-slate-700 dark:text-slate-300">
                Tôi cho phép studio <Text className="font-semibold">tự đăng mọi tập của series này</Text> theo lịch, công khai đúng giờ. Tôi đã đọc
                checklist trước khi đăng (nhãn AI, nguồn nhạc, nguồn nghiên cứu) — tập nào chưa đạt kiểm tra thì studio dừng lại, không đăng.
              </Text>
            </Checkbox>
          </View>
        </View>
      ) : null}
    </View>
  );
}
