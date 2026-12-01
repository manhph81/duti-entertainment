// A window with a title, a body and buttons (Modal.js of the old UI): forms of the library screens, editors of a step.
import { useState, type ReactNode } from 'react';
import { Modal, Pressable, ScrollView, Text, View } from 'react-native';

const WIDTH = { sm: 'max-w-md', md: 'max-w-xl', lg: 'max-w-3xl', xl: 'max-w-5xl' };

export function Dialog({ open, title, onClose, children, actions, size = 'md', testID }: {
  open: boolean;
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  /** buttons, right-aligned under the body */
  actions?: ReactNode;
  size?: keyof typeof WIDTH;
  testID?: string;
}) {
  // mounted only while open: on the web the Modal mounted last is on top (each one a <body> layer made at mount), so a
  // dialog opened from another one shows above it
  if (!open) return null;
  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose}>
      <View className="flex-1 items-center justify-center bg-black/50 p-3">
        <Pressable accessibilityLabel="Đóng" onPress={onClose} className="absolute inset-0" />
        <View testID={testID} className={`max-h-full w-full ${WIDTH[size]} rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900`}>
          <Text className="border-b border-slate-200 px-4 py-3 text-base font-semibold text-slate-900 dark:border-slate-800 dark:text-slate-100">{title}</Text>
          <ScrollView contentContainerClassName="gap-3 p-4" keyboardShouldPersistTaps="handled">{children}</ScrollView>
          {actions ? (
            <View className="flex-row flex-wrap justify-end gap-2 border-t border-slate-200 px-4 py-3 dark:border-slate-800">{actions}</View>
          ) : null}
        </View>
      </View>
    </Modal>
  );
}

/** "lệnh tương đương": the same command for people who prefer a terminal, folded (EquivalentCommand of TaskButton.js). */
export function Command({ cmd }: { cmd: string }) {
  const [open, setOpen] = useState(false);
  return (
    <View className="gap-1">
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => setOpen(!open)}>
        <Text className="text-[11px] text-slate-500">{open ? '▾' : '▸'} lệnh tương đương</Text>
      </Pressable>
      {open ? <Text selectable className="rounded bg-slate-100 px-2 py-1 font-mono text-[11px] text-slate-600 dark:bg-slate-950 dark:text-slate-400">{cmd}</Text> : null}
    </View>
  );
}
