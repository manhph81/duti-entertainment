// Nhân vật (/characters) is the AI-image characters of shorts; the cartoon characters (puppets) and their voices live on
// /anim?tab=nhan-vat — the page says so and links there (job 0008 read Truffle's puppet voice, 2026-12-07).
import { fireEvent, render, screen } from '@testing-library/react-native';

import Characters from '../../../../app/characters/index';

const mockPush = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn(), canGoBack: () => false, setParams: jest.fn() }),
  useLocalSearchParams: () => ({}),
}));
jest.mock('@/queries/library', () => ({ useCharacters: () => ({ isPending: false, data: [], error: null, refetch: jest.fn() }) }));
jest.mock('@/queries/characters', () => ({ useCreateCharacter: () => ({ mutate: jest.fn(), isPending: false }) }));

test('Nhân vật: a note that cartoon character voices are set on Làm hoạt hình 2D → Nhân vật, with a link there', async () => {
  await render(<Characters />);
  expect(screen.getByTestId('puppet-voice-note')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('open-puppets'));
  expect(mockPush).toHaveBeenCalledWith('/anim?tab=nhan-vat');
});
