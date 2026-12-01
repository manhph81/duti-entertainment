// iOS / Android: the children where they are (TopLayer.web.tsx lifts them above every Modal on the web).
import type { ReactNode } from 'react';

export const TOP_LAYER_Z = 10000;

export function TopLayer({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
