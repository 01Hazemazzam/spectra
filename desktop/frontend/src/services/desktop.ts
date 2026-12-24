import { invoke, isTauri } from "@tauri-apps/api/core";
import { connect } from "./engine";

/** False in a browser during development, where Vite starts the engine and files are downloads. */
export const inDesktop = isTauri();

/** Start the engine if needed and learn its address, which changes on every start. */
export async function startEngine(restart = false): Promise<void> {
  if (!inDesktop) return;
  const { url, token } = await invoke<{ url: string; token: string }>(restart ? "engine_restart" : "engine_connect");
  connect(url, token);
}

/** Resolves to the full path, to the plain name in a browser, or to null when the user cancels. */
export async function saveFile(name: string, content: Blob): Promise<string | null> {
  if (inDesktop) {
    const bytes = new Uint8Array(await content.arrayBuffer());
    return invoke<string | null>("save_file", bytes, { headers: { "x-file-name": encodeURIComponent(name) } });
  }
  const url = URL.createObjectURL(content);
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  URL.revokeObjectURL(url);
  return name;
}
