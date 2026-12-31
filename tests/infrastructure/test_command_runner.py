import codecs
import subprocess
import sys
from types import SimpleNamespace

import pytest

from system_info.infrastructure import command_runner as cr
from system_info.infrastructure.command_runner import (
    CommandError,
    SubprocessRunner,
    decode_output,
)


def test_success_returns_stdout(monkeypatch):
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stdout=b"hello\n", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = SubprocessRunner().run(("echo", "hello"), timeout=3.0)
    assert result == "hello\n"
    assert captured["args"] == ["echo", "hello"]
    assert captured["kwargs"]["timeout"] == 3.0
    assert captured["kwargs"]["check"] is False
    assert captured["kwargs"]["stdin"] is subprocess.DEVNULL
    assert captured["kwargs"]["capture_output"] is True
    if cr.os.name == "nt":
        assert captured["kwargs"]["creationflags"] == getattr(
            subprocess, "CREATE_NO_WINDOW", 0
        )
    else:
        assert "creationflags" not in captured["kwargs"]


def test_non_windows_runner_omits_creationflags(monkeypatch):
    captured = {}

    def fake_run(args, **kwargs):
        captured["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stdout=b"ok", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(cr.os, "name", "posix")
    assert SubprocessRunner().run(["cmd"]) == "ok"
    assert "creationflags" not in captured["kwargs"]


def test_windows_runner_uses_hidden_console(monkeypatch):
    captured = {}

    def fake_run(args, **kwargs):
        captured["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stdout=None, stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(cr.os, "name", "nt")
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 123, raising=False)
    assert SubprocessRunner().run(["cmd"]) == ""
    assert captured["kwargs"]["creationflags"] == 123
    assert captured["kwargs"]["stdin"] is subprocess.DEVNULL


def test_nonzero_with_stderr_detail(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(
            returncode=2, stdout=b"", stderr=b"bad thing\n"
        ),
    )
    with pytest.raises(CommandError, match="exited with status 2: bad thing"):
        SubprocessRunner().run(["cmd"])


def test_nonzero_with_stdout_detail(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=1, stdout=b"out", stderr=b""),
    )
    with pytest.raises(CommandError, match="status 1: out"):
        SubprocessRunner().run(["cmd"])


def test_nonzero_without_detail(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=1, stdout=b"", stderr=None),
    )
    with pytest.raises(CommandError) as error:
        SubprocessRunner().run(["cmd"])
    assert str(error.value) == "cmd exited with status 1"


def test_oserror_is_wrapped(monkeypatch):
    def fake_run(*args, **kwargs):
        raise OSError("missing binary")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(CommandError, match="missing binary"):
        SubprocessRunner().run(["cmd"])


def test_timeout_is_wrapped(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: (_ for _ in ()).throw(
            subprocess.TimeoutExpired(cmd="cmd", timeout=1)
        ),
    )
    with pytest.raises(CommandError):
        SubprocessRunner().run(["cmd"], timeout=1)


def test_decode_output_encodings(monkeypatch):
    assert decode_output(b"") == ""
    assert decode_output(codecs.BOM_UTF8 + "привет".encode("utf-8")) == "привет"
    assert decode_output("hello".encode("utf-16")) == "hello"
    assert decode_output(codecs.BOM_UTF16_BE + "hi".encode("utf-16-be")) == "hi"
    assert decode_output(b"h\x00i\x00") == "hi"
    monkeypatch.setattr(cr, "_oem_encoding", lambda: "cp1251")
    monkeypatch.setattr(cr.locale, "getpreferredencoding", lambda *a: "utf-8")
    assert decode_output(b"\xcf\xf0\xe8") == "При"


def test_decode_output_fallback_branches(monkeypatch):
    monkeypatch.setattr(cr, "_candidate_encodings", lambda: ("no-such-encoding",))
    assert decode_output(b"\xff") == "\ufffd"
    monkeypatch.setattr(cr, "_candidate_encodings", lambda: ("ascii",))
    assert decode_output(b"\xff") == "\ufffd"


def test_oem_encoding_on_non_windows(monkeypatch):
    monkeypatch.setattr(cr.os, "name", "posix")
    assert cr._oem_encoding() == ""


def test_oem_encoding_windows_codepages(monkeypatch):
    monkeypatch.setattr(cr.os, "name", "nt")

    def set_codepage(value):
        monkeypatch.setitem(
            sys.modules,
            "ctypes",
            SimpleNamespace(
                windll=SimpleNamespace(
                    kernel32=SimpleNamespace(GetOEMCP=lambda: value)
                )
            ),
        )

    set_codepage(866)
    assert cr._oem_encoding() == "cp866"
    set_codepage(65001)
    assert cr._oem_encoding() == "utf-8"
    set_codepage(0)
    assert cr._oem_encoding() == ""
    set_codepage(99999)
    assert cr._oem_encoding() == ""

    def broken():
        raise RuntimeError("no kernel32")

    set_codepage(broken)
    assert cr._oem_encoding() == ""


def test_candidate_encodings_deduplicates(monkeypatch):
    monkeypatch.setattr(cr, "_oem_encoding", lambda: "utf-8")
    monkeypatch.setattr(cr.locale, "getpreferredencoding", lambda *a: "UTF-8")
    candidates = cr._candidate_encodings()
    assert candidates[0] == "utf-8-sig"
    assert candidates[1] == "utf-8"
    assert "cp1251" in candidates and "cp866" in candidates


def test_candidate_encodings_skips_missing_encodings(monkeypatch):
    monkeypatch.setattr(cr, "_oem_encoding", lambda: "")
    monkeypatch.setattr(cr.locale, "getpreferredencoding", lambda *a: "utf-8")
    assert cr._candidate_encodings()[1] == "utf-8"
