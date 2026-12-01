// Web: no device token — the browser holds the studio_token cookie (httponly), the app never sees it.
export async function readDeviceToken(): Promise<string | null> {
  return null;
}

export async function saveDeviceToken(_token: string): Promise<void> {
  throw new Error('Thiết bị chỉ ghép được trên app iOS / Android');
}

export async function forgetDeviceToken(): Promise<void> {}

export async function readSavedGateway(): Promise<string | null> {
  return null;
}

export async function saveGateway(_url: string): Promise<void> {}

export async function forgetGateway(): Promise<void> {}
