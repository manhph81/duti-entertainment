// Native modules that have no JS fallback under Jest.
jest.mock('@react-native-async-storage/async-storage', () =>
  // eslint-disable-next-line @typescript-eslint/no-require-imports -- jest.mock factories cannot use import
  require('@react-native-async-storage/async-storage/jest/async-storage-mock'),
);
jest.mock('expo-secure-store', () => {
  const box = new Map<string, string>();
  return {
    getItemAsync: jest.fn(async (k: string) => box.get(k) ?? null),
    setItemAsync: jest.fn(async (k: string, v: string) => void box.set(k, v)),
    deleteItemAsync: jest.fn(async (k: string) => void box.delete(k)),
  };
});

// Push on a phone (PLAN U4): expo-notifications is a native module; under Jest nobody is asked for permission.
jest.mock('@/lib/push', () => ({ registerPush: jest.fn(async () => null), onPushOpen: jest.fn(() => () => {}) }));

// Native players / picker (PLAN U4): no native module under Jest — a player that does nothing.
jest.mock('expo-video', () => ({
  useVideoPlayer: jest.fn(() => ({ play: jest.fn(), pause: jest.fn() })),
  VideoView: 'VideoView',
}));
jest.mock('expo-audio', () => {
  const player = () => ({ play: jest.fn(), pause: jest.fn(), seekTo: jest.fn(async () => {}), remove: jest.fn(), addListener: jest.fn() });
  return {
    useAudioPlayer: jest.fn(player),
    createAudioPlayer: jest.fn(player),
    useAudioPlayerStatus: jest.fn(() => ({ playing: false, currentTime: 0, duration: 0, didJustFinish: false, isLoaded: false })),
    useAudioRecorder: jest.fn(() => ({ uri: null, currentTime: 0, prepareToRecordAsync: jest.fn(async () => {}), record: jest.fn(), stop: jest.fn(async () => {}) })),
    useAudioRecorderState: jest.fn(() => ({ isRecording: false, durationMillis: 0 })),
    RecordingPresets: { HIGH_QUALITY: {} },
    requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: true })),
    setAudioModeAsync: jest.fn(async () => {}),
  };
});
// saving a studio file on the phone (Media.tsx download): cache file + share sheet
jest.mock('expo-file-system', () => {
  class File {
    name: string;
    uri: string;
    static downloadFileAsync = jest.fn(async (_url: string, f: File) => f);
    constructor(dir: { uri: string }, name: string) { this.name = name; this.uri = `${dir.uri}${name}`; }
  }
  return { File, Paths: { cache: { uri: 'file:///cache/' } } };
});
jest.mock('expo-sharing', () => ({ isAvailableAsync: jest.fn(async () => true), shareAsync: jest.fn(async () => {}) }));
jest.mock('expo-document-picker', () => ({ getDocumentAsync: jest.fn(async () => ({ canceled: true, assets: null })) }));
// WebView (ADR-0045): a plain host component under Jest
jest.mock('react-native-webview', () => ({ WebView: 'WebView' }));
