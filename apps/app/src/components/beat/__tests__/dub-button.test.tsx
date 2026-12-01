// Tách beat → Lồng tiếng truyện (ADR-0059): a song with a video (or from YouTube) has the button that opens /dub with it;
// a song uploaded as a file (no video) has none.
import { fireEvent, render, screen } from '@testing-library/react-native';

import type { BeatItem } from '@/api/types';
import { SEPARATORS } from '@/lib/beat';

import { BeatRow } from '../BeatParts';

const mockPush = jest.fn();
jest.mock('expo-router', () => ({ useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn() }), useLocalSearchParams: () => ({}) }));
jest.mock('@/queries/beat', () => ({ useBeatAct: () => ({ mutate: jest.fn(), isPending: false }) }));
jest.mock('@/queries/system', () => ({ useTaskOff: () => '' }));
jest.mock('@/components/jobs/TaskLogHost', () => ({ useRunTask: () => ({ pending: false, run: jest.fn() }) }));
jest.mock('@/components/media/Media', () => ({ AudioView: () => null, VideoView: () => null, download: jest.fn() }));

const song = (over: Partial<BeatItem>): BeatItem => ({
  id: '20261201-101010-abcd', title: 'Mưa đêm', created_at: '2026-12-01T10:10:10', busy: false, has_source: true, has_beat: true,
  has_video: true, source: { kind: 'youtube', url: 'https://youtu.be/dQw4w9WgXcQ', duration_s: 60 }, ...over,
});

test('a song with its video: Lồng tiếng truyện opens /dub?beat=<id>', async () => {
  await render(<BeatRow it={song({})} seps={SEPARATORS} />);
  await fireEvent.press(screen.getByTestId('beat-dub-20261201-101010-abcd'));
  expect(mockPush).toHaveBeenCalledWith('/dub?beat=20261201-101010-abcd');
});

test('a YouTube song without the video yet still has it (the studio downloads it); a file song has none', async () => {
  await render(<BeatRow it={song({ has_video: false })} seps={SEPARATORS} />);
  expect(screen.getByTestId('beat-dub-20261201-101010-abcd')).toBeTruthy();
  await render(<BeatRow it={song({ has_video: false, source: { kind: 'file', name: 'a.mp3' } })} seps={SEPARATORS} />);
  expect(screen.queryByTestId('beat-dub-20261201-101010-abcd')).toBeNull();
});
