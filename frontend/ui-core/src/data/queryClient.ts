import { QueryClient } from "@tanstack/react-query";

import { asApiError } from "./errors";

/**
 * VisionSet's cache policy.
 *
 * `retry` skips a refused credential: it is not a transient failure, and retrying
 * one is three more requests with a credential already known to be bad. A stale
 * analytics token or cursor is refused every time, and each try reads the whole scope.
 * `staleTime` is short and `refetchOnWindowFocus` is on because the kernel is a
 * single-writer store a refetch is cheap against, and staleness is the more
 * expensive mistake — two tabs on one workspace must not disagree about a batch's
 * state.
 */
export function visionSetQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (attempt, error) => !asApiError(error).isUnauthorized && asApiError(error).code !== "ANALYTICS_SELECTION_STALE" && attempt < 2,
        staleTime: 5_000,
        refetchOnWindowFocus: true,
      },
    },
  });
}
