"""PyInstaller entry point for the standalone Dealer Management desktop application."""

import ctypes
from ctypes import wintypes
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import tempfile
import traceback
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from config.runtime import APP_NAME, DATA_ROOT, EXECUTABLE_ROOT, FROZEN, RESOURCE_ROOT


HOST = "127.0.0.1"
_MUTEX_NAME = "Local\\DealerManagementLauncher"
_ERROR_ALREADY_EXISTS = 183
_LOG_FILE_NAME = "launcher.log"


def _port_file_path() -> Path:
    return DATA_ROOT / "cache" / "active_port.txt"


def _save_active_port(port: int) -> None:
    try:
        p = _port_file_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(port), encoding="utf-8")
    except Exception:
        pass


def _read_active_port() -> int | None:
    try:
        p = _port_file_path()
        if p.is_file():
            content = p.read_text(encoding="utf-8").strip()
            if content.isdigit():
                return int(content)
    except Exception:
        pass
    return None


def _clear_active_port() -> None:
    try:
        p = _port_file_path()
        if p.is_file():
            p.unlink(missing_ok=True)
    except Exception:
        pass


def _is_server_alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/desktop/heartbeat/", timeout=0.8) as response:
            return response.status == 200
    except Exception:
        return False


class OutputLogger:
    """Safe stream logger that directs stdout and stderr to the persistent log file.

    This prevents crashes on Windows when running as a GUI application (console=False)
    where sys.stdout and sys.stderr are None.
    """

    def __init__(self, log_path: Path, fallback_stream=None):
        self.log_path = log_path
        self.fallback_stream = fallback_stream

    def write(self, message: str) -> None:
        if not message:
            return
        if self.fallback_stream is not None:
            try:
                self.fallback_stream.write(message)
            except Exception:
                pass
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(message)
        except Exception:
            pass

    def flush(self) -> None:
        if self.fallback_stream is not None:
            try:
                self.fallback_stream.flush()
            except Exception:
                pass


def _startup_log_path() -> Path:
    """Return durable log file path inside data/logs/."""
    try:
        (DATA_ROOT / "logs").mkdir(parents=True, exist_ok=True)
        return DATA_ROOT / "logs" / _LOG_FILE_NAME
    except Exception:
        temp_dir = Path(os.environ.get("TEMP", tempfile.gettempdir()))
        return temp_dir / APP_NAME / "logs" / _LOG_FILE_NAME


def log_startup_message(message: str) -> None:
    """Write message to launcher log and stderr if available."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    formatted = f"[{timestamp}] {message}\n"
    if sys.stderr is not None:
        try:
            sys.stderr.write(formatted)
            sys.stderr.flush()
        except Exception:
            pass
    try:
        log_path = _startup_log_path()
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as f:
            f.write(formatted)
    except Exception:
        pass


def setup_streams() -> None:
    """Ensure sys.stdout and sys.stderr are valid file-like objects."""
    log_file = _startup_log_path()
    if sys.stdout is None or not hasattr(sys.stdout, "write"):
        sys.stdout = OutputLogger(log_file)
    if sys.stderr is None or not hasattr(sys.stderr, "write"):
        sys.stderr = OutputLogger(log_file)


def ensure_directory_is_writable(directory: Path) -> None:
    """Check the external data directory before Django starts using SQLite."""
    probe = directory / f".write-test-{os.getpid()}-{int(time.time() * 1000)}.tmp"
    try:
        probe.write_text("test", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError as error:
        raise RuntimeError(
            f"Application data directory is not writable: {directory}"
        ) from error


def _copy_file_if_missing(destination: Path, *sources: Path) -> bool:
    """Initialize a file once, never replacing an existing user file."""
    if destination.exists():
        return False
    for source in sources:
        if source and source.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            return True
    return False


def _copy_tree_without_overwriting(source: Path, destination: Path) -> None:
    """Bring forward legacy/seed media while preserving every user upload."""
    if not source or not source.is_dir():
        return
    for source_file in source.rglob("*"):
        if not source_file.is_file():
            continue
        destination_file = destination / source_file.relative_to(source)
        if not destination_file.exists():
            destination_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_file, destination_file)


def prepare_persistent_data() -> bool:
    """Prepare persistent data folder and report whether a fresh database is needed.

    Organized Structure Guaranteed:
      <data_location>/
        db.sqlite3
        media/
        uploads/
        settings/
          storage_config.json
        logs/
          launcher.log
        backups/
        cache/
    """
    if not FROZEN:
        return False

    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    ensure_directory_is_writable(DATA_ROOT)

    for sub in ("media", "uploads", "settings", "logs", "backups", "cache"):
        (DATA_ROOT / sub).mkdir(parents=True, exist_ok=True)

    # Persist storage_config.json in EXECUTABLE_ROOT and in DATA_ROOT/settings
    from config.runtime import save_storage_config
    save_storage_config(DATA_ROOT, EXECUTABLE_ROOT)
    try:
        shutil.copy2(EXECUTABLE_ROOT / "storage_config.json", DATA_ROOT / "settings" / "storage_config.json")
    except Exception:
        pass

    database_path = DATA_ROOT / "db.sqlite3"
    media_path = DATA_ROOT / "media"

    log_startup_message("=" * 60)
    log_startup_message(f"Starting {APP_NAME} Desktop Application")
    log_startup_message(f"Installation Directory: {EXECUTABLE_ROOT}")
    log_startup_message(f"Data Storage Directory: {DATA_ROOT}")
    log_startup_message(f"Database File:          {database_path}")
    log_startup_message(f"Media Storage:          {media_path}")
    log_startup_message("=" * 60)

    # If the user already has a database in the data folder:
    if database_path.is_file():
        log_startup_message(f"Detected existing persistent database: {database_path}")
        return False

    # Check for legacy database next to EXE (e.g. from prior releases):
    legacy_exe_db = EXECUTABLE_ROOT / "db.sqlite3"
    if legacy_exe_db.is_file():
        _copy_file_if_missing(database_path, legacy_exe_db)
        log_startup_message(f"Migrated legacy database from {legacy_exe_db} to {database_path}")
        return False

    # Check for legacy database in installation's data/ folder if custom data location was chosen:
    legacy_app_data_db = EXECUTABLE_ROOT / "data" / "db.sqlite3"
    if legacy_app_data_db.is_file():
        _copy_file_if_missing(database_path, legacy_app_data_db)
        log_startup_message(f"Imported database from installation data folder: {database_path}")
        return False

    # Check for legacy database in AppData (if previously installed there):
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        legacy_local_db = Path(local_app_data) / APP_NAME / "db.sqlite3"
        if legacy_local_db.is_file():
            _copy_file_if_missing(database_path, legacy_local_db)
            log_startup_message(f"Imported database from {legacy_local_db} to {database_path}")
            # Also copy media if present
            _copy_tree_without_overwriting(Path(local_app_data) / APP_NAME / "media", DATA_ROOT / "media")
            return False

    # Media preservation
    _copy_tree_without_overwriting(EXECUTABLE_ROOT / "media", media_path)
    _copy_tree_without_overwriting(RESOURCE_ROOT / "seed_media", media_path)

    log_startup_message(f"Fresh installation: new database will be initialized at {database_path}")
    return True


def check_single_instance() -> tuple[bool, int | None]:
    """Check if another instance is already running and responsive.
    Returns (is_running, active_port).
    If a mutex exists but the server is dead (zombie process),
    we treat it as not running so the user is never blocked from opening the app.
    """
    active_port = _read_active_port()
    if active_port and _is_server_alive(active_port):
        return True, active_port

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_mutex = kernel32.CreateMutexW
    create_mutex.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    create_mutex.restype = wintypes.HANDLE
    mutex = create_mutex(None, False, _MUTEX_NAME)
    if not mutex:
        return False, None
    if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
        if active_port and _is_server_alive(active_port):
            kernel32.CloseHandle(mutex)
            return True, active_port
        # Stale mutex from killed or zombie process: close handle and proceed
        kernel32.CloseHandle(mutex)
        _clear_active_port()
        return False, None

    globals()["_instance_mutex"] = mutex
    return False, None


def find_available_port(preferred_port: int = 8000) -> int:
    """Return preferred_port if available; otherwise dynamically locate an open port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        if s.connect_ex((HOST, preferred_port)) != 0:
            return preferred_port

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def wait_for_server(url: str, timeout_seconds: int = 30) -> bool:
    """Poll the server until it accepts HTTP connections."""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status < 500:
                    return True
        except urllib.error.HTTPError as error:
            if error.code < 500:
                return True
            time.sleep(0.25)
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.25)
    return False


def ensure_database_is_writable() -> None:
    """Acquire and release a SQLite write lock without altering business data."""
    from django.db import connection

    try:
        with connection.cursor() as cursor:
            cursor.execute("BEGIN IMMEDIATE")
            cursor.execute("ROLLBACK")
    except Exception as error:
        raise RuntimeError(
            f"Application database is not writable: {connection.settings_dict['NAME']}"
        ) from error


def _find_browser_exe() -> str | None:
    candidates = [
        # Microsoft Edge (present by default on all modern Windows installations)
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
        # Google Chrome
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def focus_existing_app(app_url: str) -> None:
    """If the app is already open, focus its window."""
    browser_exe = _find_browser_exe()
    profile_dir = DATA_ROOT / "cache" / "browser_profile"
    if browser_exe:
        cmd = [
            browser_exe,
            f"--app={app_url}",
            f"--user-data-dir={profile_dir}",
            "--window-size=1400,900",
            "--window-position=center",
            "--no-first-run",
            "--no-default-browser-check",
            "--app-name=Dealer Management",
        ]
        try:
            subprocess.Popen(cmd)
        except Exception:
            pass


def open_desktop_window(app_url: str, port: int) -> None:
    """Launch the standalone desktop application window (Chromium app shell),
    and monitor process and window heartbeats to ensure instant, clean termination.
    """
    profile_dir = DATA_ROOT / "cache" / "browser_profile"
    try:
        profile_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    _save_active_port(port)

    browser_exe = _find_browser_exe()
    browser_process = None

    if browser_exe:
        cmd = [
            browser_exe,
            f"--app={app_url}",
            f"--user-data-dir={profile_dir}",
            "--new-window",
            "--window-size=1400,900",
            "--window-position=center",
            "--disable-features=msEdgeStartupBoost,Translate,msEdgeSidebarV2,msEdgeHub,msEdgeCollections,OptimizationHints",
            "--disable-extensions",
            "--disable-sync",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-default-apps",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-session-crashed-bubble",
            "--app-name=Dealer Management",
        ]
        log_startup_message(f"Starting standalone desktop application window via: {browser_exe}")
        try:
            browser_process = subprocess.Popen(cmd)
        except Exception as err:
            log_startup_message(f"Could not spawn desktop app window ({err}); opening in default browser.")
            browser_process = None

    if not browser_process:
        log_startup_message(f"Opening default browser: {app_url}")
        import webbrowser
        webbrowser.open_new(app_url)

    # Keep server running reliably while user is working
    try:
        while True:
            time.sleep(1.0)
            if FROZEN and browser_process and browser_process.poll() is not None:
                log_startup_message("Desktop application window closed. Shutting down.")
                _clear_active_port()
                os._exit(0)
    except (KeyboardInterrupt, SystemExit):
        _clear_active_port()
        os._exit(0)


def main() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AAFIA.DealerManagement.Desktop.1.0")
    except Exception:
        pass

    setup_streams()
    try:
        is_running, running_port = check_single_instance()
        if is_running and running_port:
            log_startup_message(f"Dealer Management is already running on port {running_port}; focusing window.")
            focus_existing_app(f"http://{HOST}:{running_port}/")
            return

        fresh_database = prepare_persistent_data()
        port = find_available_port(8000)
        app_url = f"http://{HOST}:{port}/"

        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

        import django
        from django.core.management import execute_from_command_line
        from django.core.wsgi import get_wsgi_application
        from django.contrib.staticfiles.handlers import StaticFilesHandler
        from wsgiref.simple_server import WSGIServer, WSGIRequestHandler, make_server
        from socketserver import ThreadingMixIn

        django.setup()
        log_startup_message(f"Applying database migrations (fresh={fresh_database})...")
        execute_from_command_line([sys.argv[0], "migrate", "--noinput"])
        ensure_database_is_writable()

        class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
            daemon_threads = True
            allow_reuse_address = True

        class QuietWSGIRequestHandler(WSGIRequestHandler):
            def log_message(self, format, *args):
                try:
                    log_startup_message(f"HTTP: {format % args}")
                except Exception:
                    pass

        application = StaticFilesHandler(get_wsgi_application())
        httpd = make_server(HOST, port, application, server_class=ThreadingWSGIServer, handler_class=QuietWSGIRequestHandler)

        server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        server_thread.start()
        log_startup_message(f"WSGI server running on http://{HOST}:{port}/")

        log_startup_message(f"Waiting for local server to be ready at {app_url}...")
        if not wait_for_server(app_url, timeout_seconds=30):
            log_startup_message(f"Local server did not become responsive at {app_url} within 30s.")
            _clear_active_port()
            return

        open_desktop_window(app_url, port)
    except Exception:
        _clear_active_port()
        log_startup_message(
            "Dealer Management encountered an unhandled exception:\n"
            f"{traceback.format_exc()}"
        )
        raise


if __name__ == "__main__":
    main()
