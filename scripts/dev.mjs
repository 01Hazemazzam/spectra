// Development only: start the engine on a free port, then Vite with a proxy that adds the token.
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { dirname, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const token = randomBytes(24).toString("hex");
const python = resolve(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const engine = spawn(python, ["-m", "spectra.api", "--parent-pid", String(process.pid)], {
  cwd: root,
  // Experiments made during development stay out of the Documents folder.
  env: { SPECTRA_DATA: resolve(root, "build/dev-data"), ...process.env, SPECTRA_TOKEN: token },
  stdio: ["ignore", "pipe", "inherit"],
});
engine.on("exit", (code) => process.exit(code ?? 1));

createInterface({ input: engine.stdout }).once("line", async (line) => {
  const { port } = JSON.parse(line);
  process.env.SPECTRA_ENGINE_URL = `http://127.0.0.1:${port}`;
  process.env.SPECTRA_TOKEN = token;
  process.chdir(resolve(root, "desktop/frontend"));
  const { createServer } = await import(
    new URL("../desktop/frontend/node_modules/vite/dist/node/index.js", import.meta.url).href
  );
  const server = await createServer();
  await server.listen();
  server.printUrls();
});
