"""A1: the three-part display state and its commands.

cloaked + in_out + live payload, with one gate. Cloak never changes the
In/Out button by itself; an In/Out command behind the cloak changes what
decloak restores, and nothing renders while covered.
"""
from __future__ import annotations

import pytest

from core.display_state import DisplayState
from core.motion_state import MotionState, State


def _shown_machine() -> MotionState:
    machine = MotionState()
    machine.push("freeform")
    machine.phase_finished()
    assert machine.state is State.SHOWN
    return machine


def _out_machine() -> MotionState:
    machine = _shown_machine()
    machine.out()
    assert machine.state is State.OUT
    return machine


def test_cloak_alone_never_changes_the_button():
    machine = _shown_machine()
    assert machine.toggle_target == "out"
    machine.cloak()
    assert machine.is_cloaked
    assert machine.toggle_target == "out"
    machine.uncloak()
    assert machine.state is State.SHOWN


def test_out_keeps_the_button_on_in_across_cloak():
    machine = _out_machine()
    assert machine.toggle_target == "in"
    machine.cloak()
    assert machine.toggle_target == "in"
    machine.uncloak()
    assert machine.state is State.OUT


def test_a_command_behind_the_cloak_flips_the_button_and_no_action():
    machine = _shown_machine()
    machine.cloak()
    assert machine.set_out() == ()
    assert machine.toggle_target == "in"
    assert machine.is_cloaked
    assert machine.set_in() == ()
    assert machine.toggle_target == "out"
    assert machine.is_cloaked


def test_out_behind_the_cloak_stays_blank_on_decloak():
    machine = _shown_machine()
    machine.cloak()
    machine.set_out()
    assert machine.uncloak() == ({"action": "uncloak", "reveal": False},)
    assert machine.state is State.OUT


def test_in_behind_the_cloak_reveals_settled_on_decloak():
    machine = _out_machine()
    machine.cloak()
    machine.set_in()
    assert machine.uncloak() == ({"action": "uncloak", "reveal": True},)
    assert machine.state is State.SHOWN


def test_in_with_nothing_behind_the_cloak_stays_empty():
    machine = MotionState()
    machine.cloak()
    machine.set_in()
    assert machine.uncloak() == ({"action": "uncloak", "reveal": False},)
    assert machine.state is State.EMPTY


def test_out_command_still_plays_when_not_cloaked():
    machine = _shown_machine()
    assert machine.set_out() == ({"action": "out"},)
    assert machine.set_in() == ({"action": "in"},)


def test_the_gate_is_one_answer():
    state = DisplayState()
    content = {"action": "display"}
    blank = {"action": "clear"}
    assert state.live_blocked(content) is False
    assert state.live_blocked(blank) is False
    live = []
    state.live_changed.connect(live.append)
    state.publish_live({"action": "display", "text": "one"})
    assert [p["text"] for p in live] == ["one"]
    state.set_cloaked(True)
    assert state.live_blocked(content) is True
    assert state.live_blocked(blank) is False
    # The model still advances behind the cloak: that is what decloak shows.
    state.publish_live({"action": "display", "text": "two"})
    assert [p["text"] for p in live] == ["one"]
    assert state.live_payload["text"] == "two"
    assert state.motion.covered_name == "shown"
    revealed = []
    state.revealed.connect(revealed.append)
    state.set_cloaked(False)
    assert state.live_blocked(content) is False
    # Decloak reveals the current payload in its settled state, no animation.
    assert [p["text"] for p in revealed] == ["two"]
    assert [p["text"] for p in live] == ["one"]
