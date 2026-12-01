import type { LucideIcon } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { Pressable, Text, View } from 'react-native';

import type { Tone } from '@/lib/format';

/** Section with a small uppercase title (Card of ui/js/components/common.js). */
export function Card({ title, icon: Icon, right, children, testID }: {
  title?: ReactNode; icon?: LucideIcon; right?: ReactNode; children: ReactNode; testID?: string;
}) {
  return (
    <View testID={testID} className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      {title ? (
        <View className="flex-row items-center justify-between gap-2 border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
          <View className="min-w-0 flex-1 flex-row items-center gap-2">
            {Icon ? <Icon size={16} color="#64748b" /> : null}
            <Text className="text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</Text>
          </View>
          {right}
        </View>
      ) : null}
      <View className="gap-3 p-4">{children}</View>
    </View>
  );
}

export function PageHeader({ title, subtitle, right }: { title: string; subtitle?: string; right?: ReactNode }) {
  return (
    <View className="flex-row flex-wrap items-end justify-between gap-3">
      <View className="min-w-0 flex-1">
        <Text accessibilityRole="header" className="text-lg font-semibold text-slate-900 dark:text-slate-100">{title}</Text>
        {subtitle ? <Text className="text-sm text-slate-500">{subtitle}</Text> : null}
      </View>
      {right}
    </View>
  );
}

const STAT_TONE: Record<Tone, { box: string; icon: string }> = {
  indigo: { box: 'bg-indigo-500/10', icon: '#6366f1' },
  emerald: { box: 'bg-emerald-500/10', icon: '#10b981' },
  amber: { box: 'bg-amber-500/10', icon: '#f59e0b' },
  red: { box: 'bg-red-500/10', icon: '#ef4444' },
  gray: { box: 'bg-slate-500/10', icon: '#64748b' },
  sky: { box: 'bg-sky-500/10', icon: '#0ea5e9' },
  orange: { box: 'bg-orange-500/10', icon: '#f97316' },
};

/** Number tile of the dashboard: icon, label, value, hint; pressable when it leads somewhere. */
export function StatCard({ icon: Icon, label, value, hint, tone = 'indigo', onPress }: {
  icon: LucideIcon; label: string; value: ReactNode; hint?: string; tone?: Tone; onPress?: () => void;
}) {
  const t = STAT_TONE[tone];
  return (
    <Pressable accessibilityRole={onPress ? 'link' : undefined} disabled={!onPress} onPress={onPress}
      className="flex-row items-start gap-3 rounded-xl border border-slate-200 bg-white p-4 hover:border-brand-500/50 dark:border-slate-800 dark:bg-slate-900">
      <View className={`h-10 w-10 items-center justify-center rounded-lg ${t.box}`}><Icon size={20} color={t.icon} /></View>
      <View className="min-w-0 flex-1">
        <Text className="text-xs text-slate-500">{label}</Text>
        <Text className="text-2xl font-semibold text-slate-900 dark:text-slate-100">{value}</Text>
        {hint ? <Text numberOfLines={1} className="text-xs text-slate-500">{hint}</Text> : null}
      </View>
    </Pressable>
  );
}

/** A text that navigates (link look). */
export function TextLink({ label, onPress, small, testID }: { label: ReactNode; onPress: () => void; small?: boolean; testID?: string }) {
  return (
    <Pressable accessibilityRole="link" onPress={onPress} hitSlop={4} testID={testID}>
      <Text className={`${small ? 'text-xs' : 'text-sm'} text-brand-600 hover:underline dark:text-brand-500`}>{label}</Text>
    </Pressable>
  );
}

/** One line of a Field list: label column + value (Field of panels.js). */
export function Field({ label, children }: { label: string; children: ReactNode }) {
  if (children === undefined || children === null || children === '') return null;
  return (
    <View className="flex-row gap-2">
      <Text className="w-28 text-sm text-slate-500">{label}</Text>
      <View className="min-w-0 flex-1">{typeof children === 'string' || typeof children === 'number'
        ? <Text className="text-sm text-slate-700 dark:text-slate-300">{children}</Text> : children}</View>
    </View>
  );
}
