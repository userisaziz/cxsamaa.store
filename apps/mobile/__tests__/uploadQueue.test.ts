import { UploadQueue, backoffMs, type QueueStore } from "../src/lib/uploadQueue";

function memoryStore(): QueueStore & { data: string | null } {
  return {
    data: null,
    async read() {
      return this.data;
    },
    async write(d: string) {
      this.data = d;
    },
  };
}

const clip = { uri: "file:///a.m4a", salespersonId: "sp1", mimeType: "audio/mp4", recordedAt: "2026-01-01T10:00:00Z" };

describe("UploadQueue", () => {
  it("keeps a recording when the upload fails, and retries it later", async () => {
    let now = 1_000;
    const store = memoryStore();
    const q = new UploadQueue(store, () => now);
    await q.add(clip);

    const failing = jest.fn().mockRejectedValue(new Error("Network request failed"));
    const first = await q.drain(failing, true);
    expect(first).toEqual({ uploaded: 0, failed: 1, remaining: 1 });
    const [kept] = await q.list();
    expect(kept.uri).toBe(clip.uri);
    expect(kept.attempts).toBe(1);
    expect(kept.lastError).toBe("Network request failed");

    // Not due yet: backoff is respected without force.
    const ok = jest.fn().mockResolvedValue(undefined);
    expect((await q.drain(ok)).uploaded).toBe(0);
    expect(ok).not.toHaveBeenCalled();

    now += backoffMs(1);
    expect(await q.drain(ok)).toEqual({ uploaded: 1, failed: 0, remaining: 0 });
  });

  it("survives a restart (state lives in the store)", async () => {
    const store = memoryStore();
    await new UploadQueue(store).add(clip);
    const reopened = new UploadQueue(store);
    expect(await reopened.list()).toHaveLength(1);
  });

  it("never uploads the same item twice when drains overlap", async () => {
    const q = new UploadQueue(memoryStore());
    await q.add(clip);
    let release!: () => void;
    const upload = jest.fn(() => new Promise<void>((r) => (release = r)));
    const a = q.drain(upload, true);
    const b = q.drain(upload, true);
    await new Promise<void>((r) => setImmediate(() => r()));
    release();
    await Promise.all([a, b]);
    expect(upload).toHaveBeenCalledTimes(1);
  });

  it("backs off exponentially up to a cap", () => {
    expect(backoffMs(1)).toBe(15_000);
    expect(backoffMs(2)).toBe(30_000);
    expect(backoffMs(20)).toBe(30 * 60_000);
  });

  it("treats a corrupt store as empty instead of crashing", async () => {
    const store = memoryStore();
    store.data = "{not json";
    expect(await new UploadQueue(store).list()).toEqual([]);
  });
});

describe("UploadQueue overlapping drains", () => {
  it("attempts a clip added while another drain is running", async () => {
    const q = new UploadQueue(memoryStore());
    await q.add(clip);
    let release!: () => void;
    const uploaded: string[] = [];
    const upload = jest.fn(async (item: { id: string }) => {
      if (uploaded.length === 0) await new Promise<void>((r) => (release = r));
      uploaded.push(item.id);
    });

    const background = q.drain(upload, true); // periodic retry, in flight
    await new Promise<void>((r) => setImmediate(() => r()));
    const fresh = await q.add({ ...clip, uri: "file:///b.m4a" }); // user pressed End
    const mine = q.drain(upload, true);
    release();
    await Promise.all([background, mine]);

    expect(uploaded).toContain(fresh.id);
    expect(await q.contains(fresh.id)).toBe(false);
    expect(new Set(uploaded).size).toBe(uploaded.length); // nothing uploaded twice
  });
});
