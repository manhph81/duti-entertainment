import { QueryClient } from '@tanstack/react-query';

import { ApiError } from '@/api/client';

/** One QueryClient for the app; tests make a fresh one each (retry off). */
export function makeQueryClient(opts: { test?: boolean } = {}): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 2_000,
        gcTime: 5 * 60_000,
        refetchOnWindowFocus: true,
        // a 4xx will not get better by asking again; the gateway down (0) / 5xx: twice
        retry: opts.test ? false : (n, e) => !(e instanceof ApiError && e.status >= 400 && e.status < 500) && n < 2,
        // no data fetched while pages are rendered at build time (SSG): queries only run in the client
        enabled: typeof window !== 'undefined',
      },
      mutations: { retry: false },
    },
  });
}
