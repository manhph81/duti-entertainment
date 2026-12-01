import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { Pressable, Text } from 'react-native';

import { startTask } from '@/api/events';
import type { CapabilitiesResponse } from '@/api/types';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { keys } from '@/queries/keys';
import { offReason, taskCapability, useTaskOff } from '@/queries/system';
import { useFeedback } from '@/stores/feedback';

import { CapabilitiesCard } from '../cards';

jest.mock('@/api/events', () => ({ ...jest.requireActual('@/api/events'), startTask: jest.fn(async () => ({ id: 1 })) }));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const hosted: CapabilitiesResponse = {
  profile: 'hosted',
  capabilities: {
    'core.studio': { enabled: true, label: 'Studio', reason: '' },
    'ai.local': { enabled: false, label: 'AI local (local-ai-agent / Ollama)', reason: 'Bản hosting không có Ollama / local-ai-agent — chọn engine khác (Agent chat).' },
    'media.local_models': { enabled: false, label: 'Model media trên máy', reason: '' },
  },
  tasks: { stage_run: 'ai.local', beat_split: 'media.local_models' },
  warnings: ['config creative.engine: local — bỏ qua ở hosted'],
};

function withCaps(caps: CapabilitiesResponse | undefined, ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  if (caps) qc.setQueryData(keys.capabilities, caps);
  return <QueryClientProvider client={qc}>{ui}</QueryClientProvider>;
}

test('why a feature is off: its reason, a fallback text; "" while loading or on (ADR-0011 layer 4)', () => {
  expect(taskCapability(hosted, 'stage_run')).toBe('ai.local');
  expect(taskCapability(hosted, 'publish')).toBe('core.studio');           // kinds not listed: core.studio
  expect(taskCapability(undefined, 'stage_run')).toBe('core.studio');
  expect(offReason(hosted, 'ai.local')).toMatch(/không có Ollama/);
  expect(offReason(hosted, 'media.local_models')).toBe('Tính năng media.local_models đang tắt ở bản hosted.');
  expect(offReason(hosted, 'core.studio')).toBe('');
  expect(offReason(undefined, 'ai.local')).toBe('');                       // not known yet: show the button
});

function Run({ kind }: { kind: string }) {
  const task = useRunTask();
  const off = useTaskOff(kind);
  return <Pressable testID="go" onPress={() => void task.run(kind, {})}><Text>{off || 'on'}</Text></Pressable>;
}

test('a task whose capability is off is not sent; the reason is shown instead', async () => {
  await render(withCaps(hosted, <Run kind="stage_run" />));
  expect(screen.getByText(/không có Ollama/)).toBeTruthy();
  await fireEvent.press(screen.getByTestId('go'));
  expect(startTask).not.toHaveBeenCalled();
  expect(useFeedback.getState().toasts.at(-1)?.text).toMatch(/không có Ollama/);

  await render(withCaps(hosted, <Run kind="publish" />));
  expect(screen.getByText('on')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('go'));
  await waitFor(() => expect(startTask).toHaveBeenCalledWith('publish', {}));
});

test('Trạng thái lists every feature of the profile, the off ones with their reason, and the startup warnings', async () => {
  await render(withCaps(hosted, <CapabilitiesCard />));
  expect(screen.getByText('Tính năng của bản hosted · 1/3 bật')).toBeTruthy();
  expect(screen.getByText('⚠ config creative.engine: local — bỏ qua ở hosted')).toBeTruthy();
  expect(screen.getByText(/Bản hosting không có Ollama/)).toBeTruthy();
  expect(screen.getByTestId('cap-core.studio')).toBeTruthy();
});
