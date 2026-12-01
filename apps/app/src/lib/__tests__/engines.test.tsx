import { fireEvent, render, screen } from '@testing-library/react-native';
import { useState } from 'react';

import type { EngineCatalog } from '@/api/types';
import { EnginePicker, ModelPicker, type EngineValue } from '@/components/ui/EnginePicker';

import { engineOptions, fitHint, modelOptions, sourceOf, sourceOptions } from '../engines';

const cat: EngineCatalog = {
  engines: [{ id: 'claude', label: 'Claude' }, { id: 'local', label: 'Local-AI' }, { id: 'chat', label: 'Agent chat' }],
  claude: { models: [{ id: '', label: 'Mặc định' }, { id: 'opus', label: 'Opus' }] },
  local: {
    sources: [
      { id: 'gemini', label: 'Gemini · acc', external: true, provider: 'google', hidden: 2, models: [
        { id: 'api:gemini:google/pro', label: 'gemini-pro', tier: 'strong' },
        { id: 'api:gemini:google/flash-lite', label: 'flash-lite', tier: 'medium' },
      ] },
      { id: 'ollama', label: 'Ollama · máy này', models: [
        { id: 'qwen3:14b', label: 'qwen3:14b', tier: 'medium' },
        { id: 'qwen3:1.7b', label: 'qwen3:1.7b', tier: 'small' },
        { id: 'broken', label: 'broken', tier: 'strong', blocked: true },
      ] },
    ],
  },
  stage_need: { package: 'medium' },
  default: { engine: 'local', local_model: 'qwen3:14b' },
};

test('sources: Ollama first, each with how many models suit the step', () => {
  expect(sourceOptions(cat).map((o) => o.label)).toEqual(['Ollama · máy này — ✓0 · ◐1', 'Gemini · acc — ✓1 · ◐1']);
  expect(sourceOptions(cat, 'package')[1]?.label).toBe('Gemini · acc — ✓1 · ◐1');
  expect(sourceOf(cat, 'api:gemini:google/pro')).toBe('gemini');
  expect(sourceOf(cat, 'api:other:x')).toBe('other');
  expect(sourceOf(cat, '')).toBe('gemini');
});

test('models grouped Nên dùng / Dùng được / Không nên for the step; blocked disabled; unknown value kept', () => {
  const opts = modelOptions(cat, 'ollama', 'gone', { blank: 'Theo mặc định (qwen3:14b)' });
  expect(opts.map((o) => [o.value, o.group ?? '', !!o.disabled])).toEqual([
    ['', '', false], ['gone', '', false],
    ['broken', '✓ Nên dùng cho mọi bước (theo bước khó nhất: Kịch bản / Cảnh) (1)', true],
    ['qwen3:14b', '◐ Dùng được cho mọi bước (theo bước khó nhất: Kịch bản / Cảnh) (1)', false],
    ['qwen3:1.7b', '✗ Không nên cho mọi bước (theo bước khó nhất: Kịch bản / Cảnh) (1)', false],
  ]);
  expect(fitHint(cat, 'qwen3:1.7b')).toEqual({ fit: 'avoid', text: '✗ Không nên: model nhỏ hay sai JSON / QA kịch bản' });
  expect(fitHint(cat, 'qwen3:14b', 'package')?.fit).toBe('recommended');
  expect(engineOptions(cat, { engine: 'local' })[0]?.label).toBe('Theo mặc định (Local-AI)');
});

test('like local-ai-agent: 🆓 Miễn phí on top, [what it is for] and the quota / credit state on each line (ADR-0058)', () => {
  const or: EngineCatalog = { ...cat, local: { sources: [{ id: 'or', label: 'OpenRouter · Free', external: true, models: [
    { id: 'api:or:gemma:free', label: 'google/gemma-4-31b-it:free', tier: 'medium', flags: ['free'], tags: ['Visual Docs', 'Multimodal'],
      quota: { state: 'minute', text: '429 lúc 10:01' }, note: '⏳ đang giới hạn/phút' },
    { id: 'api:or:flint:free', label: 'recursive/flint:free', tier: 'small', flags: ['free'], tags: ['Đa năng / Reasoning'],
      blocked: true, quota: { state: 'day', text: 'studio ghi hết quota ngày khi chạy — dùng lại từ 08:00 10/12' },
      note: '⛔ hết quota hôm nay (tới 08:00 10/12)' },
    { id: 'api:or:opus', label: 'anthropic/claude-opus-4.7', tier: 'strong', tags: ['Visual Docs', 'Multimodal'], blocked: true,
      quota: { state: 'credit', text: 'account hết credit' }, note: '💳 hết credit' },
    { id: 'api:or:sonnet', label: 'anthropic/claude-sonnet-4.6', tier: 'strong', tags: ['Đa năng / Reasoning'] },
  ] }] } };
  expect(modelOptions(or, 'or', '').map((o) => [o.label, o.group ?? '', !!o.disabled])).toEqual([
    ['Theo mặc định', '', false],
    ['◐ [Visual Docs] [Multimodal] google/gemma-4-31b-it:free ⏳ đang giới hạn/phút',
      '🆓 Miễn phí — không tốn credit, có giới hạn request/ngày (2)', false],
    ['✗ [Đa năng / Reasoning] recursive/flint:free ⛔ hết quota hôm nay (tới 08:00 10/12)', '', true],
    ['✓ [Visual Docs] [Multimodal] anthropic/claude-opus-4.7 💳 hết credit', '✓ Nên dùng cho mọi bước (theo bước khó nhất: Kịch bản / Cảnh) (2)', true],
    ['✓ [Đa năng / Reasoning] anthropic/claude-sonnet-4.6', '', false],
  ]);
  expect(sourceOptions(or)[0]?.label).toBe('OpenRouter · Free — ✓1 · ◐1 · 🆓1');
  expect(fitHint(or, 'api:or:flint:free')?.text).toContain('Hạn mức: studio ghi hết quota ngày khi chạy — dùng lại từ 08:00 10/12');
  const broke: EngineCatalog = { ...cat, local: { sources: [{ id: 'b', label: 'B', models: [{ id: 'x', label: 'x', tier: 'strong', blocked: true }] }] } };
  expect(sourceOptions(broke)[0]?.label).toBe('B — mọi model đang hết quota / hết credit');
});

test('an engine turned off in this profile is not offered, unless it is the current choice (ADR-0011 layer 4)', () => {
  const hosted: EngineCatalog = { ...cat, engines: [{ id: 'claude', label: 'Claude', available: false }, { id: 'local', label: 'Local-AI', available: false }, { id: 'chat', label: 'Agent chat', available: true }] };
  expect(engineOptions(hosted).map((o) => o.value)).toEqual(['', 'chat']);
  expect(engineOptions(hosted, null, 'local').map((o) => o.label)).toEqual(['Theo máy (run.sh)', 'Local-AI (tắt ở bản này)', 'Agent chat']);
});

function Harness({ start }: { start: EngineValue }) {
  const [v, setV] = useState(start);
  return <EnginePicker cat={cat} value={v} onChange={setV} inherit={{ engine: 'local', model: 'qwen3:14b' }} />;
}

test('picker: Local-AI shows Nguồn → Model; an API model warns that job data goes to the provider', async () => {
  await render(<Harness start={{ engine: '', model: '', claude_model: '' }} />);
  expect(screen.getByTestId('engine-source')).toBeTruthy();          // inherits local
  expect(screen.queryByTestId('engine-claude')).toBeNull();
  await render(<Harness start={{ engine: 'local', model: 'api:gemini:google/pro', claude_model: '' }} />);
  expect(screen.getByText(/sẽ gửi tới nhà cung cấp này/)).toBeTruthy();
  expect(screen.getByText('✓ Nên dùng: model mạnh: viết dài, giữ đúng JSON')).toBeTruthy();
  await render(<Harness start={{ engine: 'claude', model: '', claude_model: '' }} />);
  expect(screen.getByTestId('engine-claude')).toBeTruthy();
  expect(screen.queryByTestId('engine-source')).toBeNull();
  await fireEvent.press(screen.getByTestId('engine-claude'));         // the list opens (select = button + list)
});

test('run-once model of a step looks like every other model pick: [Local-AI] fixed, Nguồn → Model, fit hint, API note', async () => {
  function Host() {
    const [m, setM] = useState('');
    return <ModelPicker cat={cat} value={m} onChange={setM} stage="package" blank="Model của job (8b)" testID="once-package" />;
  }
  await render(<Host />);
  const engine = screen.getByTestId('once-package-engine');
  expect(engine.props.accessibilityState).toEqual({ disabled: true });
  expect(screen.getByText('Local-AI')).toBeTruthy();
  expect(screen.getByText('Model của job (8b)')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('once-package-model'));
  await fireEvent.press(screen.getByText('◐ gemini-pro'));          // package needs a fast model: strong = ◐
  expect(screen.getByText('Dữ liệu job (chủ đề, research, kịch bản) sẽ gửi tới nhà cung cấp này.')).toBeTruthy();
  expect(screen.getByText(/Đã ẩn 2 model/)).toBeTruthy();
});

test('Claude not logged in on the studio machine: said in the engine select and under the picker (job 0059)', async () => {
  const out = { ...cat, claude: { ...cat.claude, available: true, logged_in: false }, default: { engine: 'claude' } };
  expect(engineOptions(out, { engine: 'claude' }).map((o) => o.label)).toEqual([
    'Theo mặc định (Claude — chưa đăng nhập)', 'Claude — chưa đăng nhập', 'Local-AI', 'Agent chat']);
  expect(engineOptions({ ...out, claude: { ...out.claude, logged_in: true } }, { engine: 'claude' })[0]?.label).toBe('Theo mặc định (Claude)');
  expect(engineOptions({ ...out, claude: { ...out.claude, logged_in: null } }, null)[1]?.label).toBe('Claude');   // no CLI: as before
  await render(<EnginePicker cat={out} value={{ engine: '', model: '', claude_model: '' }} inherit={{ engine: 'claude' }} onChange={() => {}} />);
  expect(screen.getByTestId('engine-login').props.children).toContain('claude auth login');
  await render(<EnginePicker cat={out} value={{ engine: 'local', model: '', claude_model: '' }} inherit={{ engine: 'claude' }} onChange={() => {}} />);
  expect(screen.queryByTestId('engine-login')).toBeNull();                                 // Local-AI picked: nothing to say
});
