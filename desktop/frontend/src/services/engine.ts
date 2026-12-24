import type { AnalyzerSettings, Health, Packed, Scene, SweepResponse } from "../types/engine";

/** The engine refused the request and said why. The message is written for the user. */
export class EngineError extends Error {}
/** No answer at all: the engine is not running. */
export class EngineOffline extends Error {}

// In development Vite forwards /engine and adds the token. The desktop shell sets both values.
const connection = { url: "/engine", token: "" };

export function connect(url: string, token: string): void {
  connection.url = url;
  connection.token = token;
}

async function send(path: string, body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(connection.url + path, {
      method: body === undefined ? "GET" : "POST",
      headers: {
        "content-type": "application/json",
        ...(connection.token && { "x-spectra-token": connection.token }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new EngineOffline("The engine does not answer.");
  }
  if (response.ok) return response;
  const detail = await response.json().catch(() => null);
  if (detail?.error?.message) throw new EngineError(detail.error.message);
  if (response.status >= 500) throw new EngineOffline("The engine does not answer.");
  throw new EngineError(`The engine refused the request (${response.status}).`);
}

export const post = (path: string, body: object): Promise<Response> => send(path, body);

export function unpack(a: Packed): Float32Array | Float64Array {
  const binary = atob(a.data);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return a.dtype === "f8" ? new Float64Array(bytes.buffer) : new Float32Array(bytes.buffer);
}

export async function health(): Promise<Health> {
  return (await send("/health")).json();
}

type Sweep = { scenes: Scene[]; settings: AnalyzerSettings; sweep: number };

export async function sweep(request: Sweep): Promise<SweepResponse> {
  return (await send("/spectrum/sweep", request)).json();
}

export async function sweepCsv(request: Sweep): Promise<Blob> {
  return (await send("/spectrum/sweep.csv", request)).blob();
}
