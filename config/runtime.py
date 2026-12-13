"""Paths shared by Django settings and the frozen application launcher."""

import json
import os
import sys
from pathlib import Path


APP_NAME = "Dealer Management"
DATA_DIR_ENVIRONMENT_VARIABLE = "DEALER_MANAGEMENT_DATA_DIR"
CONFIG_ENV_VARIABLE = "DEALER_MANAGEMENT_CONFIG"
CONFIG_FILE_NAME = "storage_config.json"
FROZEN = getattr(sys, "frozen", False)

SOURCE_ROOT = Path(__file__).resolve().parent.parent
EXECUTABLE_ROOT = Path(sys.executable).resolve().parent if FROZEN else SOURCE_ROOT
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", SOURCE_ROOT)) if FROZEN else SOURCE_ROOT


def _read_configured_data_root() -> Path | None:
    """Read persistent data storage location from configuration or environment.

    Supports custom user-selected drives and folders (C:, D:, E:, etc.),
    persistent across application restarts and updates.
    """
    # 1. Direct environment variable override
    env_dir = os.environ.get(DATA_DIR_ENVIRONMENT_VARIABLE, "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()

    # 2. Check storage_config.json in EXECUTABLE_ROOT, custom config env, or SOURCE_ROOT
    candidate_config_paths = []
    env_cfg = os.environ.get(CONFIG_ENV_VARIABLE, "").strip()
    if env_cfg:
        candidate_config_paths.append(Path(env_cfg).expanduser().resolve())

    candidate_config_paths.append(EXECUTABLE_ROOT / CONFIG_FILE_NAME)
    candidate_config_paths.append(SOURCE_ROOT / CONFIG_FILE_NAME)

    for cfg_path in candidate_config_paths:
        if cfg_path.is_file():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                data_loc = data.get("data_location", "").strip()
                if data_loc:
                    resolved = Path(data_loc).expanduser().resolve()
                    return resolved
            except Exception:
                pass
    return None


def _default_data_root() -> Path:
    """Return the persistent data root.

    When packaged as a standalone desktop application (FROZEN=True), all user
    data is stored inside the user-selected data folder (specified via
    storage_config.json or environment variable).

    In development mode (FROZEN=False), SOURCE_ROOT is used so existing
    database records and unit tests remain untouched unless configured otherwise.
    """
    configured = _read_configured_data_root()
    if configured:
        return configured

    if FROZEN:
        return (EXECUTABLE_ROOT / "data").resolve()

    if (SOURCE_ROOT / "data" / "db.sqlite3").exists():
        return (SOURCE_ROOT / "data").resolve()

    return SOURCE_ROOT.resolve()


DATA_ROOT = _default_data_root()


def save_storage_config(data_location: Path, install_location: Path | None = None) -> Path:
    """Save or update storage_config.json to persist the user's data location."""
    target_install = install_location or EXECUTABLE_ROOT
    config_path = target_install / CONFIG_FILE_NAME
    payload = {
        "app_name": APP_NAME,
        "install_location": str(target_install),
        "data_location": str(data_location.resolve()),
        "configured_via": "standalone_launcher",
    }
    try:
        config_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass
    return config_path


def get_storage_info() -> dict:
    """Return metadata about current storage paths for diagnostics and display."""
    return {
        "app_name": APP_NAME,
        "is_frozen": FROZEN,
        "install_root": str(EXECUTABLE_ROOT),
        "data_root": str(DATA_ROOT),
        "database_path": str(DATA_ROOT / "db.sqlite3"),
        "media_path": str(DATA_ROOT / "media"),
        "logs_path": str(DATA_ROOT / "logs"),
        "backups_path": str(DATA_ROOT / "backups"),
        "cache_path": str(DATA_ROOT / "cache"),
        "config_file": str(EXECUTABLE_ROOT / CONFIG_FILE_NAME),
    }

