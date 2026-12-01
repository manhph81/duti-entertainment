// Sửa tay một bước (U2): Kiểm tra (dry run) → Lưu (xác nhận ảnh hưởng) → toast; Huỷ khi đã sửa thì hỏi.
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { job } from '@/lib/__tests__/fixtures';
import { useFeedback } from '@/stores/feedback';

import { StepEditor } from '../editors/StepEditor';

const mockSave = jest.fn();
jest.mock('@/queries/jobs', () => ({ useSaveStep: () => ({ mutateAsync: mockSave, isPending: false }) }));

const impact = { impact: { draft: true, draft_v: 2, release: 1, reset: [] } };

beforeEach(() => {
  mockSave.mockReset();
  mockSave.mockResolvedValue(impact);
});

/** answer the next confirm dialog */
async function answer(yes: boolean) {
  await waitFor(() => expect(useFeedback.getState().dialog).toBeTruthy());
  useFeedback.getState().answer(yes);
}

test('caption: check is a dry run; save confirms the impact, saves, toasts, closes', async () => {
  const onClose = jest.fn();
  await render(<StepEditor d={job({ captions: '# Cũ' })} stage="package" onClose={onClose} />);
  await fireEvent.changeText(screen.getByTestId('cap-text'), '# Mới');
  await fireEvent.press(screen.getByTestId('se-check'));
  expect(mockSave).toHaveBeenLastCalledWith({ stage: 'package', data: '# Mới', dryRun: true });
  await screen.findByTestId('se-result');

  await fireEvent.press(screen.getByTestId('se-save'));
  await waitFor(() => expect(useFeedback.getState().dialog?.title).toBe('Lưu Caption?'));
  expect(useFeedback.getState().dialog?.text).toBe('Job đã phát hành → mở bản nháp v2 (bản phát hành v1 giữ nguyên).');
  await answer(true);
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(mockSave).toHaveBeenLastCalledWith({ stage: 'package', data: '# Mới' });
  expect(useFeedback.getState().toasts.at(-1)?.text).toBe('Đã lưu Caption. Bước tiếp theo: không còn.');
});

test('cancel: untouched closes at once; edited asks first', async () => {
  const onClose = jest.fn();
  await render(<StepEditor d={job({ captions: '# Cũ' })} stage="package" onClose={onClose} />);
  await fireEvent.press(screen.getByTestId('se-cancel'));
  await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
  await fireEvent.changeText(screen.getByTestId('cap-text'), '# Khác');
  await fireEvent.press(screen.getByTestId('se-cancel'));
  await answer(false);
  expect(onClose).toHaveBeenCalledTimes(1);
  expect(mockSave).not.toHaveBeenCalled();
});
