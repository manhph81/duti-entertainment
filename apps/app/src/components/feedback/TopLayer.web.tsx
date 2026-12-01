// Web: a layer of <body> above every Modal (react-native-web puts each Modal in its own <body> layer, z-index 9999), so a
// toast shows over an open dialog — Đăng bài #0054 (2026-12-09): the toasts were under it. A View cannot do it from the
// app's tree (react-native-web Views are z-index 0 stacking contexts). Only in the browser (the static export never
// renders it: no toast at build time); the layer itself lets clicks through.
import { useEffect, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';

export const TOP_LAYER_Z = 10000;

function makeLayer(): HTMLDivElement {
  const div = document.createElement('div');
  div.dataset.testid = 'top-layer';
  Object.assign(div.style, { position: 'fixed', inset: '0', zIndex: String(TOP_LAYER_Z), pointerEvents: 'none', display: 'flex' });
  return div;
}

export function TopLayer({ children }: { children: ReactNode }) {
  const [el] = useState(() => (typeof document === 'undefined' ? null : makeLayer()));
  useEffect(() => {
    if (!el) return undefined;
    document.body.appendChild(el);
    return () => { document.body.removeChild(el); };
  }, [el]);
  return el ? createPortal(children, el) : null;
}
