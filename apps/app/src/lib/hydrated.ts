// false while the static page (SSG) is built and on the first client paint, true right after: a screen whose look
// depends on the URL (?tab=…) draws the build-time default first, so hydration matches, then the real value.
import { useSyncExternalStore } from 'react';

const noop = () => () => {};

export const useHydrated = () => useSyncExternalStore(noop, () => true, () => false);
