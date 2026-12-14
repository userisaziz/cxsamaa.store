"use client";

import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Inline error state for a failed query, with a retry. */
export function QueryError({
  error,
  onRetry,
  what = "data",
}: {
  error: unknown;
  onRetry?: () => void;
  what?: string;
}) {
  const detail = error instanceof Error ? error.message : "Unknown error";
  return (
    <div role="alert" className="flex flex-col items-center gap-3 py-10 text-center">
      <AlertTriangle className="h-6 w-6 text-destructive" aria-hidden />
      <div>
        <p className="font-medium">Could not load {what}</p>
        <p className="text-sm text-muted-foreground">{detail}</p>
      </div>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}
