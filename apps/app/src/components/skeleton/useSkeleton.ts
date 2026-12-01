import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { AccessibilityInfo } from 'react-native';

/** Show after 150 ms (the gateway on this machine usually answers sooner → no flash), keep at least 300 ms once shown. */
export const SHOW_AFTER_MS = 150;
export const MIN_SHOWN_MS = 300;

let hydrated = false;

const noopSubscribe = () => () => {};
const clientSnapshot = () => true;
const serverSnapshot = () => false;

/**
 * Skeleton on the first render of a block? Yes while hydrating from the static HTML (or rendering it at build) and
 * on the app's very first render; a screen opened later waits SHOW_AFTER_MS.
 */
export function firstShown(pending: boolean, s: { hydrating: boolean; hydrated: boolean }): boolean {
  return pending && (s.hydrating || !s.hydrated);
}

/** Called once by the root layout after its first mount (and by tests). */
export function markHydrated(value = true): void {
  hydrated = value;
}

/**
 * Whether a block shows its skeleton (ADR-0034 §5): pass `isPending` of the query (no data in the cache yet) — never
 * `isFetching`, so a background refetch / poll never brings the skeleton back.
 */
export function useSkeleton(pending: boolean): boolean {
  // first render of the app (the HTML rendered at build time + its hydration, ADR-0034 §6): skeleton at once, so the
  // static page already has it and the client's first render matches; screens opened later wait 150 ms.
  // `hydrating` is true while React hydrates this component from the static HTML (and while it is rendered at build
  // time) — also for a screen whose chunk loads after the root layout mounted (async routes), when `hydrated` is
  // already set. Without it that screen's first client render would drop the skeleton and break hydration (#418).
  const hydrating = !useSyncExternalStore(noopSubscribe, clientSnapshot, serverSnapshot);
  const [shown, setShown] = useState(() => firstShown(pending, { hydrating, hydrated }));
  const since = useRef(0);

  useEffect(() => {
    if (pending) {
      const t = setTimeout(() => {
        since.current = Date.now();
        setShown(true);
      }, SHOW_AFTER_MS);
      return () => clearTimeout(t);
    }
    if (!shown) return;
    const left = MIN_SHOWN_MS - (Date.now() - since.current);
    if (left <= 0) {
      setShown(false);
      return;
    }
    const t = setTimeout(() => setShown(false), left);
    return () => clearTimeout(t);
  }, [pending, shown]);

  return shown;
}

/** "Reduce motion" of the OS / browser: skeletons stand still. */
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    let alive = true;
    AccessibilityInfo.isReduceMotionEnabled().then((v) => alive && setReduced(v), () => {});
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduced);
    return () => {
      alive = false;
      sub.remove();
    };
  }, []);
  return reduced;
}
