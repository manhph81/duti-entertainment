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
  await fireEvent.press(screen.getByText('gemini-pro'));
  expect(screen.getByText('Dữ liệu job (chủ đề, research, kịch bản) sẽ gửi tới nhà cung cấp này.')).toBeTruthy();
  expect(screen.getByText(/Đã ẩn 2 model/)).toBeTruthy();
});
