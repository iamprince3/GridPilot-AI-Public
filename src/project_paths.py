"""Project-root paths and lightweight runtime checks for GridPilot AI.

All paths are derived from this file's location, not from the terminal's
current working directory or a developer-specific machine path.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DIR = PROJECT_ROOT / "processed"
CLEANED_DIR = PROCESSED_DIR / "cleaned"
LOG_DIR = PROCESSED_DIR / "logs"
ENERGY_DIR = PROCESSED_DIR / "energy"
OPTIMIZATION_DIR = PROCESSED_DIR / "optimization"
VALIDATION_DIR = PROCESSED_DIR / "validation"
MASTER_DIR = PROCESSED_DIR / "master"
CONFIG_DIR = PROJECT_ROOT / "config"

MASTER_DATASET = MASTER_DIR / "master_dataset.csv"
MASTER_SUMMARY = MASTER_DIR / "master_summary.json"
ENERGY_SUMMARY = ENERGY_DIR / "energy_summary.json"
CORRECTED_ENERGY_SUMMARY = ENERGY_DIR / "corrected_energy_summary.json"
EV_SUMMARY = OPTIMIZATION_DIR / "ev_optimization_summary.json"
BATTERY_SUMMARY = OPTIMIZATION_DIR / "battery_optimization_summary.json"
INTEGRATED_SUMMARY = OPTIMIZATION_DIR / "integrated_optimization_summary.json"
VALIDATION_SUMMARY = VALIDATION_DIR / "validation_summary.json"

RUNTIME_DIRECTORIES = (
    CONFIG_DIR,
    DATA_DIR,
    RAW_DATA_DIR,
    PROCESSED_DIR,
    CLEANED_DIR,
    LOG_DIR,
    ENERGY_DIR,
    OPTIMIZATION_DIR,
    VALIDATION_DIR,
    MASTER_DIR,
)

SUMMARY_FILES = {
    "energy": ENERGY_SUMMARY,
    "corrected_energy": CORRECTED_ENERGY_SUMMARY,
    "ev": EV_SUMMARY,
    "battery": BATTERY_SUMMARY,
    "integrated": INTEGRATED_SUMMARY,
    "validation": VALIDATION_SUMMARY,
    "master": MASTER_SUMMARY,
}


@dataclass(frozen=True)
class RuntimeStatus:
    """Non-fatal startup diagnostics suitable for a friendly UI message."""

    missing_directories: tuple[str, ...] = ()
    missing_demo_files: tuple[str, ...] = ()
    invalid_files: tuple[str, ...] = ()
    permission_errors: tuple[str, ...] = ()

    @property
    def demo_available(self) -> bool:
        return not self.missing_demo_files and not any(
            item.endswith("corrected_energy_summary.json") for item in self.invalid_files
        )

    @property
    def has_blocking_error(self) -> bool:
        return bool(self.missing_directories or self.invalid_files or self.permission_errors)

    @property
    def messages(self) -> tuple[str, ...]:
        messages: list[str] = []
        if self.missing_directories:
            messages.append("Required project directories are missing: " + ", ".join(self.missing_directories))
        if self.missing_demo_files:
            messages.append("Demo data is not available locally yet: " + ", ".join(self.missing_demo_files))
        if self.invalid_files:
            messages.append("Some processed files could not be read: " + ", ".join(self.invalid_files))
        if self.permission_errors:
            messages.extend(self.permission_errors)
        return tuple(messages)


def relative_path(path: Path) -> str:
    """Return a portable, user-facing project-relative path."""
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.name


def ensure_project_directories() -> tuple[str, ...]:
    """Create safe output directories and return any permission failures."""
    errors: list[str] = []
    for directory in RUNTIME_DIRECTORIES:
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            errors.append(f"Cannot access {relative_path(directory)}: {exc}")
    return tuple(errors)


def _invalid_json(path: Path) -> str | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return f"{relative_path(path)} ({exc})"
    return None if isinstance(value, dict) else f"{relative_path(path)} (expected a JSON object)"


def inspect_runtime() -> RuntimeStatus:
    """Check paths and processed summaries without loading the large CSV."""
    permission_errors = list(ensure_project_directories())
    missing_directories = [relative_path(path) for path in RUNTIME_DIRECTORIES if not path.is_dir()]

    # The corrected energy summary is the only file required to open the
    # command center. Other summaries enable optional scenario/report detail.
    primary_demo_files = (CORRECTED_ENERGY_SUMMARY,)
    missing_demo_files = [relative_path(path) for path in primary_demo_files if not path.is_file()]
    invalid_files = [error for path in SUMMARY_FILES.values() if path.is_file() if (error := _invalid_json(path))]

    return RuntimeStatus(
        missing_directories=tuple(missing_directories),
        missing_demo_files=tuple(missing_demo_files),
        invalid_files=tuple(invalid_files),
        permission_errors=tuple(permission_errors),
    )


__all__ = [
    "PROJECT_ROOT",
    "DATA_DIR",
    "RAW_DATA_DIR",
    "PROCESSED_DIR",
    "CLEANED_DIR",
    "LOG_DIR",
    "ENERGY_DIR",
    "OPTIMIZATION_DIR",
    "VALIDATION_DIR",
    "MASTER_DIR",
    "CONFIG_DIR",
    "MASTER_DATASET",
    "MASTER_SUMMARY",
    "ENERGY_SUMMARY",
    "CORRECTED_ENERGY_SUMMARY",
    "EV_SUMMARY",
    "BATTERY_SUMMARY",
    "INTEGRATED_SUMMARY",
    "VALIDATION_SUMMARY",
    "RuntimeStatus",
    "relative_path",
    "ensure_project_directories",
    "inspect_runtime",
]
