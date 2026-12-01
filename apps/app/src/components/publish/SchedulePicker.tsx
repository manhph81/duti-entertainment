// Hẹn giờ đăng (SchedulePicker.js): "Đăng ngay" / "Hẹn giờ" + a time typed ("26/11 19:00", "mai 8h", "tối nay 9h" — Enter
// or leave the box) or one click on a preset. at = local "YYYY-MM-DDTHH:mm" | ''. Used by the series auto-publish form
// and the publish dialog.
import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import { Input, Radio } from '@/components/ui';
import { fmtInput, fmtWhen, MIN_LEAD_MIN, parseWhen, presets, relative, tooSoon } from '@/lib/schedule';
import { toast } from '@/stores/feedback';

export function SchedulePicker({ at, onChange, scheduling = true, onScheduling, notes = [], testID = 'when' }: {
  at: string;
  onChange: (at: string) => void;
  /** the "Hẹn giờ" radio is on; without onScheduling there are no radios (always a time) */
  scheduling?: boolean;
  onScheduling?: (on: boolean) => void;
  notes?: string[];
  testID?: string;
}) {
  // what is typed, until it is read (Enter / blur); tied to the value it was typed over
  const [typed, setTyped] = useState<{ over: string; text: string } | null>(null);
  const text = typed && typed.over === at ? typed.text : fmtInput(at);
  const read = () => {
    if (!typed || typed.over !== at) return;
    setTyped(null);
    if (!typed.text.trim()) return;
    const v = parseWhen(typed.text);
    if (v) onChange(v);
    else toast('Không hiểu giờ này — gõ vd: 26/11 19:00 · 19h · mai 8h · tối nay 9h.', { type: 'warn', ms: 6000 });
  };
  const soon = at ? tooSoon(at) : false;
  return (
    <View testID={testID} className="gap-2 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
      {onScheduling ? (
        <View className="flex-row flex-wrap gap-4">
          <Radio checked={!scheduling} onPress={() => onScheduling(false)} title="Đăng ngay" />
          <Radio checked={scheduling} onPress={() => onScheduling(true)} title="Hẹn giờ đăng" />
        </View>
      ) : null}
      {scheduling ? (
        <>
          <Input value={text} onChangeText={(t) => setTyped({ over: at, text: t })} onBlur={read} onSubmitEditing={read}
            placeholder="26/11/2026 19:00 · mai 8h · tối nay 9h" accessibilityLabel="Nhập ngày giờ" className="md:w-72" testID={`${testID}-text`} />
          <View className="flex-row flex-wrap gap-1.5">
            {presets().map((p) => (
              <Pressable key={p.label} onPress={() => { setTyped(null); onChange(p.value); }} testID={`${testID}-preset`}
                className={`rounded-full border px-2 py-1 ${p.value === at ? 'border-brand-500 bg-brand-500/10' : 'border-slate-200 dark:border-slate-800'}`}>
                <Text className={`text-xs ${p.value === at ? 'text-brand-600 dark:text-brand-300' : 'text-slate-600 dark:text-slate-300'}`}>{p.label}</Text>
              </Pressable>
            ))}
          </View>
          {at ? (
            <Text testID={`${testID}-at`} className={`text-sm ${soon ? 'text-red-600 dark:text-red-400' : 'text-slate-700 dark:text-slate-300'}`}>
              ⏰ <Text className="font-semibold">{fmtWhen(at)}</Text> · {relative(at)}{soon ? ` — phải sau bây giờ ít nhất ${MIN_LEAD_MIN} phút` : ''}
            </Text>
          ) : <Text className="text-xs text-slate-500">Chưa chọn giờ — gõ (Enter) hoặc bấm một mốc ở trên.</Text>}
          <Text className="text-[11px] text-slate-500">
            Giờ Việt Nam (theo giờ máy này). YouTube · Facebook giữ lịch hộ (máy tắt vẫn đăng); TikTok không có hẹn giờ qua API:
            studio tự đăng đúng giờ, máy + ./run.sh phải đang bật (trễ quá 1 giờ thì không đăng).
          </Text>
          {notes.map((n) => <Text key={n} className="text-[11px] text-amber-600 dark:text-amber-400">⚠ {n}</Text>)}
        </>
      ) : null}
    </View>
  );
}
