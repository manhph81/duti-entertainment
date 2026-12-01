// Web: the browser's own players (seekable — the API serves HTTP ranges). iOS / Android: Media.tsx.
/** landscape: a 16:9 video (karaoke), else a 9:16 Short */
export function VideoView({ src, autoPlay, testID, landscape }: { src: string; autoPlay?: boolean; testID?: string; landscape?: boolean }) {
  return (
    <video data-testid={testID} src={src} controls autoPlay={autoPlay} playsInline preload={landscape ? 'none' : 'metadata'}
      style={landscape ? { width: '100%', maxHeight: 256, borderRadius: 8, background: '#000', display: 'block' }
        : { maxHeight: '60vh', aspectRatio: '9 / 16', borderRadius: 8, background: '#000', margin: '0 auto', display: 'block' }} />
  );
}

export function AudioView({ src, testID }: { src: string; testID?: string }) {
  return <audio data-testid={testID} src={src} controls preload="none" style={{ width: '100%', height: 36 }} />;
}

/** Save a file of the gateway (final.mp4…) under a chosen name. */
export function download(src: string, name: string): void {
  const a = document.createElement('a');
  a.href = src;
  a.download = name;
  a.click();
}

/** Open a file of the gateway in a new tab (contact sheet). */
export function openFile(src: string): void {
  globalThis.open?.(src, '_blank', 'noopener');
}
