"""Runtime settings, read once from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


ACCESS_CODE_HASH_FILE = os.path.join(os.path.dirname(__file__), "access_code.scrypt")


def _code_hash_setting() -> str:
    env = os.environ.get("ACCESS_CODE_HASH", "")
    if env.lower() == "none":  # tests / local demo: no gate from the file
        return ""
    return env or _read_hash_file()


def _read_hash_file() -> str:
    try:
        with open(ACCESS_CODE_HASH_FILE, encoding="ascii") as fh:
            return fh.read().strip()
    except OSError:
        return ""


@dataclass(frozen=True)
class Settings:
    data_dir: str = field(default_factory=lambda: os.environ.get("DATA_DIR", "/tmp/vidkeep"))
    # Concurrency: number of downloads processed at the same time, and how many may wait.
    max_workers: int = field(default_factory=lambda: _int("MAX_WORKERS", 2))
    max_queue: int = field(default_factory=lambda: _int("MAX_QUEUE", 20))
    analyze_workers: int = field(default_factory=lambda: _int("ANALYZE_WORKERS", 4))
    # Hard limits.
    max_filesize_mb: int = field(default_factory=lambda: _int("MAX_FILESIZE_MB", 4096))
    max_duration_s: int = field(default_factory=lambda: _int("MAX_DURATION_S", 4 * 3600))
    job_timeout_s: int = field(default_factory=lambda: _int("JOB_TIMEOUT_S", 45 * 60))
    analyze_timeout_s: int = field(default_factory=lambda: _int("ANALYZE_TIMEOUT_S", 60))
    max_entries: int = field(default_factory=lambda: _int("MAX_ENTRIES", 20))
    # Finished files are deleted this many minutes after they are ready (or failed).
    retention_min: int = field(default_factory=lambda: _int("RETENTION_MIN", 60))
    # Abuse protection.
    analyze_per_min: int = field(default_factory=lambda: _int("RATE_ANALYZE_PER_MIN", 20))
    jobs_per_min: int = field(default_factory=lambda: _int("RATE_JOBS_PER_MIN", 10))
    active_jobs_per_ip: int = field(default_factory=lambda: _int("ACTIVE_JOBS_PER_IP", 3))
    trust_proxy: bool = field(default_factory=lambda: _bool("TRUST_PROXY", False))
    # Optional private-access code. Empty = open site.
    access_code: str = field(default_factory=lambda: os.environ.get("ACCESS_CODE", ""))
    # scrypt hash of the access code ("scrypt$N$r$p$salt$hash"). When set, it replaces ACCESS_CODE, so the code
    # can be changed with a commit (scripts/set_access_code.py) - no hosting dashboard needed, no plain code stored.
    access_code_hash: str = field(default_factory=lambda: _code_hash_setting())
    session_secret: str = field(default_factory=lambda: os.environ.get("SESSION_SECRET", ""))
    # Optional extractor credentials / routing (never logged).
    cookies_file: str = field(default_factory=lambda: os.environ.get("COOKIES_FILE") or (
        "/etc/secrets/cookies.txt" if os.path.isfile("/etc/secrets/cookies.txt") else ""))
    proxy_url: str = field(default_factory=lambda: os.environ.get("PROXY_URL", ""))
    # Re-run real platform verification every N hours in the background (0 = off).
    smoke_interval_h: int = field(default_factory=lambda: _int("SMOKE_INTERVAL_HOURS", 0))
    # Platforms switched off by the owner (comma-separated keys from app/platforms.py).
    disabled_platforms: frozenset = field(default_factory=lambda: frozenset(
        k.strip().lower() for k in os.environ.get("DISABLED_PLATFORMS", "youtube").split(",") if k.strip()))
    # Test / demo only: use the built-in fake extractor instead of yt-dlp.
    fake_extractor: bool = field(default_factory=lambda: _bool("VIDKEEP_FAKE_EXTRACTOR", False))
    platform_status_file: str = field(
        default_factory=lambda: os.environ.get(
            "PLATFORM_STATUS_FILE",
            os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "platform_status.json"),
        )
    )

    @property
    def jobs_dir(self) -> str:
        return os.path.join(self.data_dir, "jobs")

    @property
    def max_filesize(self) -> int:
        return self.max_filesize_mb * 1024 * 1024


settings = Settings()
