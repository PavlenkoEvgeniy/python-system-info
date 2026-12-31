"""Run external OS commands with a timeout and safe decoding."""

from __future__ import annotations

import codecs
import locale
import os
import subprocess
from typing import Any, Dict, Protocol, Sequence, Tuple


class CommandError(RuntimeError):
    """An external command could not be executed or returned non-zero."""


class CommandRunner(Protocol):
    """Runs a command and returns its standard output."""

    def run(self, args: Sequence[str], timeout: float = 5.0) -> str:
        """Execute ``args`` and return stdout."""
        ...


def _oem_encoding() -> str:
    """Return the Windows OEM code page name, or an empty string elsewhere."""
    if os.name != "nt":
        return ""
    try:
        import ctypes

        codepage = int(ctypes.windll.kernel32.GetOEMCP())
    except Exception:
        return ""
    if codepage <= 0:
        return ""
    encoding = "utf-8" if codepage == 65001 else f"cp{codepage}"
    try:
        codecs.lookup(encoding)
    except LookupError:
        return ""
    return encoding


def _candidate_encodings() -> Tuple[str, ...]:
    candidates = ["utf-8-sig"]
    for encoding in (_oem_encoding(), locale.getpreferredencoding(False)):
        if encoding:
            candidates.append(encoding)
    return tuple(candidates) + ("utf-8", "cp1251", "cp866")


def decode_output(data: bytes) -> str:
    """Decode command output from UTF-8, UTF-16, or a Windows code page."""
    if not data:
        return ""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data:
        return data.decode("utf-16-le", errors="replace")
    for encoding in _candidate_encodings():
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


class SubprocessRunner:
    """Default command runner backed by ``subprocess.run``."""

    def run(self, args: Sequence[str], timeout: float = 5.0) -> str:
        options: Dict[str, Any] = {}
        if os.name == "nt":
            options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            completed = subprocess.run(
                list(args),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                check=False,
                **options,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise CommandError(str(exc)) from exc
        stdout = decode_output(completed.stdout or b"")
        if completed.returncode != 0:
            detail = decode_output(completed.stderr or b"").strip() or stdout.strip()
            message = f"{args[0]} exited with status {completed.returncode}"
            if detail:
                message = f"{message}: {detail}"
            raise CommandError(message)
        return stdout
