/** Split a byte length into contiguous parts, for resumable multi-part upload. */

export interface Part {
  index: number;
  start: number;
  end: number; // exclusive
}

export const DEFAULT_PART_BYTES = 5 * 1024 * 1024; // 5 MiB

export function planParts(totalBytes: number, partBytes = DEFAULT_PART_BYTES): Part[] {
  if (!Number.isInteger(totalBytes) || totalBytes < 0) {
    throw new RangeError("totalBytes must be a non-negative integer");
  }
  if (!Number.isInteger(partBytes) || partBytes <= 0) {
    throw new RangeError("partBytes must be a positive integer");
  }
  const parts: Part[] = [];
  for (let start = 0, index = 0; start < totalBytes; start += partBytes, index++) {
    parts.push({ index, start, end: Math.min(start + partBytes, totalBytes) });
  }
  return parts;
}

/** Parts still to send, given the indexes already confirmed by the server. */
export function remainingParts(parts: Part[], done: ReadonlySet<number>): Part[] {
  return parts.filter((p) => !done.has(p.index));
}
