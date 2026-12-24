// Drives the built program through WebView2's debugging port and checks its whole life cycle.
//   node desktop/tests/window.mjs [path to SPECTRA.exe] [folder for screenshots]
import { execFileSync, spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const program = resolve(process.argv[2] ?? join(here, "../src-tauri/target/release/spectra.exe"));
const pictures = process.argv[3];
const PORT = 9333;
const profile = mkdtempSync(join(tmpdir(), "spectra-test-")); // not the settings of the real program
const data = mkdtempSync(join(tmpdir(), "spectra-data-")); // not the experiments of the real program
process.on("exit", () => {
  for (const folder of [profile, data])
    try {
      rmSync(folder, { recursive: true, force: true, maxRetries: 20, retryDelay: 200 });
    } catch (e) {
      console.log(`note  ${folder} is still in use and was not removed (${e.code})`);
    }
});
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
      SPECTRA_DATA: data,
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

/** Fill in the save dialog of Windows with window messages: no keyboard, no mouse, no change of focus. */
function answerDialog(pid, path) {
  const script = `
    Add-Type @"
      using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
      public static class Dialog {
        delegate bool Visit(IntPtr w, IntPtr p);
        [DllImport("user32")] static extern bool EnumWindows(Visit f, IntPtr p);
        [DllImport("user32")] static extern bool EnumChildWindows(IntPtr w, Visit f, IntPtr p);
        [DllImport("user32")] static extern uint GetWindowThreadProcessId(IntPtr w, out uint pid);
        [DllImport("user32")] static extern bool IsWindowVisible(IntPtr w);
        [DllImport("user32")] static extern int GetDlgCtrlID(IntPtr w);
        [DllImport("user32", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr w, StringBuilder s, int n);
        [DllImport("user32", CharSet = CharSet.Unicode)] static extern IntPtr SendMessage(IntPtr w, int m, IntPtr a, StringBuilder s);
        [DllImport("user32", CharSet = CharSet.Unicode)] static extern IntPtr SendMessage(IntPtr w, int m, IntPtr a, string s);
        [DllImport("user32")] static extern bool PostMessage(IntPtr w, int m, IntPtr a, IntPtr b);
        static string Class(IntPtr w) { var s = new StringBuilder(64); GetClassName(w, s, 64); return s.ToString(); }
        static IntPtr Child(IntPtr w, string kind, int id) {
          var found = IntPtr.Zero;
          EnumChildWindows(w, (c, p) => { if (Class(c) == kind && GetDlgCtrlID(c) == id && IsWindowVisible(c)) found = c; return found == IntPtr.Zero; }, IntPtr.Zero);
          return found;
        }
        public static string Answer(uint pid, string path) {
          string offered = null;
          EnumWindows((w, p) => {
            uint owner; GetWindowThreadProcessId(w, out owner);
            if (owner != pid || Class(w) != "#32770" || !IsWindowVisible(w)) return true;
            IntPtr name = Child(w, "Edit", 1001), save = Child(w, "Button", 1);
            if (name == IntPtr.Zero || save == IntPtr.Zero) return true;
            var text = new StringBuilder(512); SendMessage(name, 0x0D, (IntPtr)512, text);
            if (text.Length == 0) return true; // still opening
            SendMessage(name, 0x0C, IntPtr.Zero, path);
            PostMessage(save, 0xF5, IntPtr.Zero, IntPtr.Zero);
            offered = text.ToString();
            return false;
          }, IntPtr.Zero);
          return offered;
        }
      }
"@
    for ($i = 0; $i -lt 80; $i++) {
      Start-Sleep -Milliseconds 250
      $offered = [Dialog]::Answer(${pid}, '${path}')
      if ($offered) { $offered; exit 0 }
    }
    exit 1`;
  const file = join(data, "dialog.ps1");
  writeFileSync(file, script);
  return execFileSync("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", file], { encoding: "utf8" }).trim();
}

/** What the cross in the corner does. The program also owns hidden windows, so the title decides. */
function closeWindow(pid) {
  const script = `
    Add-Type -Namespace W -Name U -MemberDefinition '
      [DllImport("user32", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string kind, string title);
      [DllImport("user32")] public static extern uint GetWindowThreadProcessId(IntPtr w, out uint pid);
      [DllImport("user32")] public static extern bool PostMessage(IntPtr w, int m, IntPtr a, IntPtr b);'
    $w = [W.U]::FindWindow([NullString]::Value, 'SPECTRA'); $owner = 0
    [void][W.U]::GetWindowThreadProcessId($w, [ref]$owner)
    if ($owner -ne ${pid}) { throw "Another program has a window with this title ($owner)" }
    [void][W.U]::PostMessage($w, 0x10, 0, 0)`;
  const file = join(data, "close.ps1");
  writeFileSync(file, script);
  execFileSync("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", file]);
}

const status = `document.querySelector("[role=status]").innerText`;
const sweep = `Number(/sweep (\\d+)/.exec(document.querySelector("[data-state]").innerText)?.[1] ?? 0)`;
const activity = `document.querySelector("[data-state]").innerText`;
const click = (text) => `[...document.querySelectorAll("button")].find((b) => b.innerText.trim() === ${JSON.stringify(text)}).click()`;
const passed = (text) => console.log(`ok    ${text}`);
const started = [];

try {
  let w = await open();
  started.push(w.app);
  const t0 = Date.now();
  await until("the engine connects", () => w.run(`${status}.includes("connected")`), 180);
  passed(`window and engine start (${((Date.now() - t0) / 1000).toFixed(1)} s after the page)`);

  const names = await w.run(`[...document.querySelectorAll("nav button")].map((b) => b.innerText.trim())`);
  if (names.length !== 13) throw new Error(`${names.length} workspaces instead of 13`);
  for (const name of names) {
    await w.run(click(name));
    await until(`${name} is ready`, () => w.run(`${activity} !== "Halted" && !/Waiting|Computing$|^$/.test(${activity}) && document.querySelector("main").innerText.length > 40`), 40);
    await sleep(700);
    const alert = await w.run(`document.querySelector("main [role=alert]")?.innerText ?? ""`);
    if (alert) throw new Error(`${name}: ${alert}`);
    await w.picture(name.toLowerCase().replaceAll(" ", "-"));
  }
  if (w.problems.length) throw new Error(`Errors in the page: ${w.problems.join(" | ")}`);
  passed("all 13 workspaces open without an error");

  await w.run(click("Performance Laboratory"));
  await until("the examples", () => w.run(`document.querySelector("select[aria-label=Example]")?.options.length > 3`));
  await w.run(`(() => { const s = document.querySelector("select[aria-label=Example]"); s.value = "energy"; s.dispatchEvent(new Event("change", { bubbles: true })); })()`);
  await sleep(300);
  await w.run(click("Run"));
  await until("the study ends", () => w.run(`${activity}.startsWith("Finished")`), 180);
  await w.run(click("Save"));
  await until("the study is saved", () => w.run(`document.querySelector("header").innerText.includes("Energy detection")`));
  await w.run(click("Experiments"));
  const entry = `document.querySelector("section[aria-label='Stored experiments'] li button")`;
  await until("the stored experiment", () => w.run(`!!${entry}`));
  await w.run(`${entry}.click()`);
  await until("the report button", () => w.run(`[...document.querySelectorAll("button")].some((b) => b.innerText === "PDF report" && !b.disabled)`));
  for (const [button, ending, start] of [["PDF report", "pdf", "%PDF-"], ["Results CSV", "csv", ""], ["JSON", "json", "{"]]) {
    const path = join(data, `export.${ending}`);
    await w.run(click(button));
    const offered = answerDialog(w.app.pid, path);
    await until(`${ending} is written`, () => existsSync(path) && readFileSync(path).length > 500);
    if (!readFileSync(path, "latin1").startsWith(start)) throw new Error(`${path} is not a ${ending} file`);
    if (!offered.startsWith("Energy-detection")) throw new Error(`The dialog offered the name "${offered}"`);
  }
  await w.picture("experiment");
  passed("a study runs, is stored, and is saved as PDF, CSV and JSON through the Windows dialog");

  await w.run(click("Spectrum Analyzer"));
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
  await until("the engine is back", () => w.run(`${status}.includes("connected")`), 180);
  const before = await w.run(sweep);
  await until("sweeps go on", () => w.run(`${sweep} > ${before} + 5`));
  passed("a crashed engine is reported, restarted, and sweeps go on");

  let left = engines(w.app.pid);
  const closing = Date.now();
  closeWindow(w.app.pid);
  await until("the program ends", () => w.app.exitCode !== null, 15);
  if (left.length === 0 || left.some(running)) throw new Error(`Engine still running after closing: ${left}`);
  passed(`closing the window ends the engine (${((Date.now() - closing) / 1000).toFixed(1)} s)`);

  w = await open();
  started.push(w.app);
  await until("the engine connects", () => w.run(`${status}.includes("connected")`), 180);
  const job = await w.run(`(async () => {
    const { url, token } = await window.__TAURI_INTERNALS__.invoke("engine_connect");
    const spec = { scheme: "qpsk", ebn0_db: [11, 12, 13], min_errors: 1e6, max_bits: 1e9 }; // runs for minutes
    const r = await fetch(url + "/jobs", { method: "POST", headers: { "x-spectra-token": token, "content-type": "application/json" }, body: JSON.stringify({ kind: "ber", cases: [{ label: "long", spec }] }) });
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
