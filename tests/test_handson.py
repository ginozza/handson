"""Tests for the Handson tool registry, actions and transports."""

from __future__ import annotations

import inspect
import json
import threading
import urllib.error
import urllib.request

import pytest

from handson import tools
from handson.actions import mouse, screen, shell
from handson.cli import _parse_call_args


# ---------- registry ----------

def test_registry_has_expected_tools():
    expected = {
        "screenshot", "screen_size", "screen_text", "find_on_screen", "screen_diff",
        "mouse_position", "mouse_move", "mouse_click",
        "mouse_double_click", "mouse_triple_click", "mouse_right_click",
        "mouse_down", "mouse_up", "mouse_drag", "select_box", "scroll",
        "type_text", "press_key", "key_down", "key_up", "press_and_hold", "hotkey", "focus_step",
        "list_windows", "active_window",
        "focus_window", "window_bounds", "set_window_bounds", "close_window",
        "minimize_window", "maximize_window", "restore_window", "snap_window",
        "ui_tree", "ui_find", "ui_click", "ui_set_value",
        "run_command", "launch_app", "clipboard_get", "clipboard_set",
        "paste_text", "wait_for", "control_status", "run_batch",
        "system_info", "wait",
    }
    assert set(tools.TOOLS) == expected


def test_every_tool_has_schema_and_callable():
    for name, spec in tools.TOOLS.items():
        assert spec.name == name
        assert spec.description
        assert spec.parameters.get("type") == "object"
        assert callable(spec.fn)


def test_tool_fn_params_match_schema():
    """Every parameter accepted by the function must be declared in the schema."""
    for spec in tools.TOOLS.values():
        fn_params = set(inspect.signature(spec.fn).parameters)
        schema_props = set(spec.parameters.get("properties", {}))
        assert fn_params == schema_props, f"{spec.name}: fn={fn_params} schema={schema_props}"


def test_unknown_tool_raises():
    with pytest.raises(ValueError, match="Unknown tool"):
        tools.call_tool("does_not_exist", {})


# ---------- cli arg parsing ----------

def test_parse_call_args_json():
    assert _parse_call_args(['{"x": 1, "y": "a"}']) == {"x": 1, "y": "a"}


def test_parse_call_args_kv():
    assert _parse_call_args(["x=1", "y=abc", "flag=true"]) == {"x": 1, "y": "abc", "flag": True}


def test_parse_call_args_empty():
    assert _parse_call_args([]) == {}


def test_parse_call_args_invalid():
    with pytest.raises(SystemExit):
        _parse_call_args(["noequals"])


# ---------- safe real actions ----------

def test_screen_size():
    size = screen.screen_size()
    assert size["width"] > 0 and size["height"] > 0


def test_mouse_position():
    pos = mouse.mouse_position()
    assert isinstance(pos["x"], int) and isinstance(pos["y"], int)


def test_run_command_echo():
    res = shell.run_command("echo handson-test")
    assert res["returncode"] == 0
    assert "handson-test" in res["stdout"]
    assert res["timed_out"] is False


def test_run_command_powershell():
    res = shell.run_command("Write-Output hi", shell="powershell", timeout=60)
    assert res["returncode"] == 0
    assert "hi" in res["stdout"]


def test_run_command_invalid_shell():
    with pytest.raises(ValueError):
        shell.run_command("ls", shell="zsh")


def test_run_command_timeout():
    res = shell.run_command("Start-Sleep -Seconds 30", shell="powershell", timeout=1)
    assert res["timed_out"] is True


def test_region_validation():
    with pytest.raises(ValueError):
        screen._region_to_bbox([0, 0, -5, 10], (100, 100))
    with pytest.raises(ValueError):
        screen._region_to_bbox([0, 0, 10], (100, 100))
    assert screen._region_to_bbox([10, 10, 50, 50], (100, 100)) == (10, 10, 60, 60)
    assert screen._region_to_bbox(None, (100, 100)) is None


def test_screenshot(tmp_path):
    out = tmp_path / "shot.png"
    res = screen.screenshot(path=str(out))
    assert out.exists() and out.stat().st_size > 1000
    assert res["width"] > 0 and res["height"] > 0


# ---------- mocked input actions (never touch the real desktop) ----------

def test_mouse_move_calls_pyautogui(monkeypatch):
    calls = {}
    monkeypatch.setattr(mouse.pyautogui, "moveTo", lambda x, y, duration=0: calls.update(x=x, y=y, d=duration))
    res = mouse.mouse_move(10, 20, duration=0.5)
    assert calls == {"x": 10, "y": 20, "d": 0.5}
    assert res == {"x": 10, "y": 20}


def test_hotkey_calls_pyautogui(monkeypatch):
    calls = {}
    from handson.actions import keyboard
    monkeypatch.setattr(keyboard.pyautogui, "hotkey", lambda *k: calls.update(keys=k))
    keyboard.hotkey(["ctrl", "c"])
    assert calls["keys"] == ("ctrl", "c")


def test_type_text_calls_pyautogui(monkeypatch):
    calls = {}
    from handson.actions import keyboard
    monkeypatch.setattr(keyboard.pyautogui, "write", lambda text, interval=0: calls.update(text=text))
    keyboard.type_text("abc")
    assert calls["text"] == "abc"


# ---------- state / activity ----------

def test_activity_touch_and_age(tmp_path, monkeypatch):
    from handson import state

    monkeypatch.setenv("HANDSON_STATE_DIR", str(tmp_path))
    assert state.activity_age() is None
    state.touch_activity()
    age = state.activity_age()
    assert age is not None and age < 5


def test_overlay_disabled_env(tmp_path, monkeypatch):
    from handson import state

    monkeypatch.setenv("HANDSON_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("HANDSON_OVERLAY", "0")
    assert state.ensure_overlay() is False


# ---------- HTTP API ----------

def test_http_api():
    from handson import httpd

    httpd_ = httpd.create_server("127.0.0.1", 0)
    port = httpd_.server_address[1]
    t = threading.Thread(target=httpd_.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as r:
            assert json.loads(r.read())["ok"] is True

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/call?tool=screen_size") as r:
            body = json.loads(r.read())
            assert body["ok"] and body["result"]["width"] > 0

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/call",
            data=json.dumps({"tool": "clipboard_set", "arguments": {"text": "http-test"}}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as r:
            assert json.loads(r.read())["ok"] is True

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/tools") as r:
            names = {t["name"] for t in json.loads(r.read())["tools"]}
            assert "screenshot" in names and "run_command" in names

        with pytest.raises(urllib.error.HTTPError) as ei:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/call?tool=bogus")
        assert ei.value.code == 400
    finally:
        httpd_.shutdown()
        httpd_.server_close()
