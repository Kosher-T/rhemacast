"""Browser count: only external display clients count.

In-app views identify themselves (client=app / QtWebEngine UA) and
are excluded from the count but still receive payloads. A client
that disconnects or reconnects is never counted twice. Browsers
launched by these tests are closed even on failure.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import threading
import time

import pytest
import websockets

import core.websocket_server as ws

CHROME = (shutil.which("google-chrome-stable") or shutil.which("google-chrome")
          or shutil.which("chromium") or shutil.which("chromium-browser"))


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    monkeypatch.setattr(ws, "_clients_seen", 0)
    monkeypatch.setattr(ws, "_client_meta", {})
    monkeypatch.setattr(
        ws, "connected_clients", {oid: set() for oid in ws.ALL_OUTPUTS})
    yield
    ws._client_meta.clear()
    for clients in ws.connected_clients.values():
        clients.clear()


def _run(coro_fn):
    return asyncio.run(coro_fn())


async def _with_server(port_holder, body):
    server = await websockets.serve(ws.ws_handler, "127.0.0.1", 0)
    port_holder.append(server.sockets[0].getsockname()[1])
    try:
        await body(port_holder[0])
    finally:
        server.close()
        await server.wait_closed()


CHROME_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")
APP_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) QtWebEngine/6.11.1 Chrome/140.0.0.0 "
          "Safari/537.36")


def test_app_clients_are_not_counted():
    ports = []

    async def body(port):
        async with websockets.connect(
                f"ws://127.0.0.1:{port}/?output=1&client=app",
                additional_headers={"User-Agent": APP_UA}) as sock:
            await sock.recv()  # hydration payload proves delivery works
            assert ws.get_connected_client_count() == 0
            assert ws.get_output_client_counts()["1"] == 0
            assert ws.has_seen_client() is False

    _run(lambda: _with_server(ports, body))


def test_external_client_counts_one_then_zero_on_close():
    ports = []

    async def body(port):
        async with websockets.connect(
                f"ws://127.0.0.1:{port}/?output=1",
                additional_headers={"User-Agent": CHROME_UA}) as sock:
            await sock.recv()
            assert ws.get_connected_client_count() == 1
            assert ws.get_output_client_counts()["1"] == 1
            assert ws.has_seen_client() is True
        # Closed: give the handler a moment to run its finally.
        for _ in range(50):
            if ws.get_connected_client_count() == 0:
                break
            await asyncio.sleep(0.05)
        assert ws.get_connected_client_count() == 0

    _run(lambda: _with_server(ports, body))


def test_reconnect_is_never_counted_twice():
    ports = []

    async def body(port):
        url = f"ws://127.0.0.1:{port}/?output=4"
        headers = {"User-Agent": CHROME_UA}
        async with websockets.connect(url, additional_headers=headers) as s1:
            await s1.recv()
            assert ws.get_connected_client_count() == 1
            # Same client connects again while the first socket is
            # still open (half-open reconnect): still one client.
            async with websockets.connect(
                    url, additional_headers=headers) as s2:
                await s2.recv()
                await asyncio.sleep(0.2)
                assert ws.get_connected_client_count() == 1
        for _ in range(50):
            if ws.get_connected_client_count() == 0:
                break
            await asyncio.sleep(0.05)
        assert ws.get_connected_client_count() == 0

    _run(lambda: _with_server(ports, body))


def test_real_headless_chrome_counts_one_then_zero(tmp_path):
    if CHROME is None:
        pytest.skip("no Chrome installed")
    ports = []
    stop = threading.Event()
    server_thread = threading.Thread(
        target=_run_server_thread, args=(ports, stop), daemon=True)
    server_thread.start()
    try:
        deadline = time.time() + 10
        while not ports and time.time() < deadline:
            time.sleep(0.05)
        assert ports, "server did not start"
        port = ports[0]
        page = tmp_path / "ws_client.html"
        page.write_text(
            "<!doctype html><script>"
            f"window.__ws = new WebSocket('ws://127.0.0.1:{port}/?output=1');"
            "setInterval(() => {}, 1000);"
            "</script>",
            encoding="utf-8")
        proc = subprocess.Popen(
            [CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
             f"--user-data-dir={tmp_path}/profile",
             page.as_uri()],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        try:
            deadline = time.time() + 15
            while time.time() < deadline:
                if ws.get_connected_client_count() == 1:
                    break
                time.sleep(0.1)
            assert ws.get_connected_client_count() == 1
        finally:
            _kill_started(proc)
        deadline = time.time() + 10
        while time.time() < deadline:
            if ws.get_connected_client_count() == 0:
                break
            time.sleep(0.1)
        assert ws.get_connected_client_count() == 0
    finally:
        stop.set()


def _kill_started(proc):
    """Terminate a browser this test started, even on failure."""
    import signal

    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        pass
    try:
        proc.wait(timeout=5)
    except Exception:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass


def _run_server_thread(ports, stop):
    async def main():
        server = await websockets.serve(ws.ws_handler, "127.0.0.1", 0)
        ports.append(server.sockets[0].getsockname()[1])
        while not stop.is_set():
            await asyncio.sleep(0.05)
        server.close()
        await server.wait_closed()

    asyncio.run(main())
