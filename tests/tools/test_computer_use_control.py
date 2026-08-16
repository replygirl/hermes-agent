"""Tests for the profile-shared Hermes Menu computer-use kill switch."""

from __future__ import annotations

import json
import os
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _reset_backend():
    from tools.computer_use import tool as computer_use_tool

    computer_use_tool.reset_backend_for_tests()
    computer_use_tool.set_approval_callback(None)
    with patch.dict(os.environ, {"HERMES_COMPUTER_USE_BACKEND": "noop"}, clear=False):
        yield
    computer_use_tool.set_approval_callback(None)
    computer_use_tool.reset_backend_for_tests()


def _disabled_marker(tmp_path, monkeypatch):
    marker = tmp_path / "computer-use.disabled"
    marker.touch()
    from tools.computer_use import tool as computer_use_tool

    monkeypatch.setattr(
        computer_use_tool, "_computer_use_control_marker_path", lambda: marker
    )
    return marker


def test_mutating_action_inventory_covers_the_public_schema():
    from tools.computer_use import tool as computer_use_tool
    from tools.computer_use.schema import COMPUTER_USE_SCHEMA

    actions = set(COMPUTER_USE_SCHEMA["parameters"]["properties"]["action"]["enum"])
    assert computer_use_tool._DESTRUCTIVE_ACTIONS == actions - computer_use_tool._SAFE_ACTIONS


@pytest.mark.parametrize(
    "action",
    [
        "click", "double_click", "right_click", "middle_click", "drag",
        "scroll", "type", "key", "set_value", "focus_app",
        "cua_browser_prepare", "cua_browser_navigate", "cua_browser_click",
        "cua_browser_type", "cua_browser_pointer", "cua_browser_dialog",
        "cua_browser_set_input_files", "cua_browser_download",
    ],
)
def test_mutating_actions_are_blocked_before_approval_or_backend_start(
    action, tmp_path, monkeypatch,
):
    _disabled_marker(tmp_path, monkeypatch)

    from tools.computer_use import tool as computer_use_tool

    approvals = []
    computer_use_tool.set_approval_callback(
        lambda action, args, summary: approvals.append(action) or "approve_once"
    )
    result = json.loads(computer_use_tool.handle_computer_use({"action": action}))

    assert result == {
        "error": "cursor control is disabled by the user",
        "action": action,
        "hint": "Enable ‘Allow Cursor Control’ in Hermes Menu to resume.",
    }
    assert approvals == []
    assert computer_use_tool._backend is None


@pytest.mark.parametrize(
    "action",
    ["capture", "wait", "list_apps", "list_windows", "cua_browser_state"],
)
def test_read_only_actions_remain_available_while_control_is_disabled(
    action, tmp_path, monkeypatch,
):
    _disabled_marker(tmp_path, monkeypatch)

    from tools.computer_use import tool as computer_use_tool

    args = {"action": action}
    if action == "capture":
        args["mode"] = "ax"
    elif action == "wait":
        args["seconds"] = 0
    result = json.loads(computer_use_tool.handle_computer_use(args))

    assert "error" not in result
    assert computer_use_tool._backend is not None


def test_browser_dialog_inspect_remains_read_only_when_control_is_disabled(
    tmp_path, monkeypatch
):
    _disabled_marker(tmp_path, monkeypatch)

    from tools.computer_use import tool as computer_use_tool

    approvals = []
    computer_use_tool.set_approval_callback(
        lambda action, args, summary: approvals.append(action) or "approve_once"
    )
    args = {
        "action": "cua_browser_dialog",
        "browser_dialog_action": "inspect",
    }
    assert computer_use_tool._action_requires_cursor_control(
        args["action"], args
    ) is False

    result = json.loads(computer_use_tool.handle_computer_use(args))

    assert result.get("error") != "cursor control is disabled by the user"
    assert approvals == []


def test_marker_check_fails_closed_on_filesystem_error(monkeypatch):
    from tools.computer_use import tool as computer_use_tool

    monkeypatch.setattr(
        computer_use_tool,
        "_computer_use_control_marker_path",
        lambda: (_ for _ in ()).throw(OSError("permission denied")),
    )

    assert computer_use_tool._computer_use_control_allowed() is False


def test_disabling_during_action_approval_blocks_before_backend_start(tmp_path, monkeypatch):
    marker_path = tmp_path / "computer-use.disabled"

    from tools.computer_use import tool as computer_use_tool

    monkeypatch.setattr(
        computer_use_tool, "_computer_use_control_marker_path", lambda: marker_path
    )

    def approve_after_disabling(action, args, summary):
        marker_path.touch()
        return "approve_once"

    computer_use_tool.set_approval_callback(approve_after_disabling)
    result = json.loads(computer_use_tool.handle_computer_use({
        "action": "click",
        "coordinate": [10, 20],
    }))

    assert result["error"] == "cursor control is disabled by the user"
    assert result["hint"] == "Enable ‘Allow Cursor Control’ in Hermes Menu to resume."
    assert computer_use_tool._backend is None


def test_final_dispatch_boundary_rechecks_the_marker(monkeypatch):
    from tools.computer_use import tool as computer_use_tool

    allowed = iter((True, True, False))
    monkeypatch.setattr(
        computer_use_tool, "_computer_use_control_allowed", lambda: next(allowed)
    )

    calls = []

    class Backend:
        def click(self, **kwargs):
            calls.append(kwargs)
            return {"ok": True}

    monkeypatch.setattr(computer_use_tool, "_get_backend", lambda **kwargs: Backend())
    computer_use_tool.set_approval_callback(
        lambda action, args, summary: "approve_once"
    )

    result = json.loads(
        computer_use_tool.handle_computer_use(
            {"action": "click", "coordinate": [10, 20]}
        )
    )

    assert result["error"] == "cursor control is disabled by the user"
    assert calls == []


@pytest.mark.parametrize(
    ("args", "approval_route"),
    [
        (
            {"action": "focus_app", "app": "Safari", "raise_window": True},
            ["focus_app", "bring_to_front"],
        ),
        (
            {
                "action": "click",
                "coordinate": [10, 20],
                "delivery_mode": "foreground",
                "bring_to_front": True,
            },
            ["click", "bring_to_front"],
        ),
    ],
)
def test_disabling_during_focus_approval_blocks_before_backend_start(
    args, approval_route, tmp_path, monkeypatch,
):
    marker_path = tmp_path / "computer-use.disabled"

    from tools.computer_use import tool as computer_use_tool

    monkeypatch.setattr(
        computer_use_tool, "_computer_use_control_marker_path", lambda: marker_path
    )

    seen = []

    def approve_and_disable_focus(action, args, summary):
        seen.append(action)
        if action == "bring_to_front":
            marker_path.touch()
        return "approve_once"

    computer_use_tool.set_approval_callback(approve_and_disable_focus)
    result = json.loads(computer_use_tool.handle_computer_use(args))

    assert result["error"] == "cursor control is disabled by the user"
    assert seen == approval_route
    assert computer_use_tool._backend is None


def test_default_control_marker_is_profile_shared(monkeypatch, tmp_path):
    root = tmp_path / ".hermes"
    profile_home = root / "profiles" / "aligned"
    monkeypatch.setenv("HERMES_HOME", str(profile_home))

    from tools.computer_use.tool import _computer_use_control_marker_path

    assert _computer_use_control_marker_path() == root / "runtime" / "computer-use.disabled"
