// Form fields shared by the screens. A select is a button that opens a list (one code path for web and phones).
import { Check, ChevronDown } from 'lucide-react-native';
import { useState, type ReactNode } from 'react';
import { Modal, Pressable, ScrollView, Text, TextInput, View, type TextInputProps } from 'react-native';

const INPUT = 'rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100';

export function Label({ text, hint, children }: { text: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <View className="gap-1.5">
      <Text className="text-sm font-medium text-slate-800 dark:text-slate-200">{text}</Text>
      {children}
      {hint ? (typeof hint === 'string' ? <Text className="text-xs text-slate-500">{hint}</Text> : hint) : null}
    </View>
  );
}

export function Input(props: TextInputProps & { className?: string }) {
  const { className = '', ...rest } = props;
  return <TextInput placeholderTextColor="#94a3b8" {...rest} className={`${INPUT} ${className}`} />;
}

export interface Option {
  value: string;
  label: string;
  /** a heading row above this option (optgroup) */
  group?: string;
  disabled?: boolean;
}

/** A select: shows the chosen label, opens the list in a sheet. */
export function Select({ value, options, onChange, label, placeholder = 'Chọn…', disabled, testID }: {
  value: string; options: Option[]; onChange: (v: string) => void; label?: string; placeholder?: string; disabled?: boolean; testID?: string;
}) {
  const [open, setOpen] = useState(false);
  const current = options.find((o) => o.value === value);
  return (
    <>
      <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: !!disabled }}
        disabled={disabled} onPress={() => setOpen(true)} testID={testID}
        className={`${INPUT} flex-row items-center justify-between gap-2 ${disabled ? 'opacity-50' : ''}`}>
        <Text numberOfLines={1} className="flex-1 text-sm text-slate-900 dark:text-slate-100">{current?.label ?? placeholder}</Text>
        <ChevronDown size={16} color="#94a3b8" />
      </Pressable>
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <Pressable accessibilityLabel="Đóng" onPress={() => setOpen(false)} className="flex-1 items-center justify-center bg-black/50 p-4">
          <View className="max-h-[80%] w-full max-w-md rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
            {label ? <Text className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-800 dark:border-slate-800 dark:text-slate-100">{label}</Text> : null}
            <ScrollView contentContainerClassName="py-1">
              {options.map((o, i) => (
                <View key={`${o.value}-${i}`}>
                  {o.group && o.group !== options[i - 1]?.group ? (
                    <Text className="px-4 pb-1 pt-3 text-xs font-semibold text-slate-400">{o.group}</Text>
                  ) : null}
                  <Pressable accessibilityRole="menuitem" accessibilityState={{ selected: o.value === value, disabled: !!o.disabled }}
                    disabled={o.disabled} onPress={() => { onChange(o.value); setOpen(false); }}
                    className={`flex-row items-center gap-2 px-4 py-2.5 hover:bg-slate-100 dark:hover:bg-slate-800 ${o.disabled ? 'opacity-40' : ''}`}>
                    <Text className="flex-1 text-sm text-slate-800 dark:text-slate-100">{o.label}</Text>
                    {o.value === value ? <Check size={16} color="#4f46e5" /> : null}
                  </Pressable>
                </View>
              ))}
            </ScrollView>
          </View>
        </Pressable>
      </Modal>
    </>
  );
}

export function Checkbox({ checked, onChange, children, testID }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode; testID?: string }) {
  return (
    <Pressable accessibilityRole="checkbox" accessibilityState={{ checked }} onPress={() => onChange(!checked)} testID={testID}
      className="flex-row items-start gap-2">
      <View className={`mt-0.5 h-4 w-4 items-center justify-center rounded border ${checked ? 'border-brand-600 bg-brand-600' : 'border-slate-400'}`}>
        {checked ? <Check size={12} color="#fff" /> : null}
      </View>
      <View className="min-w-0 flex-1">
        {typeof children === 'string' ? <Text className="text-sm text-slate-700 dark:text-slate-200">{children}</Text> : children}
      </View>
    </Pressable>
  );
}

export function Radio({ checked, onPress, title, hint }: { checked: boolean; onPress: () => void; title: string; hint?: string }) {
  return (
    <Pressable accessibilityRole="radio" accessibilityState={{ checked }} onPress={onPress} className="flex-row items-start gap-2">
      <View className={`mt-0.5 h-4 w-4 items-center justify-center rounded-full border ${checked ? 'border-brand-600' : 'border-slate-400'}`}>
        {checked ? <View className="h-2 w-2 rounded-full bg-brand-600" /> : null}
      </View>
      <View className="min-w-0 flex-1">
        <Text className="text-sm font-semibold text-slate-800 dark:text-slate-100">{title}</Text>
        {hint ? <Text className="text-xs text-slate-500">{hint}</Text> : null}
      </View>
    </Pressable>
  );
}
