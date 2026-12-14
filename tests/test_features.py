"""Tests for config, audit, OCR helpers, diff, batch, agents and status."""

from __future__ import annotations

import json

import pytest
from PIL import Image

from handson import agents, config, state, tools


@pytest.fixture()
def state_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("HANDSON_STATE_DIR", str(tmp_path))
    config._cache["mtime"] = 0.0
    config._cache["data"] = {}
    return tmp_path


# ---------- config / permissions ----------

def test_denied_tool_blocked(state_dir):
    config.save({"denied_tools": ["run_command"]})
    with pytest.raises(PermissionError, match="denied"):
        tools.call_tool("run_command", {"command": "echo hi"})


def test_allowed_tools_allowlist(state_dir):
    config.save({"allowed_tools": ["screen_size"]})
    assert tools.call_tool("screen_size", {})["width"] > 0
    with pytest.raises(PermissionError, match="allowed_tools"):
        tools.call_tool("clipboard_get", {})


def test_dangerous_tool_requires_confirm(state_dir):
    res = tools.call_tool("close_window", {"title": "x"})
    assert res["error"] == "confirmation_required"


def test_destructive_command_requires_confirm(state_dir):
    res = tools.call_tool("run_command", {"command": "rm -rf /tmp/x"})
    assert res["error"] == "confirmation_required"
    # benign command passes the check (and actually runs)
    res = tools.call_tool("run_command", {"command": "echo ok"})
    assert res["stdout"].strip() == "ok"


def test_confirm_flag_is_stripped(state_dir):
    # needs_confirmation returns False with confirm=true; the flag must not
    # reach the tool function (would be an unexpected kwarg).
    assert config.needs_confirmation("close_window", {"title": "x", "confirm": True}) is False


# ---------- audit log ----------

def test_audit_log_written(state_dir):
    tools.call_tool("screen_size", {})
    log = state_dir / "audit.jsonl"
    assert log.exists()
    entry = json.loads(log.read_text().strip().splitlines()[-1])
    assert entry["tool"] == "screen_size"
    assert entry["result"]["type"] == "dict"


def test_audit_disabled(state_dir):
    config.save({"audit_log": False})
    tools.call_tool("screen_size", {})
    assert not (state_dir / "audit.jsonl").exists()


# ---------- status / overlay state ----------

def test_status_write_read_clear(state_dir):
    state.write_status("mouse_click")
    assert state.read_status() == "mouse_click"
    state.clear_status()
    assert state.read_status() == ""


def test_control_status_tool(state_dir):
    res = tools.call_tool("control_status", {})
    assert "in_control" in res and "overlay_running" in res


# ---------- screenshot tracking + diff ----------

def test_screenshot_tracking_and_diff(state_dir, tmp_path):
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    Image.new("RGB", (40, 40), (255, 0, 0)).save(a)
    img = Image.new("RGB", (40, 40), (255, 0, 0))
    for x in range(10, 20):
        for y in range(10, 20):
            img.putpixel((x, y), (0, 255, 0))
    img.save(b)

    from handson.actions import diff

    res = diff.compare_images(str(a), str(b))
    assert res["changed_ratio"] > 0
    assert res["bbox"] is not None

    res2 = diff.compare_images(str(a), str(a))
    assert res2["identical"] is True


def test_screen_diff_no_history(state_dir):
    res = tools.call_tool("screen_diff", {})
    assert "error" in res


# ---------- batch ----------

def test_run_batch(state_dir):
    res = tools.call_tool("run_batch", {"calls": [
        {"tool": "screen_size", "arguments": {}},
        {"tool": "bogus_tool", "arguments": {}},
        {"tool": "mouse_position", "arguments": {}},
    ]})
    assert res["count"] == 3 and res["errors"] == 1
    assert res["results"][0]["ok"] and not res["results"][1]["ok"]


# ---------- agents.install ----------

def test_install_cursor_agent(tmp_path, monkeypatch):
    target = tmp_path / "mcp.json"
    monkeypatch.setitem(agents.AGENTS["cursor"], "path", lambda: target)
    res = agents.install("cursor", command="handson", args=["serve"])
    data = json.loads(target.read_text())
    assert data["mcpServers"]["handson"]["command"] == "handson"
    assert res["config_path"] == str(target)


def test_install_codex_agent(tmp_path, monkeypatch):
    target = tmp_path / "config.toml"
    monkeypatch.setitem(agents.AGENTS["codex"], "path", lambda: target)
    agents.install("codex", command="handson", args=["serve"])
    text = target.read_text()
    assert "[mcp_servers.handson]" in text and 'command = "handson"' in text
    # reinstall replaces, not duplicates
    agents.install("codex", command="handson", args=["serve"])
    assert target.read_text().count("[mcp_servers.handson]") == 1


def test_install_unknown_agent():
    with pytest.raises(ValueError):
        agents.install("emacs")


# ---------- wait_for validation ----------

def test_wait_for_requires_condition():
    with pytest.raises(ValueError, match="at least one"):
        tools.call_tool("wait_for", {"timeout": 1})


def test_wait_for_file_exists(state_dir, tmp_path):
    f = tmp_path / "done.txt"
    res = tools.call_tool("wait_for", {
        "file_exists": str(f), "timeout": 3, "interval": 0.5,
    })
    assert res["met"] is False
    f.write_text("x")
    res = tools.call_tool("wait_for", {
        "file_exists": str(f), "timeout": 3, "interval": 0.5,
    })
    assert res["met"] is True and res["file_exists"] is True


# ---------- overlay math ----------

def test_arc_pos_ordering():
    from handson.overlay import _arc_pos

    w, h = 100, 50
    # top edge positions increase left->right, then right edge, etc.
    assert _arc_pos(10, 0, w, h) < _arc_pos(90, 0, w, h)
    assert _arc_pos(100, 10, w, h) > _arc_pos(90, 0, w, h)  # right edge after top
    assert _arc_pos(0, 25, w, h) > _arc_pos(100, 40, w, h)  # left edge last


def test_hex_points():
    from handson.overlay import _hex_points

    pts = _hex_points(0, 0, 10, 18)
    assert len(pts) == 12
