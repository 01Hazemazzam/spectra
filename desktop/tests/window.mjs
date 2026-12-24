// Drives the built program through WebView2's debugging port and checks its whole life cycle.
//   node desktop/tests/window.mjs [path to SPECTRA.exe] [folder for screenshots]
import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const program = resolve(process.argv[2] ?? join(here, "../src-tauri/target/release/spectra.exe"));
const pictures = process.argv[3];
const PORT = 9333;
const profile = mkdtempSync(join(tmpdir(), "spectra-test-")); // not the settings of the real program
process.on("exit", () => rmSync(profile, { recursive: true, force: true, maxRetries: 20, retryDelay: 200 }));
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

async function until(what, check, seconds = 30) {
  const end = Date.now() + seconds * 1000;
  let last;
  while (Date.now() < end) {
    try {
      const value = await check();
      if (value) return value;
      last = value;
    } catch (e) {
      last = e.message;
    }
    await sleep(200);
  }
  throw new Error(`Timed out: ${what} (last: ${JSON.stringify(last)})`);
}

/**
 * All running processes below this one: [{ pid, name }]. Windows gives the number of an ended process
 * to a new one, so an old system process can seem to be a child. A real child is younger than its parent.
 */
function family(root) {
  const script =
    "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,@{n='Born';e={$_.CreationDate.Ticks / 1e4}} | ConvertTo-Json -Compress";
  const all = JSON.parse(execFileSync("powershell", ["-NoProfile", "-Command", script], { maxBuffer: 2 ** 26 }));
  const found = [];
  const visit = (parent) => {
    for (const p of all.filter((p) => p.ParentProcessId === parent.ProcessId && p.Born >= parent.Born)) {
      found.push({ pid: p.ProcessId, name: p.Name });
      visit(p);
    }
  };
  const top = all.find((p) => p.ProcessId === root);
  if (top) visit(top);
  return found;
}
const engines = (pid) => family(pid).filter((p) => p.name === "spectra-engine.exe").map((p) => p.pid);
const running = (pid) => {
  try {
    return process.kill(pid, 0);
  } catch {
    return false;
  }
};

async function open() {
  const app = spawn(program, [], {
    env: {
      ...process.env,
      WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-port=${PORT}`,
      WEBVIEW2_USER_DATA_FOLDER: profile,
    },
    stdio: "ignore",
  });
  const target = await until("the window opens", async () => {
    const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
    return list.find((t) => t.type === "page" && t.url.includes("tauri.localhost"));
  });
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((done, fail) => Object.assign(socket, { onopen: done, onerror: fail }));
  let id = 0;
  const waiting = new Map();
  const problems = [];
  socket.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) waiting.get(m.id)?.(m);
    if (m.method === "Runtime.exceptionThrown") problems.push(m.params.exceptionDetails.exception?.description);
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error") problems.push(m.params.entry.text);
  };
  const send = (method, params = {}) =>
    new Promise((done, fail) => {
      waiting.set(++id, (m) => (m.error ? fail(new Error(m.error.message)) : done(m.result)));
      socket.send(JSON.stringify({ id, method, params }));
    });
  await send("Runtime.enable");
  await send("Log.enable");
  const run = async (expression) => {
    const { result, exceptionDetails } = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
    return result.value;
  };
  const picture = async (name) => {
    if (!pictures) return;
    const { data } = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(pictures, `${name}.png`), Buffer.from(data, "base64"));
  };
  return { app, run, picture, problems };
}

const status = `document.querySelector("[role=status]").innerText`;
const sweep = `Number(document.querySelector("header .reading").innerText)`;
const click = (text) => `[...document.querySelectorAll("button")].find((b) => b.innerText === ${JSON.stringify(text)}).click()`;
const passed = (text) => console.log(`ok    ${text}`);
const started = [];

try {
  let w = await open();
  started.push(w.app);
  const t0 = Date.now();
  await until("the engine connects", () => w.run(`${status}.includes("connected")`), 90);
  passed(`window and engine start (${((Date.now() - t0) / 1000).toFixed(1)} s after the page)`);
  await until("ten sweeps", () => w.run(`${sweep} > 10`));
  const points = await w.run(`document.querySelector('[data-plot="spectrum"]').data[0].x.length`);
  if (!(points > 100)) throw new Error(`Only ${points} points in the spectrum`);
  passed(`the spectrum is live (${points} points)`);
  await w.picture("desktop");
  if (w.problems.length) throw new Error(`Errors in the page: ${w.problems.join(" | ")}`);
  passed("no errors in the page");

  const first = engines(w.app.pid);
  first.forEach((pid) => process.kill(pid));
  await until("the failure is shown", () => w.run(`${status}.includes("offline")`));
  await w.picture("offline");
  await w.run(click("Restart engine"));
  await until("the engine is back", () => w.run(`${status}.includes("connected")`), 90);
  const before = await w.run(sweep);
  await until("sweeps go on", () => w.run(`${sweep} > ${before} + 5`));
  passed("a crashed engine is reported, restarted, and sweeps go on");

  let left = engines(w.app.pid);
  const closing = Date.now();
  execFileSync("powershell", ["-NoProfile", "-Command", `(Get-Process -Id ${w.app.pid}).CloseMainWindow()`]);
  await until("the program ends", () => w.app.exitCode !== null, 10);
  if (left.length === 0 || left.some(running)) throw new Error(`Engine still running after closing: ${left}`);
  passed(`closing the window ends the engine (${((Date.now() - closing) / 1000).toFixed(1)} s)`);

  w = await open();
  started.push(w.app);
  await until("the engine connects", () => w.run(`${status}.includes("connected")`), 90);
  const job = await w.run(`(async () => {
    const { url, token } = await window.__TAURI_INTERNALS__.invoke("engine_connect");
    const spec = { scheme: "qpsk", ebn0_db: [11, 12, 13], min_errors: 1e6, max_bits: 1e9 }; // runs for minutes
    const r = await fetch(url + "/jobs", { method: "POST", headers: { "x-spectra-token": token, "content-type": "application/json" }, body: JSON.stringify({ kind: "ber", spec }) });
    return r.status + " " + (await r.text()).slice(0, 300);
  })()`);
  if (!job.startsWith("2")) throw new Error(`The study did not start: ${job}`);
  left = await until("worker processes", () => {
    const list = engines(w.app.pid);
    return list.length > 1 && list;
  });
  w.app.kill();
  await until("all engine processes end", () => !left.some(running), 15);
  passed(`killing the program during a study leaves none of its ${left.length} engine processes`);
} catch (e) {
  console.error(`FAIL  ${e.message}`);
  for (const app of started) {
    if (app.exitCode !== null || app.signalCode !== null) continue; // its number may belong to another program now
    for (const pid of engines(app.pid)) process.kill(pid);
    app.kill();
  }
  process.exit(1);
}
