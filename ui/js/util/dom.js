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

// keepFields(root, selector, render): a view that re-renders itself (polling) must not undo what the person typed.
// Saves every named field inside `selector` (value / checked, the focused one with its caret), calls render(), puts
// them back. Checkboxes / radios are matched by name + value, the rest by name (+ position for repeated names).
export function fieldKey(e, i) {
  return e.type === 'checkbox' || e.type === 'radio' ? `${e.name}=${e.value}` : `${e.name}#${i}`;
}

function fields(root, selector) {
  const seen = {};
  return [...root.querySelectorAll(`${selector} [name]`)].filter((e) => 'value' in e && e.type !== 'file')
    .map((e) => { const i = (seen[e.name] = (seen[e.name] ?? -1) + 1); return [fieldKey(e, i), e]; });
}

export function keepFields(root, selector, render) {
  const saved = new Map(fields(root, selector).map(([k, e]) => [k, { value: e.value, checked: e.checked }]));
  const active = document.activeElement;
  const focus = fields(root, selector).find(([, e]) => e === active)?.[0];
  const caret = focus && typeof active.selectionStart === 'number' ? [active.selectionStart, active.selectionEnd] : null;
  render();
  for (const [k, e] of fields(root, selector)) {
    const s = saved.get(k);
    if (!s || e.disabled) continue;
    if (e.type === 'checkbox' || e.type === 'radio') e.checked = s.checked;
    else e.value = s.value;
    if (k === focus) {
      e.focus();
      if (caret) { try { e.setSelectionRange(caret[0], caret[1]); } catch { /* number inputs have no caret */ } }
    }
  }
}
