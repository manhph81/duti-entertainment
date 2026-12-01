import { fireEvent, render, screen } from '@testing-library/react-native';
import { Text } from 'react-native';

import { cellClass } from '../columns';
import { DataTable } from '../DataTable';
import { Pagination } from '../Pagination';
import { clientPage, pageSizeOf, pageWindow } from '../paging';

test('pageSizeOf keeps only 25 / 50 / 100 (default 50, like VideosView)', () => {
  expect(pageSizeOf('25')).toBe(25);
  expect(pageSizeOf(100)).toBe(100);
  expect(pageSizeOf('7')).toBe(50);
  expect(pageSizeOf(undefined)).toBe(50);
});

test('clientPage: same shape as the server page, page clamped', () => {
  const items = Array.from({ length: 120 }, (_, i) => i);
  expect(clientPage(items, 2, 50)).toMatchObject({ page: 2, pages: 3, size: 50, total: 120, items: items.slice(50, 100) });
  expect(clientPage(items, 99, 50).page).toBe(3);
  expect(clientPage([], 1, 25)).toMatchObject({ page: 1, pages: 1, total: 0, items: [] });
});

test('pageWindow: first, last, current ±1 with gaps', () => {
  expect(pageWindow(1, 1)).toEqual([1]);
  expect(pageWindow(5, 20)).toEqual([1, null, 4, 5, 6, null, 20]);
  expect(pageWindow(2, 4)).toEqual([1, 2, 3, 4]);
});

test('Pagination: pages, size and disabled ends', async () => {
  const onPage = jest.fn();
  const onSize = jest.fn();
  await render(<Pagination page={1} pages={3} size={50} total={120} onPage={onPage} onSize={onSize} />);
  expect(screen.getByText('120 mục')).toBeTruthy();
  await fireEvent.press(screen.getByLabelText('Trang 3'));
  await fireEvent.press(screen.getByLabelText('Trang trước'));      // disabled on page 1
  await fireEvent.press(screen.getByLabelText('25 mục mỗi trang'));
  expect(onPage.mock.calls).toEqual([[3]]);
  expect(onSize).toHaveBeenCalledWith(25);
});

test('Pagination: nothing when one page and no size choice', async () => {
  await render(<Pagination page={1} pages={1} size={50} total={3} onPage={jest.fn()} />);
  expect(screen.queryByText('3 mục')).toBeNull();
});

test('DataTable: empty state instead of an empty table', async () => {
  await render(
    <DataTable columns={[{ key: 'a', title: 'A', render: (r: { a: string }) => <Text>{r.a}</Text> }]}
      rows={[]} rowKey={(r) => r.a} empty={<Text>Chưa có gì</Text>} />,
  );
  expect(screen.getByText('Chưa có gì')).toBeTruthy();
  expect(screen.queryByTestId('data-table')).toBeNull();
});

test('web table cells: flexible by default, secondary columns hidden on a phone', () => {
  const render = () => null;
  expect(cellClass({ key: 'a', title: 'A', render })).toBe('min-w-0 flex-1');
  expect(cellClass({ key: 'b', title: 'B', className: 'w-20', secondary: true, render })).toBe('w-20 hidden md:flex');
});
