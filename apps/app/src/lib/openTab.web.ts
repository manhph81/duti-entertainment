// Web: a tab opened on the click itself (no popup blocker), pointed at the URL once the API answers.
export interface PendingTab {
  go: (url: string) => void;
  close: () => void;
}

export function openPendingTab(): PendingTab {
  const tab = globalThis.open?.('about:blank', '_blank') ?? null;
  return {
    go: (url) => {
      if (tab) {
        tab.opener = null;
        tab.location.href = url;
      } else globalThis.location?.assign(url);
    },
    close: () => tab?.close(),
  };
}
