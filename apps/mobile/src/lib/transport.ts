/** The fetch used for presigned PUTs. Kept separate so it can be swapped in tests. */
export function fetchFor(): (url: string, init: RequestInit) => Promise<Response> {
  return (url, init) => fetch(url, init);
}
