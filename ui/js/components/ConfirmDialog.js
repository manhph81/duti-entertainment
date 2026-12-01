// await confirmDialog({title, text, confirmLabel, danger}) → true / false. Built on Modal.

import { html } from '../util/html.js';
import { openModal } from './Modal.js';

export function confirmDialog({ title = 'Xác nhận', text = '', confirmLabel = 'Đồng ý', danger = false } = {}) {
  return new Promise((resolve) => {
    let answered = false;
    const done = (v, close) => { answered = true; close(); resolve(v); };
    openModal({
      title,
      size: 'sm',
      body: html`<p class="whitespace-pre-line">${text}</p>`,
      actions: [
        { label: 'Không', kind: 'ghost', onClick: (close) => done(false, close) },
        { label: confirmLabel, kind: danger ? 'danger' : 'primary', onClick: (close) => done(true, close) },
      ],
      onClose: () => { if (!answered) resolve(false); },
    });
  });
}
