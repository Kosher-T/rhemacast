"""Shared WebEngine and headless-Chrome hygiene for the test suites (S11).

One profile, one Chrome entry point, deterministic teardown.

* ``shared_profile()`` is the single ``QWebEngineProfile`` every page uses.
  Qt's default profile already is that object; tests must not build their own.
* ``close_widget()`` / ``close_page()`` close, delete and flush, so a failing
  test still leaves no top-level window and no renderer behind.
* ``run_chrome()`` is the only place a Chrome subprocess is started: hard
  timeout, process-group kill in ``finally``, temp profile directory removed
  in ``finally``.
* ``wait_until()`` replaces fixed sleeps with a condition and a timeout that
  names what never happened.
* ``free_port()`` hands out an unused loopback port from the OS instead of a
  fixed one.
"""

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWebEngineCore import QWebEngineProfile

CHROME = (shutil.which("google-chrome-stable") or shutil.which("google-chrome")
          or shutil.which("chromium") or shutil.which("chromium-browser"))


def app() -> QApplication:
    return QApplication.instance()


def flush(ms: int = 20) -> None:
    """Deliver posted events, wait ``ms``, deliver again."""
    application = QApplication.instance()
    if application is not None:
        application.processEvents()
    if ms:
        QTest.qWait(ms)
    if application is not None:
        application.processEvents()


def shared_profile() -> QWebEngineProfile:
    """The one profile every page in the suite uses."""
    profile = QWebEngineProfile.defaultProfile()
    assert profile is QWebEngineProfile.defaultProfile()
    return profile


def close_page(page) -> None:
    if page is None:
        return
    try:
        page.deleteLater()
    except RuntimeError:
        pass


def _stop_child_timers(widget) -> None:
    """Stop every timer the widget owns before it is deleted.

    A pending single-shot timer can be delivered in the same event pass as
    the widget's deferred delete, which reaches the Python callback on a
    half-destroyed object (segfault in fts_search_panel row clicks).
    """
    from PyQt6.QtCore import QTimer

    for timer in widget.findChildren(QTimer):
        timer.stop()


def close_widget(widget, *, settle_ms: int = 20) -> None:
    """Close, detach and delete one widget, including its page."""
    if widget is None:
        return
    try:
        view = getattr(widget, "_view", None)
        page = None
        if view is not None and hasattr(view, "page"):
            page = view.page()
        _stop_child_timers(widget)
        widget.close()
        widget.deleteLater()
        close_page(page)
    except RuntimeError:
        pass
    flush(settle_ms)


def close_view(view, *, settle_ms: int = 20) -> None:
    if view is None:
        return
    try:
        page = view.page()
        _stop_child_timers(view)
        view.close()
        view.deleteLater()
        close_page(page)
    except RuntimeError:
        pass
    flush(settle_ms)


def wait_until(predicate, *, timeout: float = 10.0, message: str,
               interval: float = 0.02) -> None:
    """Spin the event loop until ``predicate()`` is true or fail loudly."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        flush(int(interval * 1000))
    if not predicate():
        raise AssertionError(f"{message} (waited {timeout:.1f}s)")


def free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def _kill_group(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def run_chrome(page_html: str, *, window_size=(800, 743), budget_ms: int = 12000,
               timeout: float = 180, extra_args: tuple[str, ...] = (),
               name: str = "page.html", dump: bool = True,
               query: str = "") -> str:
    """Write ``page_html``, run headless Chrome on it, return stdout.

    The temp profile lives inside the page's temp directory and both are
    removed in ``finally``; the browser runs in its own session so a timeout
    kills the whole tree, not just the launcher.
    """
    if CHROME is None:
        raise AssertionError("no Chrome/Chromium on PATH")
    tmp = Path(tempfile.mkdtemp(prefix="rc-chrome-"))
    proc = None
    try:
        page = tmp / name
        page.write_text(page_html, encoding="utf-8")
        cmd = [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
               "--disable-extensions", "--disable-sync",
               "--disable-background-networking", "--no-default-browser-check",
               "--disable-component-update",
               f"--window-size={int(window_size[0])},{int(window_size[1])}",
               f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
               f"--virtual-time-budget={int(budget_ms)}"]
        if dump:
            cmd.append("--dump-dom")
        url = page.as_uri() + (("?" + query) if query else "")
        cmd += [*extra_args, url]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True,
                                start_new_session=True)
        try:
            out, _err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            raise AssertionError(
                f"chrome timed out after {timeout}s on {page.name}")
        return out or ""
    finally:
        if proc is not None:
            _kill_group(proc)
        shutil.rmtree(tmp, ignore_errors=True)


def chrome_session(*, extra_args: tuple[str, ...] = (), startup_timeout: float = 20,
                   window_size=(800, 743)):
    """Start one Chrome in an isolated profile for a DevTools session.

    Returns ``(proc, tmp, close)``. ``close()`` kills the process group and
    removes the temp directory; callers must call it in ``finally``.
    """
    if CHROME is None:
        raise AssertionError("no Chrome/Chromium on PATH")
    tmp = Path(tempfile.mkdtemp(prefix="rc-chrome-session-"))
    cmd = [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
           "--disable-extensions", "--disable-sync",
           f"--window-size={int(window_size[0])},{int(window_size[1])}",
           "--remote-debugging-port=0",
           f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
           *extra_args, "about:blank"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, text=True,
                            start_new_session=True)

    def close() -> None:
        _kill_group(proc)
        shutil.rmtree(tmp, ignore_errors=True)

    return proc, tmp, close
