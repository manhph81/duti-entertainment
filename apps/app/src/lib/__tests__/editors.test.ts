import {
  addScene, addSection, artifactFrom, blankConcept, blankFact, briefForm, briefOf, checkForm, formOf, impactLines, isDirty, moveItem, proposalForm,
  proposalOf, redraws, researchForm, researchOf, restoreText, savedText, sceneSummary, scenePlanForm, scenePlanOf, scriptForm, scriptOf, scriptTotals,
  seconds, strip, syllables, usedFacts, usesCharacter,
} from '../editors';

const script = {
  title: 'Ngủ đủ', duration_s: 60, extra: 'kept',
  sections: [
    { id: 'hook', kind: 'hook', start_s: 0, end_s: 3, narration: 'Bạn ngủ [pause] đủ chưa?', subtitle_text: 'Bạn ngủ đủ chưa?', sources: ['f01'] },
    { id: 'cta', kind: 'cta', start_s: 3, end_s: 6, narration: 'Theo dõi nhé', subtitle_text: 'Theo dõi nhé', curiosity_beat: true },
  ],
};

test('syllables: words of letters / digits, [tags] ignored; seconds at the speaking rate', () => {
  expect(syllables('Bạn ngủ [pause] đủ chưa? 8 giờ')).toBe(6);
  expect(seconds('một hai ba bốn', 4)).toBe(1);
  expect(seconds('', null)).toBe(0);
});

test('script: form keeps a subtitle only when it differs; back to script.json keeps other fields', () => {
  const f = scriptForm(script);
  expect(f.sections[0]).toMatchObject({ sources: 'f01', subtitle_text: 'Bạn ngủ đủ chưa?' });
  expect(f.sections[1]).toMatchObject({ subtitle_text: '', curiosity_beat: true });
  const out = scriptOf({ ...f, voice_direction: '  ấm  ' }, script);
  expect(out).toMatchObject({ extra: 'kept', title: 'Ngủ đủ', voice_direction: 'ấm' });
  expect((out.sections as object[])[1]).toEqual({ id: 'cta', kind: 'cta', start_s: 3, end_s: 6, narration: 'Theo dõi nhé', curiosity_beat: true });
});

test('addSection: v<k> before the closing call to action', () => {
  const s = addSection(scriptForm(script).sections);
  expect(s.map((x) => x.id)).toEqual(['hook', 'v3', 'cta']);
  expect(addSection([]).map((x) => x.id)).toEqual(['v1']);
});

test('scriptTotals: off by more than 15 % of the target is flagged', () => {
  const f = scriptForm({ sections: [{ id: 'a', narration: 'một hai ba bốn năm sáu bảy tám chín mười' }] });
  expect(scriptTotals(f, 1, 10)).toEqual({ text: 'Tổng ≈ 0:10 đọc / mục tiêu 0:10 (+0s) · 1 đoạn', off: false });
  expect(scriptTotals(f, 1, 60).off).toBe(true);
});

test('moveItem: up / down / delete (keep one) / add', () => {
  expect(moveItem([1, 2, 3], 'up', 1)).toEqual([2, 1, 3]);
  expect(moveItem([1, 2, 3], 'down', 2)).toEqual([1, 2, 3]);
  expect(moveItem([1], 'del', 0, undefined, true)).toEqual([1]);
  expect(moveItem([1, 2], 'del', 0)).toEqual([2]);
  expect(moveItem([1, 2], 'add', 0, (a) => a.length + 1)).toEqual([1, 2, 3]);
});

test('scene plan: image never saved, motion none dropped, palette optional; summary and redraw', () => {
  const plan = { style_bible: { look: 'pastel', palette: 'xanh', characters: [{ name: 'An', description: 'x' }] },
    scenes: [{ id: 's01', section_id: 'hook', start_s: 0, end_s: 2, visual_type: 'ai_image', description: 'd', prompt: 'An, đang ngủ', image: 'assets/images/s01.png' },
      { id: 's02', section_id: 'cta', start_s: 2, end_s: 4, visual_type: 'text_card', description: 'chữ', motion: 'zoom_in' }] };
  const f = scenePlanForm(strip('scene_plan', plan));
  const out = scenePlanOf({ ...f, palette: '' }, plan);
  expect(out.style_bible).toEqual({ look: 'pastel', characters: [{ name: 'An', description: 'x' }] });
  expect((out.scenes as object[])[0]).toEqual({ id: 's01', section_id: 'hook', start_s: 0, end_s: 2, visual_type: 'ai_image', description: 'd', prompt: 'An, đang ngủ' });
  expect((out.scenes as object[])[1]).toMatchObject({ motion: 'zoom_in' });
  expect(sceneSummary(f, 0.6, 'An')).toEqual({ text: '2 cảnh · ảnh AI 1/2 (cần ≥ 2) · có An: 1/1', low: true });
  expect(usesCharacter('An, cười', 'An')).toBe(true);
  expect(usesCharacter('Anh, cười', 'An')).toBe(false);
  expect(redraws(f.scenes[0]!, plan.scenes[0])).toBe(false);
  expect(redraws({ ...f.scenes[0]!, prompt: 'khác' }, plan.scenes[0])).toBe(true);
  expect(addScene(f.scenes).at(-1)).toMatchObject({ id: 's03', section_id: 'cta', visual_type: 'ai_image' });
});

test('brief: lines and links (http only), empty tone dropped', () => {
  const b = { topic: 'Ngủ', audience: 'Gen Z', duration_s: 45, platforms: ['tiktok'], goal: 'g', tone: 'vui', constraints: ['a'] };
  const f = briefForm(b);
  expect(f).toMatchObject({ duration_s: '45', constraints: 'a', reference_urls: '' });
  const out = briefOf({ ...f, tone: '', constraints: 'a\n\n b ', reference_urls: 'https://x.vn\njavascript:alert(1)' }, b);
  expect(out).toEqual({ topic: 'Ngủ', audience: 'Gen Z', duration_s: 45, platforms: ['tiktok'], goal: 'g', constraints: ['a', 'b'], reference_urls: ['https://x.vn'] });
});

test('research: facts round-trip with numbers / sample size / fit; new ids', () => {
  const r = { angles: ['keep'], facts: [{ id: 'f01', claim_vi: 'c', evidence: 'rct', caveats: 'k', source: { citation: 'WHO', url: 'https://who.int', extra_urls: ['https://b'] },
    numbers: ['7'], sample_size: 300, fit: ['hook'] }], avoid: [{ claim: 'x', reason: 'y' }] };
  const f = researchForm(r);
  expect(f.facts[0]).toMatchObject({ numbers: '7', sample_size: '300', extra: ['https://b'] });
  expect(researchOf(f, r)).toEqual(r);
  expect(blankFact(f.facts).id).toBe('f02');
  expect([...usedFacts(script)]).toEqual(['f01']);
});

test('proposal: selected kept, plan fields trimmed, a new angle gets a free id', () => {
  const p = { concept_options: [{ id: 'a1', title: 't', hook: 'h', fact_ids: ['f01'] }], selected_concept: 'a1', production_plan: { voice: 'v ', other: 'o' } };
  const f = proposalForm(p);
  expect(proposalOf(f, p)).toEqual({ concept_options: [{ id: 'a1', title: 't', hook: 'h', fact_ids: ['f01'] }], selected_concept: 'a1',
    production_plan: { voice: 'v', other: 'o', visuals: '', music: '', subtitles: '', compose: '' } });
  expect(blankConcept(f.concepts).id).toBe('a2');
});

test('isDirty: unchanged form is clean even when the artifact has fields the form drops', () => {
  const f = formOf('script', script);
  expect(isDirty('script', f, script)).toBe(false);
  expect(isDirty('script', { ...(f as object), title: 'Khác' } as never, script)).toBe(true);
  expect(isDirty('package', 'abc', 'abc')).toBe(false);
  expect(artifactFrom('package', 'x', 'y')).toBe('x');
});

test('checkForm: the required fields of the old forms', () => {
  expect(checkForm('intake', { ...briefForm({}), topic: 'ab' })).toMatch(/Chủ đề/);
  expect(checkForm('intake', { ...briefForm({ topic: 'abc', audience: 'abc', goal: 'g' }), duration_s: '200' })).toMatch(/15 đến 180/);
  expect(checkForm('script', scriptForm(script))).toBeNull();
  expect(checkForm('script', { ...scriptForm(script), sections: [{ ...scriptForm(script).sections[0]!, id: 'Hook' }] })).toMatch(/Mã đoạn/);
  expect(checkForm('scene_plan', { look: 'x', palette: '', scenes: [{ ...addScene([])[0]!, id: 's1' }] })).toMatch(/s01/);
  // ADR-0050: a 12-minute story runs past 100 scenes — s100… is a scene id, s1000 is not
  expect(checkForm('scene_plan', { look: 'x', palette: '', scenes: [{ ...addScene([])[0]!, id: 's111', description: 'd' }] })).toBeNull();
  expect(checkForm('scene_plan', { look: 'x', palette: '', scenes: [{ ...addScene([])[0]!, id: 's1000', description: 'd' }] })).toMatch(/s999/);
  expect(checkForm('research', { facts: [{ ...blankFact([]), claim_vi: 'c', caveats: 'k', citation: 'c', url: 'ftp://x' }], avoid: [] })).toMatch(/http/);
  expect(checkForm('package', '  ')).toMatch(/trống/);
});

test('impactLines / savedText / restoreText say what saving does', () => {
  const r = { impact: { draft: true, draft_v: 2, release: 1, reset: [{ stage: 'assets', label: 'Giọng · ảnh · nhạc' }], voice_sections: ['hook'], change: 'text', media: ['final.mp4'] },
    qa: { score: 80, passed: false, min_score: 85, issues: ['a', 'b', 'c', 'd'] } };
  expect(impactLines(r)).toEqual([
    'Job đã phát hành → mở bản nháp v2 (bản phát hành v1 giữ nguyên).',
    'Sẽ thành "chưa làm": Giọng · ảnh · nhạc.',
    'Giọng đọc làm lại 1 đoạn: hook (đoạn khác giữ).',
    'Cùng các đoạn như cũ → Cảnh + ảnh giữ nguyên.',
    'Video cũ (final.mp4) chuyển vào lịch sử; render lại sau khi làm xong giọng.',
    'QA kịch bản: 80/100 ✘ chưa đạt (cần ≥ 85) — a · b · c',
  ]);
  expect(impactLines({ impact: { image_scenes: [] } })).toEqual(['Không đổi prompt / loại cảnh → ảnh giữ nguyên.']);
  expect(savedText('script', r)).toBe('Đã lưu Kịch bản — giọng đọc cần làm lại 1 đoạn. Bước tiếp theo: Giọng · ảnh · nhạc.');
  expect(restoreText('v3', { reset: [{ label: 'Cảnh' }], draft: true, draft_v: 4 })).toBe(
    'Phiên bản v3 thay cho bản hiện tại (bản hiện tại được giữ trong lịch sử).\nCác bước sau sẽ thành "chưa làm": Cảnh.\nJob đã phát hành → mở bản nháp v4.');
});
