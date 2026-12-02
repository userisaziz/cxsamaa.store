import { newState, uploadResumable } from "../src/lib/upload";
import { submitEnrollment } from "../src/lib/enrollment";
import { MobileApi } from "../src/lib/api";

const bytes = (n: number) => new Uint8Array(Array.from({ length: n }, (_, i) => i % 256));

function okResponse() {
  return new Response(null, { status: 200 });
}

describe("uploadResumable", () => {
  it("sends each part with a Content-Range header", async () => {
    const calls: { range: string; size: number }[] = [];
    const fetcher = async (_url: string, init: RequestInit) => {
      const headers = init.headers as Record<string, string>;
      calls.push({ range: headers["Content-Range"], size: (init.body as Uint8Array).byteLength });
      return okResponse();
    };
    const state = newState("u1", 12);
    await uploadResumable("https://put", bytes(12), state, fetcher, 5);
    expect(calls.map((c) => c.range)).toEqual(["bytes 0-4/12", "bytes 5-9/12", "bytes 10-11/12"]);
    expect(state.confirmed.size).toBe(3);
  });

  it("resumes by sending only unconfirmed parts", async () => {
    const sent: number[] = [];
    const fetcher = async (_u: string, init: RequestInit) => {
      sent.push((init.body as Uint8Array).byteLength);
      return okResponse();
    };
    const state = newState("u2", 12);
    state.confirmed.add(0);
    await uploadResumable("https://put", bytes(12), state, fetcher, 5);
    expect(sent).toEqual([5, 2]);
  });

  it("retries server errors and then gives up", async () => {
    let attempts = 0;
    const fetcher = async () => {
      attempts++;
      return new Response(null, { status: 503 });
    };
    await expect(
      uploadResumable("https://put", bytes(4), newState("u3", 4), fetcher, 4, 3),
    ).rejects.toThrow("Server error HTTP 503");
    expect(attempts).toBe(3);
  });

  it("does not retry client errors", async () => {
    let attempts = 0;
    const fetcher = async () => {
      attempts++;
      return new Response(null, { status: 403 });
    };
    await expect(
      uploadResumable("https://put", bytes(4), newState("u4", 4), fetcher, 4, 3),
    ).rejects.toThrow("HTTP 403");
    expect(attempts).toBe(1);
  });

  it("refuses a body that does not match the planned size", async () => {
    await expect(
      uploadResumable("https://put", bytes(3), newState("u5", 4), async () => okResponse()),
    ).rejects.toThrow("does not match");
  });
});

describe("submitEnrollment", () => {
  it("needs exactly five samples", async () => {
    const api = new MobileApi("http://x", "t", async () => okResponse());
    await expect(submitEnrollment(api, "sp", [{ bytes: bytes(2) }], async () => okResponse())).rejects.toThrow(
      "exactly 5",
    );
  });

  it("uploads each sample then completes with the keys", async () => {
    const seen: string[] = [];
    const apiFetch = async (url: string, init: RequestInit) => {
      seen.push(`${init.method} ${url}`);
      if (url.endsWith("/enrollment/upload-url")) {
        return new Response(JSON.stringify({ key: "enrollment/sp/x.wav", upload_url: "https://put", expires_in: 900 }), { status: 200 });
      }
      return new Response(JSON.stringify({ salesperson_id: "sp", consent: "granted", voiceprint_id: null, voiceprint_status: "pending" }), { status: 202 });
    };
    const api = new MobileApi("http://api", "t", apiFetch as typeof fetch);
    const samples = Array.from({ length: 5 }, () => ({ bytes: bytes(8) }));
    const keys = await submitEnrollment(api, "sp", samples, async () => okResponse());
    expect(keys).toHaveLength(5);
    expect(seen.filter((s) => s.endsWith("/enrollment/complete"))).toHaveLength(1);
    expect(seen.filter((s) => s.endsWith("/enrollment/upload-url"))).toHaveLength(5);
  });
});
