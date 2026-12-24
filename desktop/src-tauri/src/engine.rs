//! The calculation engine: a separate program, started with the window and stopped with it.

use std::fs::{self, File};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{Ipv4Addr, TcpStream};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Mutex, MutexGuard, PoisonError, mpsc};
use std::thread;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager, State};

const CREATE_NO_WINDOW: u32 = 0x0800_0000;
/// The first start after an installation is slow, probably because the virus scanner reads every file.
const START_LIMIT: Duration = Duration::from_secs(180);
const STOP_LIMIT: Duration = Duration::from_secs(3);

#[derive(Clone, Serialize)]
pub struct Connection {
    url: String,
    token: String,
}

/// The first line the engine prints.
#[derive(Deserialize)]
struct Announcement {
    port: u16,
}

struct Running {
    process: Child,
    port: u16,
    connection: Connection,
}

#[derive(Default)]
pub struct Engine(Mutex<Option<Running>>);

impl Engine {
    fn lock(&self) -> MutexGuard<'_, Option<Running>> {
        self.0.lock().unwrap_or_else(PoisonError::into_inner)
    }

    pub fn stop(&self) {
        if let Some(running) = self.lock().take() {
            running.stop();
        }
    }
}

impl Running {
    fn start(program: &Path, log: &Path) -> Result<Self, String> {
        let token = new_token()?;
        let errors = File::create(log)
            .map_err(|e| format!("Cannot write the log file {}: {e}", log.display()))?;
        let mut process = Command::new(program)
            .args(["--parent-pid", &std::process::id().to_string()])
            .env("SPECTRA_TOKEN", &token) // not an argument: other programs can read those
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(errors)
            .creation_flags(CREATE_NO_WINDOW)
            .spawn()
            .map_err(|e| format!("Cannot start {}: {e}", program.display()))?;

        let (send, receive) = mpsc::channel();
        let mut output = BufReader::new(process.stdout.take().expect("stdout is piped"));
        thread::spawn(move || {
            let mut line = String::new();
            let _ = output.read_line(&mut line);
            let _ = send.send(line);
            // Keep reading, or the engine would block once the pipe is full.
            let _ = std::io::copy(&mut output, &mut std::io::sink());
        });
        let line = receive.recv_timeout(START_LIMIT).unwrap_or_default();
        match serde_json::from_str::<Announcement>(&line) {
            Ok(Announcement { port }) => {
                let url = format!("http://127.0.0.1:{port}");
                Ok(Self {
                    process,
                    port,
                    connection: Connection { url, token },
                })
            }
            Err(_) => {
                let _ = process.kill();
                let _ = process.wait();
                Err(format!(
                    "The engine did not start. Details are in {}.",
                    log.display()
                ))
            }
        }
    }

    fn alive(&mut self) -> bool {
        matches!(self.process.try_wait(), Ok(None))
    }

    /// Ask first, so running studies and their worker processes end cleanly. Then insist.
    fn stop(mut self) {
        let _ = self.ask_to_stop();
        let deadline = Instant::now() + STOP_LIMIT;
        while self.alive() && Instant::now() < deadline {
            thread::sleep(Duration::from_millis(50));
        }
        let _ = self.process.kill();
        let _ = self.process.wait();
    }

    fn ask_to_stop(&self) -> std::io::Result<()> {
        let mut stream = TcpStream::connect((Ipv4Addr::LOCALHOST, self.port))?;
        stream.set_read_timeout(Some(STOP_LIMIT))?;
        write!(
            stream,
            "POST /shutdown HTTP/1.1\r\nHost: 127.0.0.1\r\nx-spectra-token: {}\r\n\
             Content-Length: 0\r\nConnection: close\r\n\r\n",
            self.connection.token
        )?;
        stream.read(&mut [0; 64]).map(|_| ())
    }
}

fn new_token() -> Result<String, String> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).map_err(|e| format!("No random numbers from the system: {e}"))?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

/// Windows can return resource paths in the `\\?\C:\…` form, which Python does not handle.
fn plain_path(path: PathBuf) -> PathBuf {
    match path.to_str().and_then(|p| p.strip_prefix(r"\\?\")) {
        Some(rest) if !rest.starts_with("UNC") => PathBuf::from(rest),
        _ => path,
    }
}

fn start(app: &AppHandle) -> Result<Running, String> {
    let folder = app.path().resource_dir().map_err(|e| e.to_string())?;
    let logs = app.path().app_log_dir().map_err(|e| e.to_string())?;
    fs::create_dir_all(&logs).map_err(|e| format!("Cannot create {}: {e}", logs.display()))?;
    let program = plain_path(folder).join("engine").join("spectra-engine.exe");
    Running::start(&program, &logs.join("engine.log"))
}

/// The address and token of the engine. Starts it when it is not running.
#[tauri::command(async)]
pub fn engine_connect(app: AppHandle, engine: State<'_, Engine>) -> Result<Connection, String> {
    // The lock is held during the start, so two calls cannot start two engines.
    let mut slot = engine.lock();
    if let Some(running) = slot.as_mut()
        && running.alive()
    {
        return Ok(running.connection.clone());
    }
    let running = start(&app)?;
    Ok(slot.insert(running).connection.clone())
}

#[tauri::command(async)]
pub fn engine_restart(app: AppHandle, engine: State<'_, Engine>) -> Result<Connection, String> {
    engine.stop();
    engine_connect(app, engine)
}
