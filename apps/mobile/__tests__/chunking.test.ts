import { planParts, remainingParts } from "../src/lib/chunking";

describe("planParts", () => {
  it("covers the whole range with no gaps or overlaps", () => {
    const parts = planParts(12, 5);
    expect(parts.map((p) => [p.start, p.end])).toEqual([[0, 5], [5, 10], [10, 12]]);
  });
  it("returns no parts for an empty file", () => {
    expect(planParts(0, 5)).toEqual([]);
  });
  it("rejects bad sizes", () => {
    expect(() => planParts(-1, 5)).toThrow(RangeError);
    expect(() => planParts(10, 0)).toThrow(RangeError);
  });
});

describe("remainingParts", () => {
  it("skips parts the server already confirmed", () => {
    const parts = planParts(12, 5);
    expect(remainingParts(parts, new Set([0, 2])).map((p) => p.index)).toEqual([1]);
  });
});
