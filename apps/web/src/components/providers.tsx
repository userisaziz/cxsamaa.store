"use client";

import { useState } from "react";
import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { toast } from "sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

/**
 * Surface every failed load. Without this a page whose request failed showed
 * its empty state ("No recordings") and the user could not tell the API was down.
 * 401s are handled by the API client (refresh, then sign-out), so they are skipped.
 */
function reportQueryError(error: unknown) {
  const status = (error as { status?: number } | null)?.status;
  if (status === 401) return;
  const detail = error instanceof Error ? error.message : "Unknown error";
  toast.error("Could not load data", {
    id: `query-error-${detail}`, // de-duplicate bursts of the same failure
    description: detail,
  });
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({ onError: reportQueryError }),
        defaultOptions: {
          queries: {
            staleTime: 30 * 1000,
            retry: 1,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>{children}</TooltipProvider>
    </QueryClientProvider>
  );
}
