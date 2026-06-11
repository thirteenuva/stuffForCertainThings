"""
Industrial-grade configuration management for JamiesApp.

Stores machine settings, serial config, notification preferences,
and job behavior in a JSON file under the data directory.
"""

import json
import os
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Dict, Any, List

# Default location for user data (works on Windows)
DATA_DIR = Path.home() / "JamiesAppData"
DATA_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_FILE = DATA_DIR / "config.json"
JOBS_DIR = DATA_DIR / "jobs"
JOBS_DIR.mkdir(exist_ok=True)
LOGS_DIR = DATA_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)


@dataclass
class SerialConfig:
    port: str = "COM4"
    baudrate: int = 4800
    bytesize: int = 7
    parity: str = "E"
    stopbits: int = 2
    timeout: float = 2.0
    xonxoff: bool = True


@dataclass
class MachineConfig:
    name: str = "Kitamura Mycenter-0"
    control: str = "FANUC 0-Mate M"
    max_program_blocks: int = 2000  # Conservative estimate for this control
    default_clearance: float = 5.0
    full_retract_z: float = 50.0


@dataclass
class NotificationConfig:
    enabled: bool = False
    # Telegram (recommended for phone push notifications - free and reliable)
    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    # Email fallback
    email_enabled: bool = False
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_to: str = ""
    # Notification rules
    notify_on_start: bool = True
    notify_on_progress: bool = True
    progress_interval_percent: int = 25
    notify_on_complete: bool = True
    notify_on_error: bool = True


@dataclass
class AppConfig:
    serial: SerialConfig = field(default_factory=SerialConfig)
    machine: MachineConfig = field(default_factory=MachineConfig)
    notifications: NotificationConfig = field(default_factory=NotificationConfig)
    drip_turbo_mode: bool = True
    auto_backup_params: bool = True
    log_level: str = "INFO"
    web_status_port: int = 8080  # For phone-accessible local dashboard

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppConfig":
        return cls(
            serial=SerialConfig(**data.get("serial", {})),
            machine=MachineConfig(**data.get("machine", {})),
            notifications=NotificationConfig(**data.get("notifications", {})),
            drip_turbo_mode=data.get("drip_turbo_mode", True),
            auto_backup_params=data.get("auto_backup_params", True),
            log_level=data.get("log_level", "INFO"),
            web_status_port=data.get("web_status_port", 8080),
        )


def load_config() -> AppConfig:
    """Load config from disk or create defaults."""
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r") as f:
                data = json.load(f)
            return AppConfig.from_dict(data)
        except Exception:
            pass  # Fall back to defaults on corruption
    return AppConfig()


def save_config(config: AppConfig) -> None:
    """Persist configuration."""
    with open(CONFIG_FILE, "w") as f:
        json.dump(config.to_dict(), f, indent=2)


# Global config instance (loaded at import)
config: AppConfig = load_config()
