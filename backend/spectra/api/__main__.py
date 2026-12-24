"""Start the engine: `python -m spectra.api`.

The access token comes from the environment variable SPECTRA_TOKEN, never from the command line,
where other programs could read it. The first line on stdout is JSON with the port.
"""

import argparse
import json
import multiprocessing
import os
import socket
import sys
import threading
import time

import psutil
import uvicorn

from .. import __version__
from ..jobs import end_child_processes
from ..settings import data_folder
from .app import create_app


def _watch_parent(pid: int, stop) -> None:
    """End the engine when the desktop window is gone, even after a crash."""
    try:
        parent = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return stop()
    while parent.is_running():  # also false when the pid was reused by another program
        time.sleep(1.0)
    stop()
    end_child_processes()
    time.sleep(5.0)
    os._exit(0)  # a long computation is still holding the server


def main() -> int:
    parser = argparse.ArgumentParser(prog="spectra-engine")
    parser.add_argument("--port", type=int, default=0, help="0 lets the system choose")
    parser.add_argument("--parent-pid", type=int)
    parser.add_argument("--workers", type=int, help="Processes for long studies")
    parser.add_argument("--self-check", action="store_true", help="Test this installation")
    args = parser.parse_args()
    if args.self_check:
        from ..selfcheck import run

        report = run()
        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1
    token = os.environ.pop("SPECTRA_TOKEN", "")
    if len(token) < 16:
        print("Set SPECTRA_TOKEN to at least 16 characters.", file=sys.stderr)
        return 2

    server: uvicorn.Server

    def stop() -> None:
        server.should_exit = True

    app = create_app(token, data_folder(), stop, args.workers)
    config = uvicorn.Config(app, log_level="warning", access_log=False, timeout_graceful_shutdown=2)
    server = uvicorn.Server(config)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", args.port))
        listener.listen(64)
        # Connections are accepted from here on, so the port can be announced already.
        print(json.dumps({"port": listener.getsockname()[1], "version": __version__}), flush=True)
        if args.parent_pid:
            threading.Thread(
                target=_watch_parent, args=(args.parent_pid, stop), daemon=True
            ).start()
        server.run(sockets=[listener])
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
