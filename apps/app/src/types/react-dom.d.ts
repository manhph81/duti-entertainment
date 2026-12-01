// react-dom ships with react-native-web (the web build) without its own types; the app uses only createPortal
// (components/feedback/TopLayer.web.tsx).
declare module 'react-dom' {
  import type { ReactNode, ReactPortal } from 'react';

  export function createPortal(children: ReactNode, container: Element | DocumentFragment): ReactPortal;
}
