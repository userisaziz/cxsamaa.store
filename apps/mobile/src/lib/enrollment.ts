/** Guided enrollment: a fixed number of short samples, each uploaded before completion. */
import { MobileApi } from "./api";
import { bytesToBase64 } from "./bytes";
import { newState, uploadResumable, type Fetcher } from "./upload";

export const REQUIRED_SAMPLES = 5;

export interface Sample {
  bytes: Uint8Array;
}

/** Upload every sample to its own key, then ask the server to compute the voiceprint. */
export async function submitEnrollment(
  api: MobileApi,
  salespersonId: string,
  samples: Sample[],
  fetcher: Fetcher,
): Promise<string[]> {
  if (samples.length !== REQUIRED_SAMPLES) {
    throw new Error(`Record exactly ${REQUIRED_SAMPLES} samples`);
  }
  const keys: string[] = [];
  for (let i = 0; i < samples.length; i++) {
    const { key, upload_url } = await api.uploadUrl(salespersonId);
    if (upload_url.startsWith("http")) {
      // Cloud storage: ranged PUT straight to the presigned URL.
      const state = newState(`${salespersonId}-${i}`, samples[i].bytes.byteLength);
      await uploadResumable(upload_url, samples[i].bytes, state, fetcher);
    } else {
      // Development storage has no URL; the API stores the sample itself.
      await api.uploadSampleLocal(salespersonId, key, bytesToBase64(samples[i].bytes));
    }
    keys.push(key);
  }
  await api.complete(salespersonId, keys);
  return keys;
}
