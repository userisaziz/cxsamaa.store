/** Thin client for the mobile enrollment endpoints (apps/api /enrollment). */

export interface EnrollmentStatus {
  salesperson_id: string;
  consent: string | null;
  voiceprint_id: string | null;
  voiceprint_status: string | null;
}

export interface RecordingItem {
  id: string;
  status: string;
  uploaded_at: string;
  recorded_at: string | null;
  duration_seconds: number | null;
  error_message: string | null;
}

export interface RecordingPage {
  items: RecordingItem[];
  total: number;
  page: number;
  total_pages: number;
}

/** Where the API client gets its access token. A string is used as-is. */
export interface TokenSource {
  current(): Promise<string>;
  refresh(): Promise<string>;
}

export class MobileApi {
  constructor(
    private baseUrl: string,
    private token: string | TokenSource,
    // Wrapped so the browser sees window as `this`; a bare fetch reference throws
    // "Illegal invocation" when called as a method of this client.
    private fetcher: typeof fetch = (input, init) => fetch(input, init),
  ) {}

  private send(method: "GET" | "POST", path: string, body: unknown, token: string): Promise<Response> {
    return this.fetcher(`${this.baseUrl}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  }

  private async call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
    const source = this.token;
    let res: Response;
    if (typeof source === "string") {
      res = await this.send(method, path, body, source);
    } else {
      res = await this.send(method, path, body, await source.current());
      // The access token has expired: renew it once and try again.
      if (res.status === 401) {
        res = await this.send(method, path, body, await source.refresh());
      }
    }
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} from ${path}`);
    }
    return (await res.json()) as T;
  }

  /** Development: store one sample through the API when storage is local (no presigned URL). */
  uploadSampleLocal(salespersonId: string, key: string, base64: string) {
    return this.call<{ key: string; bytes: number }>("POST", "/enrollment/samples", {
      salesperson_id: salespersonId,
      key,
      data_base64: base64,
    });
  }
  grantConsent(salespersonId: string) {
    return this.call<EnrollmentStatus>("POST", "/enrollment/consent", { salesperson_id: salespersonId });
  }
  withdrawConsent(salespersonId: string) {
    return this.call<EnrollmentStatus>("POST", "/enrollment/withdraw", { salesperson_id: salespersonId });
  }
  uploadUrl(salespersonId: string) {
    return this.call<{ key: string; upload_url: string; expires_in: number }>(
      "POST",
      "/enrollment/upload-url",
      { salesperson_id: salespersonId, content_type: "audio/wav" },
    );
  }
  complete(salespersonId: string, keys: string[]) {
    return this.call<EnrollmentStatus>("POST", "/enrollment/complete", {
      salesperson_id: salespersonId,
      keys,
    });
  }
  /** The signed-in salesperson's own uploads, newest first. The server limits results to their own. */
  recordings(salespersonId: string, page = 1) {
    return this.call<RecordingPage>("GET", `/recordings?salesperson_id=${salespersonId}&page=${page}&page_size=20`);
  }
  status(salespersonId: string) {
    return this.call<EnrollmentStatus>("GET", `/enrollment/status/${salespersonId}`);
  }
}
