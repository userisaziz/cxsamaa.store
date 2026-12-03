import { describeStatus, formatDuration } from "../src/lib/recordingStatus";

describe("describeStatus", () => {
  it("maps pipeline states to plain labels", () => {
    expect(describeStatus("COMPLETED")).toEqual({ label: "Ready", tone: "done" });
    expect(describeStatus("FAILED").tone).toBe("problem");
    expect(describeStatus("TRANSCRIBING")).toEqual({ label: "Processing", tone: "working" });
  });
});

describe("formatDuration", () => {
  it("formats minutes and seconds", () => {
    expect(formatDuration(125)).toBe("2:05");
    expect(formatDuration(null)).toBe("");
  });
});
