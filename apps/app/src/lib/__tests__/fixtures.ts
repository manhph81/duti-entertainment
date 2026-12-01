// A job as GET /api/jobs/{id} returns it (shape sampled from the live gateway), trimmed to what the app reads.
import type { JobCard, JobDetail, StageRow } from '@/api/types';

import { STEP_ORDER } from '../job';

export function card(over: Partial<JobCard> = {}): JobCard {
  return {
    id: '0006', topic: 'Đêm nay khi bạn ngủ, não bạn làm gì?', audience: 'Gen Z', target_s: 60, duration_s: null,
    view: 'review', state: 'waiting_human', reason: null, stage: 'proposal', stage_status: 'awaiting_human', done: 2, total: 9,
    who: null, has_final: false, qa_passed: null, thumbnail: null, character: null, files_v: 1, auto_approve: false,
    series: null, channel: null, via: 'line', created: 1_780_000_000, updated: 1_780_000_100, ...over,
  };
}

export function stages(done: number, current?: Partial<StageRow>): StageRow[] {
  return STEP_ORDER.map((stage, i) => (i < done ? { stage, status: 'completed' } : i === done && current ? { stage, status: null, ...current } : { stage, status: null }));
}

export function job(over: Partial<JobDetail> = {}, cardOver: Partial<JobCard> = {}): JobDetail {
  return {
    card: card(cardOver), store: null, stages: stages(2, { status: 'awaiting_human' }), agent: null, release: null, failure: null, queue: null,
    brief: { topic: 'Đêm nay khi bạn ngủ', audience: 'Gen Z', duration_s: 60 },
    research: { facts: [{ id: 'f1', claim_vi: 'Não dọn rác khi ngủ', source: { citation: 'Science 2013', url: 'https://example.org/a' } }] },
    proposal: { concept_options: [{ id: 'a1', title: 'Đội dọn rác', hook: 'Mỗi đêm…' }, { id: 'a2', title: 'Rạp phim', hook: 'Giấc mơ…' }], selected_concept: 'a1' },
    script: null, qa_script: null, qa_captions: null, scene_plan: null, assets: null, asset_status: null, render: null, captions: null,
    summaries: null, character: null, files_v: 1, files: {}, events: [], tasks: [], ...over,
  };
}
