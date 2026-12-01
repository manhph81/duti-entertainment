import type { LucideIcon } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { ActivityIndicator, Pressable, Text } from 'react-native';

export type ButtonKind = 'primary' | 'ok' | 'ghost' | 'danger' | 'cta';

const BOX: Record<ButtonKind, string> = {
  primary: 'border-brand-600 bg-brand-600 hover:bg-brand-500',
  ok: 'border-emerald-600 bg-emerald-600 hover:bg-emerald-500',
  ghost: 'border-slate-300 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800',
  danger: 'border-red-500/40 hover:bg-red-500/10',
  cta: 'border-orange-500 bg-orange-500 hover:bg-orange-600',
};
const TEXT: Record<ButtonKind, string> = {
  primary: 'text-white', ok: 'text-white', cta: 'text-white',
  ghost: 'text-slate-700 dark:text-slate-200',
  danger: 'text-red-600 dark:text-red-300',
};
const ICON: Record<ButtonKind, string> = { primary: '#fff', ok: '#fff', cta: '#fff', ghost: '#64748b', danger: '#ef4444' };

interface Props {
  label: ReactNode;
  onPress?: () => void;
  kind?: ButtonKind;
  icon?: LucideIcon;
  disabled?: boolean;
  busy?: boolean;
  small?: boolean;
  /** tooltip on the web, hint for screen readers */
  hint?: string;
  testID?: string;
}

/** The button of the old UI (Btn of ApprovalPanel): border, icon, label; busy shows a spinner and blocks presses. */
export function Button({ label, onPress, kind = 'ghost', icon: Icon, disabled, busy, small, hint, testID }: Props) {
  const off = disabled || busy;
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!off, busy: !!busy }} accessibilityHint={hint}
      disabled={off} onPress={onPress} testID={testID}
      className={`flex-row items-center gap-1.5 self-start rounded-lg border ${small ? 'px-2.5 py-1' : 'px-3 py-1.5'} ${BOX[kind]} ${off ? 'opacity-40' : ''}`}>
      {busy ? <ActivityIndicator size="small" color={ICON[kind]} /> : Icon ? <Icon size={small ? 14 : 16} color={ICON[kind]} /> : null}
      <Text className={`${small ? 'text-xs' : 'text-sm'} font-medium ${TEXT[kind]}`}>{label}</Text>
    </Pressable>
  );
}
