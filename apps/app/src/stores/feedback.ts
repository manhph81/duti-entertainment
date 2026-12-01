// Toasts and the confirm dialog (ADR-0034 §3: UI state of the app). Hosts in the root layout draw them; any screen
// calls toast(…) / await confirm(…) — same as ui/js/components/Toast.js + ConfirmDialog.js.
import { create } from 'zustand';

export type ToastType = 'success' | 'error' | 'warn' | 'info';

export interface Toast {
  id: number;
  text: string;
  type: ToastType;
  ms: number;
}

export interface ConfirmRequest {
  title: string;
  text?: string;
  confirmLabel?: string;
  danger?: boolean;
}

interface FeedbackState {
  toasts: Toast[];
  dialog: (ConfirmRequest & { resolve: (ok: boolean) => void }) | null;
  push: (t: Omit<Toast, 'id'>) => number;
  dismiss: (id: number) => void;
  ask: (r: ConfirmRequest) => Promise<boolean>;
  answer: (ok: boolean) => void;
}

let nextId = 1;

export const useFeedback = create<FeedbackState>()((set, get) => ({
  toasts: [],
  dialog: null,
  push: (t) => {
    const id = nextId++;
    set((s) => ({ toasts: [...s.toasts.slice(-4), { ...t, id }] }));     // at most 5 on screen
    return id;
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  ask: (r) =>
    new Promise<boolean>((resolve) => {
      get().dialog?.resolve(false);                                         // a new question replaces an open one
      set({ dialog: { ...r, resolve } });
    }),
  answer: (ok) => {
    get().dialog?.resolve(ok);
    set({ dialog: null });
  },
}));

/** Show a message: success / info 4 s, warn 6 s, error 8 s (ms 0 = until closed). */
export function toast(text: string, { type = 'info', ms }: { type?: ToastType; ms?: number } = {}): number {
  return useFeedback.getState().push({ text, type, ms: ms ?? (type === 'error' ? 8000 : type === 'warn' ? 6000 : 4000) });
}

/** await confirm({title, text, confirmLabel, danger}) → true / false. */
export const confirm = (r: ConfirmRequest) => useFeedback.getState().ask(r);

interface TaskLogState {
  /** the task whose log window is open */
  open: number | null;
  show: (id: number) => void;
  close: () => void;
}

export const useTaskLogWindow = create<TaskLogState>()((set) => ({
  open: null,
  show: (id) => set({ open: id }),
  close: () => set({ open: null }),
}));
