import { render, screen } from '@testing-library/react-native';

import type { JobCard } from '@/api/types';

import { JobTable } from '../lists';

jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const job = { id: '0001', topic: 'Thức trắng 1 đêm, não mất gì?', view: 'done', stage: null, who: '', done: 9, total: 9, updated: 0 } as unknown as JobCard;

test('JobTable compact (Bảng điều khiển, half-width cards): only the columns the topic has room beside', async () => {
  await render(<JobTable compact jobs={[job]} />);
  expect(screen.getByText('Thức trắng 1 đêm, não mất gì?')).toBeTruthy();
  expect(screen.queryByText('Bước')).toBeNull();
  expect(screen.queryByText('Cập nhật')).toBeNull();
});

test('JobTable full (Hàng đợi): every column', async () => {
  await render(<JobTable jobs={[job]} />);
  expect(screen.getByText('Bước')).toBeTruthy();
  expect(screen.getByText('Cập nhật')).toBeTruthy();
});
