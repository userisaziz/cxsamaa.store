import { base64ToBytes } from "../src/lib/bytes";

describe("base64ToBytes", () => {
  it("decodes known bytes", () => {
    // "RIFF" in base64 is "UklGRg==".
    expect(Array.from(base64ToBytes("UklGRg=="))).toEqual([0x52, 0x49, 0x46, 0x46]);
  });
  it("decodes an empty string to no bytes", () => {
    expect(base64ToBytes("").byteLength).toBe(0);
  });
});
