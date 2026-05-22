"""Shared test credentials + config loader.

Demo credentials default to the published values in
`/app/memory/test_credentials.md` so the test suite runs out of the box.
Operators can override any of them via environment variables for private
deployments without touching test code.

Set these to rotate credentials without editing tests:
    TEST_ADMIN_EMAIL / TEST_ADMIN_PASSWORD
    TEST_CONSULTANT_EMAIL / TEST_CONSULTANT_PASSWORD
    TEST_SR_RESIDENT_EMAIL / TEST_SR_RESIDENT_PASSWORD
    TEST_NURSE_EMAIL / TEST_NURSE_PASSWORD
    TEST_INTERN_EMAIL / TEST_INTERN_PASSWORD
    TEST_BASE_URL  (overrides REACT_APP_BACKEND_URL lookup)
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Final


def _load_dotenv() -> None:
    """Best-effort loader so tests work from a fresh shell."""
    env_path = Path(__file__).resolve().parents[2] / "frontend" / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        if "=" not in line or line.strip().startswith("#"):
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


# Base URL (override with TEST_BASE_URL, else read from REACT_APP_BACKEND_URL)
BASE_URL: Final[str] = (
    os.environ.get("TEST_BASE_URL")
    or os.environ.get("REACT_APP_BACKEND_URL", "")
).rstrip("/")


# Demo credentials — see /app/memory/test_credentials.md
ADMIN_EMAIL         = _env("TEST_ADMIN_EMAIL",         "admin@neuroalert.in")
ADMIN_PASSWORD      = _env("TEST_ADMIN_PASSWORD",      "Admin@NeuroAlert2026")

CONSULTANT_EMAIL    = _env("TEST_CONSULTANT_EMAIL",    "dr.mehta@neuroalert.in")
CONSULTANT_PASSWORD = _env("TEST_CONSULTANT_PASSWORD", "Consultant@2026")

SR_RESIDENT_EMAIL    = _env("TEST_SR_RESIDENT_EMAIL",    "dr.kapoor@neuroalert.in")
SR_RESIDENT_PASSWORD = _env("TEST_SR_RESIDENT_PASSWORD", "SrRes@2026")

NURSE_EMAIL         = _env("TEST_NURSE_EMAIL",         "nurse.sneha@neuroalert.in")
NURSE_PASSWORD      = _env("TEST_NURSE_PASSWORD",      "Nurse@2026")

INTERN_EMAIL        = _env("TEST_INTERN_EMAIL",        "intern.ravi@neuroalert.in")
INTERN_PASSWORD     = _env("TEST_INTERN_PASSWORD",     "Intern@2026")


def require_base_url() -> str:
    if not BASE_URL:
        raise RuntimeError(
            "Neither TEST_BASE_URL nor REACT_APP_BACKEND_URL is set. "
            "Set one of them before running the test suite."
        )
    return BASE_URL


__all__ = [
    "BASE_URL", "require_base_url",
    "ADMIN_EMAIL", "ADMIN_PASSWORD",
    "CONSULTANT_EMAIL", "CONSULTANT_PASSWORD",
    "SR_RESIDENT_EMAIL", "SR_RESIDENT_PASSWORD",
    "NURSE_EMAIL", "NURSE_PASSWORD",
    "INTERN_EMAIL", "INTERN_PASSWORD",
]
