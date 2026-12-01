// Responsive grid of VideoCards (2 → 6 columns), like the reference screenshot.

import { html } from '../util/html.js';
import { VideoCard } from './VideoCard.js';

export function VideoGrid(jobs, { selecting = false, selected = new Set() } = {}) {
  return html`
    <div class="grid gap-4 grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6">
      ${jobs.map((j) => VideoCard(j, { selecting, selected: selected.has(j.id) }))}
    </div>`;
}
