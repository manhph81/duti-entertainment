// Small DOM helpers: render an html`` result into an element, refresh lucide icons, delegate events.

export function setHTML(el, content) {
  el.innerHTML = String(content);
  icons(el);
}

export function icons(root = document) {
  if (window.lucide) window.lucide.createIcons({ root });
}

// on(root, 'click', '[data-action]', (event, target) => …): one delegated listener, survives re-renders.
// Returns off(). Views mount into the same #view element on every route change, so they MUST call off()
// in their cleanup or handlers pile up (one extra per navigation).
export function on(root, type, selector, handler) {
  const listener = (event) => {
    const target = event.target.closest(selector);
    if (target && root.contains(target)) handler(event, target);
  };
  root.addEventListener(type, listener);
  return () => root.removeEventListener(type, listener);
}

export function qs(sel, root = document) {
  return root.querySelector(sel);
}
