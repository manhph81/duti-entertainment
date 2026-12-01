import { render, screen } from '@testing-library/react-native';

import type { WorkersStatus } from '@/api/types';

import { WorkersPill } from '../WorkersPill';

let mockData: WorkersStatus | undefined;
jest.mock('@/queries/system', () => ({ useWorkers: () => ({ data: mockData }) }));

const base: WorkersStatus = { queue: 'media-local', online: false, workers: [], updated_at: null, needed: true };

test('Máy local pill: hidden on the studio machine, offline / online on hosting', async () => {
  mockData = { ...base, needed: false };
  await render(<WorkersPill />);
  expect(screen.queryByTestId('workers-pill')).toBeNull();

  mockData = base;
  await render(<WorkersPill />);
  expect(screen.getByText('Máy local: offline')).toBeTruthy();
  expect(screen.getByText(/media_worker --connect/)).toBeTruthy();

  mockData = { ...base, online: true, workers: [{ identity: 'mac-media-1', last_seen: 1 }] };
  await render(<WorkersPill />);
  expect(screen.getByText('Máy local: online (1)')).toBeTruthy();
  expect(screen.getByText('mac-media-1')).toBeTruthy();
});
