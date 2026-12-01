// The live log of one background task (TaskLog.js): state, auto-scrolling output, Huỷ. Opened from anywhere with
// useTaskLogWindow().show(id) / useRunTask(); closing the window does not stop the task.
import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useEffect, useRef, type ComponentRef } from 'react';
import { Modal, ScrollView, Text, View } from 'react-native';

import type { TaskParams } from '@/api/events';
import type { CapabilitiesResponse } from '@/api/types';
import { Button, TaskBadge, TextLink } from '@/components/ui';
import { useCancelTask, useStartTask, useTaskLog } from '@/queries/events';
import { keys } from '@/queries/keys';
import { offReason, taskCapability } from '@/queries/system';
import { confirm, toast, useTaskLogWindow } from '@/stores/feedback';

const ANSI = /\x1b\[[0-9;?]*[A-Za-z]/g;

/** Terminal output → readable text: drop colour codes, keep only the last frame of "\r" progress bars. */
export function cleanLog(text: string): string {
  return text.replace(ANSI, '').split('\n').map((line) => line.split('\r').filter(Boolean).pop() ?? '').join('\n');
}

const OUTCOME: Record<string, [string, string]> = {
  done: ['border-emerald-500/40 bg-emerald-500/10', '✔ Đã xong — không còn gì chạy, đóng cửa sổ thoải mái.'],
  failed: ['border-red-500/40 bg-red-500/10', '✘ Lỗi — xem dòng cuối của log bên dưới.'],
  cancelled: ['border-slate-500/40 bg-slate-500/10', '■ Đã huỷ — tiến trình đã dừng.'],
  interrupted: ['border-amber-500/40 bg-amber-500/10', '■ Bị ngắt (gateway tắt / khởi động lại) — bấm lại nút để chạy lại.'],
};

export function TaskLogHost() {
  const open = useTaskLogWindow((s) => s.open);
  const close = useTaskLogWindow((s) => s.close);
  const log = useTaskLog(open);
  const cancel = useCancelTask();
  const qc = useQueryClient();
  const router = useRouter();
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const t = log.data?.task;
  const over = !!log.data?.over;

  // when it ends: the job pages and lists reload (new pictures, contact sheet, video) + one message
  const told = useRef<number | null>(null);
  useEffect(() => {
    if (!t || !over || told.current === t.id) return;
    told.current = t.id;
    if (t.state === 'done') toast(`✔ ${t.title} — xong`, { type: 'success' });
    else if (t.state === 'failed') toast(`✘ ${t.title} — lỗi (exit ${t.rc}), xem log`, { type: 'error' });
    void qc.invalidateQueries({ queryKey: keys.jobs.all });
    void qc.invalidateQueries({ queryKey: keys.tasks.all });
    void qc.invalidateQueries({ queryKey: keys.library.all });          // new voice list / tries, cut music, pictures…
    void qc.invalidateQueries({ queryKey: keys.game.voice });             // game_voice made the AI voice
    void qc.invalidateQueries({ queryKey: keys.beat.all });               // beat fetched / separated / scored, lyrics made
    void qc.invalidateQueries({ queryKey: keys.anim.all });               // puppet drawn, voice tried, voices read, rendered
  }, [t, over, qc]);

  const outcome = t && over ? OUTCOME[t.state] : undefined;
  // mounted only while open: on the web a Modal's layer goes into <body> when it MOUNTS, and the one mounted last is on
  // top — mounted with the app, this window opened BEHIND a dialog already open (Đăng bài #0054, 2026-12-09)
  if (open === null) return null;
  return (
    <Modal visible transparent animationType="fade" onRequestClose={close}>
      <View className="flex-1 items-center justify-center bg-black/50 p-3">
        <View testID="task-log" className="max-h-full w-full max-w-3xl gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <Text className="text-base font-semibold text-slate-900 dark:text-slate-100">{t?.title ?? 'Tác vụ'}</Text>
          {t ? (
            <View className="flex-row flex-wrap items-center gap-2">
              <TaskBadge state={t.state} />
              <Text className="font-mono text-xs text-slate-500">#{t.id}</Text>
              {t.job_id ? <TextLink small label={`job #${t.job_id}`} onPress={() => { close(); router.push(`/videos/${t.job_id}` as never); }} /> : null}
              {t.gpu ? <Text className="text-xs text-slate-500">GPU</Text> : null}
              {t.state === 'queued' ? <Text className="text-xs text-amber-600">{t.waiting?.text ? `chờ GPU: ${t.waiting.text}` : t.gpu ? 'chờ GPU rảnh…' : 'đang chờ tới lượt…'}</Text> : null}
              {t.rc !== null && t.rc !== undefined ? <Text className="text-xs text-slate-500">exit {t.rc}</Text> : null}
              {t.note ? <Text className="text-xs text-slate-500">· {t.note}</Text> : null}
            </View>
          ) : null}
          {outcome ? (
            <View className={`rounded-lg border px-3 py-2 ${outcome[0]}`}><Text className="text-xs font-medium text-slate-700 dark:text-slate-200">{outcome[1]}</Text></View>
          ) : null}
          <ScrollView ref={scroll} onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: false })}
            className="h-96 rounded-lg bg-slate-950 p-3">
            <Text selectable className="font-mono text-xs text-slate-200">
              {log.isError ? `Không đọc được tác vụ: ${log.error.message}` : log.data ? cleanLog(log.data.text) || '(chưa có output)' : 'Đang tải…'}
            </Text>
          </ScrollView>
          <View className="flex-row flex-wrap justify-end gap-2">
            {t && !over ? (
              <Button kind="danger" label="Huỷ tác vụ" busy={cancel.isPending} onPress={() => cancel.mutate(t.id, {
                onSuccess: () => toast('Đã huỷ tác vụ.'), onError: (e) => toast(e.message, { type: 'error' }),
              })} />
            ) : null}
            <Button label={over ? 'Đóng' : 'Đóng cửa sổ (tác vụ vẫn chạy nền)'} onPress={close} />
          </View>
        </View>
      </View>
    </Modal>
  );
}

/**
 * Start a background task (whitelisted kind + params, never a command line) and show its log — runTask of TaskLog.js.
 * `ask` = a confirm text shown first.
 */
export function useRunTask() {
  const start = useStartTask();
  const show = useTaskLogWindow((s) => s.show);
  const qc = useQueryClient();
  return {
    pending: start.isPending,
    run: async (kind: string, params: TaskParams, ask?: { title: string; text: string }) => {
      // ADR-0011 layer 4: a task whose capability is off here is not sent (the server would answer 409 feature_disabled)
      const caps = qc.getQueryData<CapabilitiesResponse>(keys.capabilities);
      const off = offReason(caps, taskCapability(caps, kind));
      if (off) { toast(off, { type: 'warn', ms: 8000 }); return null; }
      if (ask && !(await confirm({ ...ask, confirmLabel: 'Chạy' }))) return null;
      try {
        const t = await start.mutateAsync({ kind, params });
        show(t.id);
        return t;
      } catch (e) {
        toast((e as Error).message, { type: 'error' });
        return null;
      }
    },
  };
}
