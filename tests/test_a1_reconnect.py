"""A1: a display that connects while cloaked comes up blank.

The server hydrates every new client with the last payload sent to its
output. After a cloak that payload is the cloak itself, so a reconnecting
external monitor is blank from its first painted frame and never flashes the
content it missed.
"""
from __future__ import annotations

import asyncio
import json
import types


class _FakeWebSocket:
    def __init__(self, output_id: str = "1"):
        self.request = types.SimpleNamespace(path=f"/?output={output_id}")
        self.sent: list = []

    async def send(self, message):
        self.sent.append(json.loads(message))

    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration


def _hydrate(output_id: str = "1") -> list:
    from core import websocket_server as server
    fake = _FakeWebSocket(output_id)
    asyncio.run(server.ws_handler(fake))
    return fake.sent


def test_a_reconnecting_display_receives_the_cloak_first():
    from core import websocket_server as server
    server.current_display_state["1"] = {"action": "cloak"}
    try:
        sent = _hydrate("1")
    finally:
        server.current_display_state["1"] = {"action": "clear"}
    assert sent, "no hydration message"
    assert sent[0] == {"action": "cloak"}


def test_a_reconnecting_display_receives_the_blank_after_clear():
    from core import websocket_server as server
    server.current_display_state["2"] = {"action": "clear"}
    sent = _hydrate("2")
    assert sent[0] == {"action": "clear"}


def test_gated_pushes_do_not_replace_the_cloak_hydration(monkeypatch):
    """A push behind the cloak never reaches the server, so it cannot
    overwrite the cloak a reconnecting client is hydrated with."""
    from core import websocket_server as server
    from core.display_state import DisplayState
    sent = []
    state = DisplayState()
    state.set_cloaked(True)
    server.current_display_state["3"] = {"action": "cloak"}
    if not state.live_blocked({"action": "display"}):
        sent.append("display")
    try:
        assert sent == []
        assert _hydrate("3")[0] == {"action": "cloak"}
    finally:
        server.current_display_state["3"] = {"action": "clear"}
