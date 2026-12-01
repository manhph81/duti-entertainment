// Draws the toasts (top right on web, top on a phone) and the confirm dialog of stores/feedback.ts.
import { X } from 'lucide-react-native';
import { useEffect } from 'react';
import { Modal, Pressable, Text, View } from 'react-native';

import { useFeedback, type Toast } from '@/stores/feedback';

import { TopLayer } from './TopLayer';

const TONE: Record<Toast['type'], string> = {
  success: 'border-emerald-500/40 bg-emerald-50 dark:bg-emerald-950',
  error: 'border-red-500/40 bg-red-50 dark:bg-red-950',
  warn: 'border-amber-500/40 bg-amber-50 dark:bg-amber-950',
  info: 'border-slate-300 bg-white dark:border-slate-700 dark:bg-slate-900',
};

function ToastItem({ t }: { t: Toast }) {
  const dismiss = useFeedback((s) => s.dismiss);
  useEffect(() => {
    if (!t.ms) return;
    const timer = setTimeout(() => dismiss(t.id), t.ms);
    return () => clearTimeout(timer);
  }, [t.id, t.ms, dismiss]);
  return (
    <View accessibilityRole="alert" testID={`toast-${t.type}`}
      className={`flex-row items-start gap-2 rounded-lg border px-3 py-2 shadow-lg ${TONE[t.type]}`}>
      <Text className="flex-1 text-sm text-slate-800 dark:text-slate-100">{t.text}</Text>
      <Pressable accessibilityRole="button" accessibilityLabel="Đóng thông báo" onPress={() => dismiss(t.id)} hitSlop={8}>
        <X size={16} color="#94a3b8" />
      </Pressable>
    </View>
  );
}

export function FeedbackHost() {
  const toasts = useFeedback((s) => s.toasts);
  const dialog = useFeedback((s) => s.dialog);
  const answer = useFeedback((s) => s.answer);
  // On the web every Modal is a layer of <body> (z-index 9999), put there when the Modal MOUNTS; the last one mounted is on
  // top. Đăng bài #0054 (2026-12-09): "Đăng ngay" asked its confirm BEHIND the open Đăng bài dialog (this Modal was
  // mounted with the app) and its toasts were under it too — the click seemed to do nothing. So: the confirm is mounted
  // when asked (above any dialog), the toasts live in a layer above every Modal (TopLayer).
  return (
    <>
      {toasts.length ? (
        <TopLayer>
          <View pointerEvents="box-none" className="absolute right-0 top-0 z-50 w-full gap-2 p-3 md:w-96">
            {toasts.map((t) => <ToastItem key={t.id} t={t} />)}
          </View>
        </TopLayer>
      ) : null}
      {dialog ? <Modal visible transparent animationType="fade" onRequestClose={() => answer(false)}>
        <View className="flex-1 items-center justify-center bg-black/50 p-4">
          <View accessibilityRole="alert" className="w-full max-w-md gap-3 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <Text className="text-base font-semibold text-slate-900 dark:text-slate-100">{dialog?.title}</Text>
            {dialog?.text ? <Text className="text-sm text-slate-600 dark:text-slate-300">{dialog.text}</Text> : null}
            <View className="flex-row justify-end gap-2 pt-2">
              <Pressable accessibilityRole="button" onPress={() => answer(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700">
                <Text className="text-sm text-slate-700 dark:text-slate-200">Không</Text>
              </Pressable>
              <Pressable accessibilityRole="button" onPress={() => answer(true)}
                className={`rounded-lg px-3 py-1.5 ${dialog?.danger ? 'bg-red-600' : 'bg-brand-600'}`}>
                <Text className="text-sm font-medium text-white">{dialog?.confirmLabel ?? 'Đồng ý'}</Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal> : null}
    </>
  );
}
