// Web: no push (the browser tab has the live status); the app on a phone uses push.native.ts.
export async function registerPush(): Promise<string | null> {
  return null;
}

/** open the screen a notification points at; → unsubscribe */
export function onPushOpen(_go: (url: string) => void): () => void {
  return () => {};
}
