/** Plain-language status for a recording, from the server's pipeline status. */
export type Tone = "done" | "working" | "problem";

export function describeStatus(status: string): { label: string; tone: Tone } {
  switch (status) {
    case "COMPLETED":
      return { label: "Ready", tone: "done" };
    case "FAILED":
      return { label: "Needs attention", tone: "problem" };
    case "PENDING_UPLOAD":
      return { label: "Upload incomplete", tone: "problem" };
    case "UPLOADED":
      return { label: "Received", tone: "working" };
    default:
      return { label: "Processing", tone: "working" };
  }
}

export function formatDuration(seconds: number | null): string {
  if (seconds == null) return "";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}
