/** Thin client for the mobile enrollment endpoints (apps/api /enrollment). */

export interface EnrollmentStatus {
  salesperson_id: string;
  consent: string | null;
  voiceprint_id: string | null;
  voiceprint_status: string | null;
}

export class MobileApi {
  constructor(
    private baseUrl: string,
    private token: string,
    private fetcher: typeof fetch = fetch,
  ) {}

  private async call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
    const res = await this.fetcher(`${this.baseUrl}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${this.token}`,
        "Content-Type": "application/json",
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} from ${path}`);
    }
    return (await res.json()) as T;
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
  status(salespersonId: string) {
    return this.call<EnrollmentStatus>("GET", `/enrollment/status/${salespersonId}`);
  }
}
