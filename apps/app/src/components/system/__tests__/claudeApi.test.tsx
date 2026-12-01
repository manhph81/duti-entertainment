import { fireEvent, render, screen } from '@testing-library/react-native';

import type { ClaudeApiStatus } from '@/api/types';
import { claudeApiBody, claudeApiError, usd } from '@/lib/system';
import { useFeedback } from '@/stores/feedback';

import { ClaudeApiCard } from '../ClaudeApiCard';

const mockMutate = jest.fn();
let mockData: ClaudeApiStatus;

jest.mock('@/queries/system', () => ({
  useClaudeApi: () => ({ data: mockData, error: null }),
  useSetClaudeApi: () => ({ mutate: mockMutate, isPending: false }),
}));

beforeEach(() => {
  mockMutate.mockReset();
  mockData = {
    enabled: false, key_set: false, sdk: true, daily_budget_usd: 2, monthly_budget_usd: 20, spent_today_usd: 0.123,
    spent_month_usd: 4.5, left_today_usd: 1.877, left_month_usd: 15.5, default_model: 'opus',
    models: { opus: 'claude-opus-5-5', sonnet: 'claude-sonnet-5-5' }, cli_first: false, set_by: null, set_at: null,
  };
});

test('Claude API: budget form checked like the server, body sent as numbers', () => {
  expect(claudeApiError({ enabled: true, daily: '0', monthly: '5' })).toMatch(/lớn hơn 0/);
  expect(claudeApiError({ enabled: true, daily: '', monthly: '5' })).toMatch(/lớn hơn 0/);
  expect(claudeApiError({ enabled: true, daily: '9', monthly: '5' })).toMatch(/ngày không được lớn hơn trần tháng/);
  expect(claudeApiError({ enabled: true, daily: '20000', monthly: '20000' })).toMatch(/tối đa/);
  expect(claudeApiError({ enabled: true, daily: '1,5', monthly: '10' })).toBeNull();
  expect(claudeApiBody({ enabled: true, daily: '1,5', monthly: '10' })).toEqual({ enabled: true, daily_budget_usd: 1.5, monthly_budget_usd: 10 });
  expect(usd(0.123)).toBe('$0.123');
  expect(usd(4.5)).toBe('$4.50');
});

test('Claude API card: spent, missing key warning, turn on with a budget', async () => {
  await render(<ClaudeApiCard />);
  expect(screen.getByText(/Hôm nay \$0\.123 \/ \$2\.00 · tháng này \$4\.50 \/ \$20\.00/)).toBeTruthy();
  expect(screen.getByTestId('claude-api-nokey')).toBeTruthy();
  expect(screen.queryByTestId('claude-api-cli')).toBeNull();

  await fireEvent.changeText(screen.getByTestId('claude-api-daily'), '30');           // day above month
  expect(screen.getByTestId('claude-api-error')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('claude-api-save'));
  expect(mockMutate).not.toHaveBeenCalled();
  expect(useFeedback.getState().toasts.at(-1)?.text).toMatch(/ngày không được lớn hơn/);

  await fireEvent.changeText(screen.getByTestId('claude-api-daily'), '1.5');
  await fireEvent.press(screen.getByTestId('claude-api-enabled'));
  await fireEvent.press(screen.getByTestId('claude-api-save'));
  expect(mockMutate.mock.calls[0][0]).toEqual({ enabled: true, daily_budget_usd: 1.5, monthly_budget_usd: 20 });
});

test('Claude API card: on a machine with Claude CLI the API is not used', async () => {
  mockData = { ...mockData, cli_first: true, key_set: true };
  await render(<ClaudeApiCard />);
  expect(screen.getByTestId('claude-api-cli')).toBeTruthy();
  expect(screen.queryByTestId('claude-api-nokey')).toBeNull();
});
