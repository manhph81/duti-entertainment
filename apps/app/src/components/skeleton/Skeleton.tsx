// Skeleton pieces (ADR-0034 §5): NativeWind + the built-in Animated (web + native, no extra library).
// Screens compose them into `<Name>Skeleton` with the same layout as the real screen.
import { useEffect, useState, type ReactNode } from 'react';
import { Animated, StyleSheet, View } from 'react-native';

import { useReducedMotion } from './useSkeleton';

export function Skeleton({ className = '' }: { className?: string }) {
  const reduced = useReducedMotion();
  const [opacity] = useState(() => new Animated.Value(1));     // one value for the component's life

  useEffect(() => {
    if (reduced) return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(opacity, { toValue: 0.45, duration: 700, useNativeDriver: true }),
        Animated.timing(opacity, { toValue: 1, duration: 700, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [opacity, reduced]);

  // NativeWind does not style Animated.View: the classes (size, shape) sit on a plain View and the
  // animated layer only carries the opacity.
  return (
    <View
      testID="skeleton"
      importantForAccessibility="no-hide-descendants"
      accessibilityElementsHidden
      className={`overflow-hidden rounded-md ${className}`}
    >
      <Animated.View style={[StyleSheet.absoluteFill, { opacity }]}>
        <View className="flex-1 bg-slate-200 dark:bg-slate-700" />
      </Animated.View>
    </View>
  );
}

/** A block that is loading: one label for screen readers, the pieces inside hidden from them. */
export function SkeletonBlock({ children, label = 'Đang tải' }: { children: ReactNode; label?: string }) {
  return (
    <View accessible accessibilityRole="progressbar" accessibilityLabel={label} testID="skeleton-block">
      {children}
    </View>
  );
}

export function SkeletonText({ lines = 2 }: { lines?: number }) {
  return (
    <View className="gap-2">
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={`h-3 ${i === lines - 1 && lines > 1 ? 'w-2/3' : 'w-full'}`} />
      ))}
    </View>
  );
}

export function SkeletonRow({ columns = 4 }: { columns?: number }) {
  return (
    <View className="flex-row items-center gap-4 border-b border-slate-100 px-4 py-3 dark:border-slate-800">
      {Array.from({ length: columns }, (_, i) => (
        <Skeleton key={i} className={`h-3 ${i === 0 ? 'w-1/3' : 'flex-1'}`} />
      ))}
    </View>
  );
}

export function SkeletonCard() {
  return (
    <View className="gap-3 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <Skeleton className="aspect-video w-full" />
      <SkeletonText lines={2} />
    </View>
  );
}

/** Rows of a table while its first page loads. */
export function SkeletonTable({ rows = 8, columns = 4 }: { rows?: number; columns?: number }) {
  return (
    <SkeletonBlock>
      {Array.from({ length: rows }, (_, i) => (
        <SkeletonRow key={i} columns={columns} />
      ))}
    </SkeletonBlock>
  );
}
